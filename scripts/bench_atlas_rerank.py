"""Quantitative ablation of atlas-composited reranking on the full 41k index.

Constructs novel words from scraped Adobe atlas glyphs with native-size
downsampling, JPEG compression, and extra tracking, then compares:
  1. Raw FontID embedding rank
  2. Atlas word NCC (single-word correlation + aspect penalty)
  3. Atlas word NCC + soft Gaussian edge overlap
  4. Atlas full (word + soft edge + per-glyph aligned correlation)

Important limitation: query glyphs come from the same atlas family specimens
(re-tracked into novel words and degraded), so this measures compositor and
reranker robustness under scale/JPEG/tracking shifts against the full index,
not out-of-source glyph generalization.
"""
from __future__ import annotations

import argparse
import io
import json
import random
import time
from pathlib import Path
from typing import List

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

from scripts import rerank_from_atlases as rfa
from scripts.bench_fontid_robustness import normalize as normalize_name
from scripts.bench_fontid_text_rerank import ink_bounds

WORDS = ("Harbor", "Ledger", "LANTERN")
HEIGHTS = (12, 18)
TRACKINGS = (0.04, 0.22)


def degrade_word(gray: np.ndarray, target_h: int, jpeg_q: int = 45) -> np.ndarray:
    crop = ink_bounds(gray)
    if crop is None:
        raise ValueError("Empty composed word")
    h, w = crop.shape
    new_h = max(6, target_h)
    new_w = max(8, int(round(w * new_h / max(1, h))))
    small = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_AREA if new_h < h else cv2.INTER_LINEAR)
    pad = max(2, new_h // 6)
    canvas = np.full((new_h + 2 * pad, new_w + 2 * pad), 255, dtype=np.uint8)
    canvas[pad:pad + new_h, pad:pad + new_w] = small
    buf = io.BytesIO()
    Image.fromarray(canvas).save(buf, "JPEG", quality=jpeg_q)
    buf.seek(0)
    with Image.open(buf) as im:
        return np.asarray(im.convert("L")).copy()


def run_benchmark(args) -> dict:
    t0 = time.perf_counter()
    info = json.loads((args.index / "index.json").read_text())
    styles = info["styles"]
    vectors = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(styles), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)

    atlas_lookup = rfa.load_atlas_index(args.atlas_dir)
    from scripts.build_atlas_descriptors import load_descriptor_cache
    desc_cache = load_descriptor_cache(args.descriptors) if args.descriptors and args.descriptors.exists() else None
    atlas_cache = {}

    def get_atlas(ref: rfa.AtlasRef) -> rfa.AtlasFont:
        k = (str(ref.atlas_dir), ref.key)
        if k not in atlas_cache:
            atlas_cache[k] = rfa.AtlasFont(ref)
        return atlas_cache[k]

    # Pick distinct Adobe families that have complete A-Z/a-z atlases.
    rng = random.Random(args.seed)
    adobe_by_family = {}
    for idx, s in enumerate(styles):
        if s.get("source") != "adobe":
            continue
        ref = rfa.resolve_atlas(atlas_lookup, s)
        if ref is None:
            continue
        fam_k = normalize_name(s["family_name"])
        adobe_by_family.setdefault(fam_k, []).append((idx, s, ref))

    fam_keys = sorted(adobe_by_family.keys())
    rng.shuffle(fam_keys)
    chosen = []
    for fk in fam_keys:
        cands = adobe_by_family[fk]
        idx, s, ref = rng.choice(cands)
        af = get_atlas(ref)
        if all(af.coverage(w) == 1.0 for w in WORDS):
            chosen.append((fk, idx, s, ref))
        if len(chosen) >= args.families:
            break

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])

    methods = ("fontid", "word_ncc", "word_soft", "word_plus_char")
    totals = {m: {"fam_top1": 0, "fam_top5": 0, "style_top1": 0} for m in methods}
    shortlist_hit = 0
    char_used = 0
    queries = 0
    by_height = {str(h): {m: {"fam_top1": 0, "fam_top5": 0} for m in methods} | {"n": 0, "short": 0} for h in HEIGHTS}
    rows = []

    for fk, true_idx, true_style, true_ref in chosen:
        af = get_atlas(true_ref)
        for word in WORDS:
            for height in HEIGHTS:
                tr = rng.choice(TRACKINGS)
                comp = rfa.composite_word(af, word, tracking=tr)
                if comp is None:
                    continue
                q_gray = degrade_word(comp[0], height, jpeg_q=45)
                q_crop = ink_bounds(q_gray)
                q_norm = rfa.normalize_word(q_gray, size=rfa._canonical_size(word))
                if q_norm is None or q_crop is None:
                    continue
                q_spans, q_chars = rfa._extract_alnum_spans(q_crop, word)

                q_emb = rfa.embed_query(session, q_gray)
                emb_scores = np.einsum("nd,d->n", vectors, q_emb)
                order = np.argsort(-emb_scores, kind="stable")
                if desc_cache is not None:
                    short, _ = rfa.select_fused_shortlist(
                        order,
                        styles,
                        atlas_lookup,
                        shortlist=args.shortlist,
                        per_family=args.per_family,
                        desc_cache=desc_cache,
                        query_crop=q_crop,
                        query_spans=q_spans,
                        query_chars=q_chars,
                        embed_pool=args.embed_pool,
                        keep_embed=args.keep_embed,
                        global_desc=args.global_desc,
                    )
                else:
                    short = [int(i) for i in order[:args.shortlist]]

                # Check FontID baseline rank across full catalog (family & style).
                true_fam_rank = len(order)
                seen_full = set()
                for r0, idx_i in enumerate(order, start=1):
                    f = normalize_name(styles[int(idx_i)]["family_name"])
                    if f not in seen_full:
                        seen_full.add(f)
                        if f == fk:
                            true_fam_rank = len(seen_full)
                            break
                true_style_in_short = true_idx in short
                short_fams = {normalize_name(styles[i]["family_name"]) for i in short}
                in_short = fk in short_fams
                if in_short:
                    shortlist_hit += 1
                    by_height[str(height)]["short"] += 1

                # Pre-score atlas entries in shortlist.
                scored_entries = []
                used_char = False
                for pos, idx_i in enumerate(short):
                    s = styles[idx_i]
                    ref = rfa.resolve_atlas(atlas_lookup, s)
                    fit_ncc = None
                    fit_soft = None
                    fit_full = None
                    if ref is not None:
                        f_obj = get_atlas(ref)
                        fit = rfa.fit_atlas_to_query(
                            q_gray,
                            word,
                            f_obj,
                            soft_weight=0.25,
                            char_weight=0.35,
                            query_norm=q_norm,
                            query_crop=q_crop,
                            query_spans=q_spans,
                        )
                        if fit is not None:
                            fit_ncc = fit["ncc"] - rfa.DEFAULT_ASPECT_PENALTY * fit["aspect_err"]
                            fit_soft = fit["word_score"]
                            fit_full = fit["score"]
                            if fit["char_score"] is not None:
                                used_char = True
                    scored_entries.append({
                        "idx": idx_i,
                        "fam": normalize_name(s["family_name"]),
                        "pos": pos,
                        "ncc": fit_ncc,
                        "soft": fit_soft,
                        "full": fit_full,
                    })
                if used_char:
                    char_used += 1

                def slot_rerank(field: str) -> List[dict]:
                    slots = [i for i, e in enumerate(scored_entries) if e[field] is not None]
                    ranked = sorted((scored_entries[i] for i in slots), key=lambda e: (-e[field], e["pos"]))
                    out = list(scored_entries)
                    for slot, item in zip(slots, ranked):
                        out[slot] = item
                    return out

                rankings = {
                    "fontid": sorted(scored_entries, key=lambda e: int(np.flatnonzero(order == e["idx"])[0])) if desc_cache is not None else scored_entries,
                    "word_ncc": slot_rerank("ncc"),
                    "word_soft": slot_rerank("soft"),
                    "word_plus_char": slot_rerank("full"),
                }

                queries += 1
                by_height[str(height)]["n"] += 1
                row = {"family": fk, "style": true_style["style_name"], "word": word, "height": height,
                       "tracking": tr, "in_shortlist": in_short, "style_in_shortlist": true_style_in_short,
                       "char_used": used_char, "fontid_full_fam_rank": true_fam_rank}
                for m, lst in rankings.items():
                    seen = []
                    for e in lst:
                        if e["fam"] not in seen:
                            seen.append(e["fam"])
                    fr = seen.index(fk) + 1 if fk in seen else 10**9
                    sr = next((i + 1 for i, e in enumerate(lst) if e["idx"] == true_idx), 10**9)
                    totals[m]["fam_top1"] += int(fr == 1)
                    totals[m]["fam_top5"] += int(fr <= 5)
                    totals[m]["style_top1"] += int(sr == 1)
                    by_height[str(height)][m]["fam_top1"] += int(fr == 1)
                    by_height[str(height)][m]["fam_top5"] += int(fr <= 5)
                    row[f"{m}_fam_rank"] = fr if fr < 10**8 else None
                rows.append(row)

    summary = {
        "scope": "Novel words composed from Adobe raster atlases, degraded (12/18px JPEG q45, shifted tracking), "
                 "queried against the full 41,511-style index. Same-specimen source — measures compositor & "
                 "reranker robustness, not unseen-source generalization.",
        "index_styles": len(styles),
        "families": len(chosen),
        "queries": queries,
        "shortlist": args.shortlist,
        "shortlist_family_recall": round(shortlist_hit / max(1, queries), 4),
        "char_alignment_used_frac": round(char_used / max(1, queries), 4),
        "seconds": round(time.perf_counter() - t0, 2),
        "metrics": {
            m: {k: round(v / max(1, queries), 4) for k, v in d.items()}
            for m, d in totals.items()
        },
        "by_height": {
            h: {
                "n": d["n"],
                "shortlist_recall": round(d["short"] / max(1, d["n"]), 4),
                **{m: {k: round(v / max(1, d["n"]), 4) for k, v in d[m].items()} for m in methods},
            }
            for h, d in by_height.items()
        },
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "ablation.json").write_text(json.dumps({**summary, "rows": rows}, indent=2) + "\n")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--atlas-dir", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--families", type=int, default=20)
    parser.add_argument("--shortlist", type=int, default=25)
    parser.add_argument("--per-family", type=int, default=2)
    parser.add_argument("--descriptors", type=Path)
    parser.add_argument("--embed-pool", type=int, default=800)
    parser.add_argument("--keep-embed", type=int, default=25)
    parser.add_argument("--global-desc", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print(json.dumps(run_benchmark(args), indent=2))


if __name__ == "__main__":
    main()
