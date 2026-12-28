"""True out-of-source validation: macOS .ttf/.ttc renders vs Adobe screenshot atlases.

Renders novel words via Pillow/FreeType from real macOS system fonts, degrades them
with JPEG compression and optional tracking, and queries the full 41,511-style index.
Restricts scoring to the *Adobe-screenshot* atlas entries so the benchmark strictly
measures cross-source transfer from real font binaries to scraped raster atlases.
"""
from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import time
from typing import List, Tuple

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageDraw, ImageFont

from scripts import rerank_from_atlases as rfa
from scripts.bench_fontid_robustness import normalize as normalize_name
from scripts.bench_fontid_text_rerank import ink_bounds
from scripts.build_atlas_descriptors import load_descriptor_cache

WORDS = ("Harbor", "LANTERN", "VOTING LIBRARY")
HEIGHTS = (18, 36)
TRACKINGS = (0.0, 0.14)

LATIN_ALLOW = {
    "andale mono", "arial", "avenir", "avenir next", "baskerville",
    "cochin", "comic sans ms", "copperplate", "courier", "helvetica",
    "helvetica neue", "herculanum", "hoefler text", "iowan old style",
    "lucida grande", "marion", "optima", "papyrus", "pt sans", "pt serif",
    "rockwell", "seravek",
}


def find_system_pairs(styles: List[dict], atlas_lookup: dict) -> List[Tuple[str, str, Path]]:
    """Return ``(family_norm, family_display, ttf_path)`` for clean Latin overlaps."""
    adobe_fams = {}
    for s in styles:
        if s.get("source") != "adobe":
            continue
        if rfa.resolve_atlas(atlas_lookup, s) is None:
            continue
        adobe_fams[normalize_name(s["family_name"])] = s["family_name"]

    pairs = []
    seen = set()
    for d in (Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental")):
        if not d.exists():
            continue
        for p in sorted(d.iterdir()):
            if p.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            nk = normalize_name(p.stem)
            if nk in seen or nk not in adobe_fams:
                continue
            if adobe_fams[nk].casefold() not in LATIN_ALLOW:
                continue
            # Confirm Pillow can load face 0 cleanly.
            try:
                f = ImageFont.truetype(str(p), 48, index=0)
                if f.getlength("Harbor") < 10:
                    continue
            except OSError:
                continue
            seen.add(nk)
            pairs.append((nk, adobe_fams[nk], p))
    return pairs


def render_tracked_ttf(font_path: Path, text: str, target_h: int, tracking: float = 0.0, jpeg_q: int = 55) -> np.ndarray:
    """Render ``text`` from a real ``.ttf/.ttc`` scaled to ``target_h`` ink pixels."""
    # Render at 96px first so FreeType shaping and hinting are natural, then downsample.
    size = 96
    font = ImageFont.truetype(str(font_path), size, index=0)
    extra = size * tracking
    total_w = font.getlength(text) + max(0, len(text) - 1) * extra
    canvas = Image.new("L", (max(16, int(round(total_w)) + size), size * 2), 255)
    draw = ImageDraw.Draw(canvas)
    x = float(size // 2)
    y = float(size // 3)
    for i, ch in enumerate(text):
        draw.text((x, y), ch, font=font, fill=0)
        x += font.getlength(ch) + (extra if i < len(text) - 1 else 0.0)
    arr = np.asarray(canvas)
    crop = ink_bounds(arr)
    if crop is None:
        raise ValueError(f"Empty render for {font_path} {text!r}")
    h, w = crop.shape
    new_h = max(8, target_h)
    new_w = max(8, int(round(w * new_h / max(1, h))))
    interp = cv2.INTER_AREA if new_h < h else cv2.INTER_LINEAR
    small = cv2.resize(crop, (new_w, new_h), interpolation=interp)
    pad = max(3, new_h // 5)
    out = np.full((new_h + 2 * pad, new_w + 2 * pad), 255, dtype=np.uint8)
    out[pad:pad + new_h, pad:pad + new_w] = small
    buf = io.BytesIO()
    Image.fromarray(out).save(buf, "JPEG", quality=jpeg_q)
    buf.seek(0)
    with Image.open(buf) as im:
        return np.asarray(im.convert("L")).copy()


def run_benchmark(args) -> dict:
    t0 = time.perf_counter()
    info = json.loads((args.index / "index.json").read_text())
    styles = info["styles"]
    vectors = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(styles), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    adobe_mask = np.array([s.get("source") == "adobe" for s in styles], dtype=bool)

    atlas_lookup = rfa.load_atlas_index(args.atlas_dir)
    desc_cache = load_descriptor_cache(args.descriptors) if args.descriptors and args.descriptors.exists() else None
    pairs = find_system_pairs(styles, atlas_lookup)
    print(f"Found {len(pairs)} clean Latin macOS <-> Adobe atlas families")

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])

    atlas_cache = {}

    def get_atlas(ref: rfa.AtlasRef) -> rfa.AtlasFont:
        k = (str(ref.atlas_dir), ref.key)
        if k not in atlas_cache:
            atlas_cache[k] = rfa.AtlasFont(ref)
        return atlas_cache[k]

    methods = ("fontid", "atlas_k60", "fused_k60")
    totals = {m: {"top1": 0, "top5": 0, "recall": 0} for m in methods}
    by_h = {str(h): {m: {"top1": 0, "top5": 0, "recall": 0} for m in methods} | {"n": 0} for h in HEIGHTS}
    by_tr = {f"{tr:.2f}": {m: {"top1": 0, "top5": 0, "recall": 0} for m in methods} | {"n": 0} for tr in TRACKINGS}
    rows = []

    for fk, fam_disp, fpath in pairs:
        for word in WORDS:
            for height in HEIGHTS:
                for tr in TRACKINGS:
                    q_gray = render_tracked_ttf(fpath, word, height, tracking=tr, jpeg_q=55)
                    q_crop = ink_bounds(q_gray)
                    q_norm = rfa.normalize_word(q_gray, size=rfa._canonical_size(word))
                    if q_crop is None or q_norm is None:
                        continue
                    q_spans, q_chars = rfa._extract_alnum_spans(q_crop, word)

                    q_emb = rfa.embed_query(session, q_gray)
                    emb_scores = np.einsum("nd,d->n", vectors, q_emb)
                    # Restrict ranking to Adobe-screenshot styles only (no matching Google/system entries).
                    masked = np.where(adobe_mask, emb_scores, -np.inf)
                    order = np.argsort(-masked, kind="stable")

                    def unique_fam_rank(seq_idxs: List[int]) -> int:
                        seen = []
                        for ii in seq_idxs:
                            fn = normalize_name(styles[ii]["family_name"])
                            if fn not in seen:
                                seen.append(fn)
                        return seen.index(fk) + 1 if fk in seen else 10**9

                    # 1. Pure FontID top-60 (dedup per_family=2 to match Stage-2 budget).
                    short_fid, _ = rfa.select_fused_shortlist(order, styles, atlas_lookup, shortlist=args.shortlist, per_family=2)
                    # 2. Fused Stage-1.5 shortlist (same K=60 budget).
                    short_fused, _ = rfa.select_fused_shortlist(
                        order,
                        styles,
                        atlas_lookup,
                        shortlist=args.shortlist,
                        per_family=2,
                        desc_cache=desc_cache,
                        query_crop=q_crop,
                        query_spans=q_spans,
                        query_chars=q_chars,
                        embed_pool=args.embed_pool,
                        keep_embed=args.keep_embed,
                        global_desc=args.global_desc,
                    )

                    # Cache pixel fit scores across the union so both methods share exact scores.
                    fit_scores = {}
                    for idx_i in set(short_fid) | set(short_fused):
                        ref = rfa.resolve_atlas(atlas_lookup, styles[idx_i])
                        if ref is None:
                            continue
                        fit = rfa.fit_atlas_to_query(
                            q_gray, word, get_atlas(ref),
                            query_norm=q_norm, query_crop=q_crop, query_spans=q_spans,
                        )
                        if fit is not None:
                            fit_scores[idx_i] = fit["score"]

                    def rerank(short: List[int]) -> List[int]:
                        slots = [i for i, idx_i in enumerate(short) if idx_i in fit_scores]
                        ranked = sorted((short[i] for i in slots), key=lambda idx_i: (-fit_scores[idx_i], short.index(idx_i)))
                        out = list(short)
                        for slot, idx_i in zip(slots, ranked):
                            out[slot] = idx_i
                        return out

                    r_fid = unique_fam_rank(short_fid)
                    r_atlas = unique_fam_rank(rerank(short_fid))
                    r_fused = unique_fam_rank(rerank(short_fused))
                    rec_fid = int(fk in {normalize_name(styles[i]["family_name"]) for i in short_fid})
                    rec_fused = int(fk in {normalize_name(styles[i]["family_name"]) for i in short_fused})

                    tr_key = f"{tr:.2f}"
                    by_h[str(height)]["n"] += 1
                    by_tr[tr_key]["n"] += 1
                    for name, rk, rec in (
                        ("fontid", r_fid, rec_fid),
                        ("atlas_k60", r_atlas, rec_fid),
                        ("fused_k60", r_fused, rec_fused),
                    ):
                        totals[name]["top1"] += int(rk == 1)
                        totals[name]["top5"] += int(rk <= 5)
                        totals[name]["recall"] += rec
                        by_h[str(height)][name]["top1"] += int(rk == 1)
                        by_h[str(height)][name]["top5"] += int(rk <= 5)
                        by_h[str(height)][name]["recall"] += rec
                        by_tr[tr_key][name]["top1"] += int(rk == 1)
                        by_tr[tr_key][name]["top5"] += int(rk <= 5)
                        by_tr[tr_key][name]["recall"] += rec

                    rows.append({
                        "family": fam_disp, "word": word, "height": height, "tracking": tr,
                        "fontid_rank": r_fid if r_fid < 10**8 else None,
                        "atlas_k60_rank": r_atlas if r_atlas < 10**8 else None,
                        "fused_k60_rank": r_fused if r_fused < 10**8 else None,
                        "recall_fid": bool(rec_fid), "recall_fused": bool(rec_fused),
                    })

    n = len(rows)
    summary = {
        "scope": "True out-of-source validation: macOS system .ttf/.ttc fonts rendered with Pillow/FreeType "
                 "(JPEG q55, shifted tracking) queried against Adobe-screenshot atlases only (32,389 Adobe styles).",
        "families": len(pairs),
        "queries": n,
        "shortlist": args.shortlist,
        "seconds": round(time.perf_counter() - t0, 2),
        "metrics": {m: {k: round(v / max(1, n), 4) for k, v in d.items()} for m, d in totals.items()},
        "by_height": {
            h: {"n": d["n"], **{m: {k: round(v / max(1, d["n"]), 4) for k, v in d[m].items()} for m in methods}}
            for h, d in by_h.items()
        },
        "by_tracking": {
            t: {"n": d["n"], **{m: {k: round(v / max(1, d["n"]), 4) for k, v in d[m].items()} for m in methods}}
            for t, d in by_tr.items()
        },
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "out-of-source.json").write_text(json.dumps({**summary, "rows": rows}, indent=2) + "\n")
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", type=Path, required=True)
    p.add_argument("--atlas-dir", type=Path, action="append", required=True)
    p.add_argument("--descriptors", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--shortlist", type=int, default=60)
    p.add_argument("--embed-pool", type=int, default=800)
    p.add_argument("--keep-embed", type=int, default=25)
    p.add_argument("--global-desc", type=int, default=10)
    args = p.parse_args()
    print(json.dumps(run_benchmark(args), indent=2))


if __name__ == "__main__":
    main()
