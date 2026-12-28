"""End-to-end local pipeline: logo crop + text -> verified Adobe face -> Google/OFL substitutes.

Combines:
  1. Stage 1:   FontID embedding shortlist across the full candidate index
  2. Stage 1.5: Compact 6.9 MB numeric descriptor fusion (with optional global rescue)
  3. Stage 2:   Raster atlas-composited word + per-glyph pixel verifier (no .ttf/.otf needed)
  4. Stage 3:   Handoff of the top verified atlas into ``typographic_space`` (Google/OFL index)
                returning balanced, layout-matched, and style-matched open-source substitutes.

All Adobe-derived inputs, indexes, and outputs remain local/private until cleared.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import time
from typing import Dict, List, Optional, Sequence

import numpy as np
from PIL import Image

from scripts import rerank_from_atlases as rfa
from scripts.build_atlas_descriptors import load_descriptor_cache
from scripts.font_shape_finder import read_atlas
from scripts.typographic_space import describe, distances, load_index


def rank_google_substitutes(
    atlas_subdir: Path,
    atlas_key: str,
    google_vectors: np.ndarray,
    google_scale: np.ndarray,
    google_meta: Sequence[dict],
    top: int = 5,
    layout_weights: Sequence[tuple] = (("balanced", 0.5), ("layout", 0.85), ("style", 0.15)),
) -> Dict[str, List[dict]]:
    """Map one verified Adobe atlas to open-source Google/OFL candidates."""
    doc, glyphs = read_atlas(atlas_subdir, atlas_key)
    query_vec = describe(doc, glyphs)
    out: Dict[str, List[dict]] = {}
    for label, lw in layout_weights:
        total, layout_d, style_d = distances(query_vec, google_vectors, google_scale, lw)
        order = np.argsort(total, kind="stable")[:max(1, top)]
        items = []
        for idx in order:
            if not np.isfinite(total[idx]):
                continue
            m = google_meta[int(idx)]
            items.append({
                "key": m.get("key", ""),
                "family_name": m.get("family_name", ""),
                "style_name": m.get("style_name", ""),
                "distance": round(float(total[idx]), 4),
                "layout_dist": round(float(layout_d[idx]), 4),
                "style_dist": round(float(style_d[idx]), 4),
            })
        out[label] = items
    return out


_NON_LATIN_MARKERS = (
    "telugu", "tamil", "gujarati", "devanagari", "bengali", "kannada",
    "malayalam", "gurmukhi", "oriya", "sinhala", "thai", "arabic", "hebrew",
    "korean", "cyrillic", "khmer", "myanmar", "lao", "armenian", "georgian",
    "ethiopic", "tibetan", "cjk", " jp", " kr", " sc", " tc", " hk", " glaze", " ink",
)


def _latin_name_priority(family_name: str) -> int:
    """Lower is preferred when collapsing identical Latin multi-script clones."""
    name = (family_name or "").casefold()
    if "latin" in name:
        return 0
    if any(tok in name for tok in _NON_LATIN_MARKERS):
        return 2
    return 1


def _dedup_and_filter_candidates(
    order: np.ndarray,
    vectors: np.ndarray,
    query_vec: np.ndarray,
    top: int,
    flare_idx: int = 70,
    dedup_tol: float = 0.012,
    flare_gate: bool = True,
    names: Optional[Sequence[str]] = None,
) -> List[int]:
    """Select unique-Latin candidates honoring serif/sans ``terminal_flare`` compatibility."""
    q_flare = float(query_vec[flare_idx]) if flare_idx < len(query_vec) and np.isfinite(query_vec[flare_idx]) else None
    prefer_serif = flare_gate and q_flare is not None and q_flare >= 1.05
    prefer_sans = flare_gate and q_flare is not None and q_flare <= 0.85

    def matches_flare(idx: int) -> bool:
        if not (prefer_serif or prefer_sans):
            return True
        cf = float(vectors[idx, flare_idx])
        if not np.isfinite(cf):
            return True
        return (cf >= 0.95) if prefer_serif else (cf < 1.05)

    chosen: List[int] = []
    chosen_vecs: List[np.ndarray] = []

    def try_add(idx: int) -> bool:
        vec = np.nan_to_num(vectors[idx, :72], nan=-999.0)
        for pos, prev in enumerate(chosen_vecs):
            if float(np.mean(np.abs(vec - prev))) < dedup_tol:
                if names is not None and _latin_name_priority(names[idx]) < _latin_name_priority(names[chosen[pos]]):
                    chosen[pos] = idx
                    chosen_vecs[pos] = vec
                return False
        chosen.append(idx)
        chosen_vecs.append(vec)
        return True

    def upgrade_names(candidates: np.ndarray) -> None:
        if names is None:
            return
        for idx_np in candidates:
            idx = int(idx_np)
            if idx in chosen or not matches_flare(idx):
                continue
            vec = np.nan_to_num(vectors[idx, :72], nan=-999.0)
            for pos, prev in enumerate(chosen_vecs):
                if (
                    float(np.mean(np.abs(vec - prev))) < dedup_tol
                    and _latin_name_priority(names[idx]) < _latin_name_priority(names[chosen[pos]])
                ):
                    chosen[pos] = idx
                    chosen_vecs[pos] = vec
                    break

    for pos_i, idx_np in enumerate(order):
        idx = int(idx_np)
        if not matches_flare(idx):
            continue
        try_add(idx)
        if len(chosen) >= top:
            upgrade_names(order[pos_i + 1:])
            return chosen
    # Fallback pass if fewer than ``top`` candidates satisfy the flare preference.
    for idx_np in order:
        idx = int(idx_np)
        if idx in chosen:
            continue
        try_add(idx)
        if len(chosen) >= top:
            break
    upgrade_names(order)
    return chosen


def rank_variable_substitutes(
    atlas_subdir: Path,
    atlas_key: str,
    var_vectors: np.ndarray,
    var_scale: np.ndarray,
    var_fonts: Sequence[dict],
    top: int = 5,
    layout_weight: float = 0.5,
    dedup_latin: bool = True,
    flare_gate: bool = True,
) -> List[dict]:
    """Rank Google/OFL variable fonts in the same 126-feature typographic space."""
    doc, glyphs = read_atlas(atlas_subdir, atlas_key)
    query_vec = describe(doc, glyphs)
    total, layout_d, style_d = distances(query_vec, var_vectors, var_scale, layout_weight)
    raw_order = np.argsort(total, kind="stable")
    if dedup_latin or flare_gate:
        finite_order = np.array([int(i) for i in raw_order if np.isfinite(total[i])], dtype=np.int64)
        picked = _dedup_and_filter_candidates(
            finite_order,
            var_vectors,
            query_vec,
            top=max(1, top),
            flare_gate=flare_gate,
            dedup_tol=0.012 if dedup_latin else -1.0,
            names=[f.get("family", "") for f in var_fonts],
        )
    else:
        picked = [int(i) for i in raw_order[:max(1, top)] if np.isfinite(total[i])]
    items = []
    for idx in picked:
        f = var_fonts[idx]
        items.append({
            "family": f.get("family", ""),
            "axes": [a[0] for a in f.get("axes", [])],
            "axis_ranges": f.get("axes", []),
            "distance": round(float(total[idx]), 4),
            "layout_dist": round(float(layout_d[idx]), 4),
            "style_dist": round(float(style_d[idx]), 4),
        })
    return items


def run_pipeline(args) -> dict:
    import onnxruntime as ort
    from scripts.bench_fontid_real_wordmarks import read_crop, source_cases

    t0 = time.perf_counter()
    info = json.loads((args.index / "index.json").read_text())
    styles = info["styles"]
    vectors = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(styles), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)

    atlas_lookup = rfa.load_atlas_index(args.atlas_dir)
    desc_cache = load_descriptor_cache(args.descriptors) if args.descriptors and args.descriptors.exists() else None
    g_vecs, g_scale, g_meta = load_index(args.google_space)
    var_data = None
    if args.variable_space and (args.variable_space / "vectors.npz").exists() and (args.variable_space / "fonts.json").exists():
        vnpz = np.load(args.variable_space / "vectors.npz")
        vfonts = json.loads((args.variable_space / "fonts.json").read_text())
        var_data = (vnpz["vectors"].astype(np.float32), vnpz["scale"].astype(np.float32), vfonts)

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])

    atlas_cache: Dict[tuple, rfa.AtlasFont] = {}

    def get_atlas(ref: rfa.AtlasRef) -> rfa.AtlasFont:
        k = (str(ref.atlas_dir), ref.key)
        if k not in atlas_cache:
            atlas_cache[k] = rfa.AtlasFont(ref)
        return atlas_cache[k]

    cases = list(source_cases(args.wavestead))
    if args.image and args.text:
        cases = [(args.image.stem, args.image, tuple(args.box) if args.box else None, args.text, False)]

    results = []
    panels = []
    for label, path, box, text, curved in cases:
        if box is None and not curved:
            with Image.open(path) as im:
                box = (0, 0, im.width, im.height)
        gray = read_crop(path, box, curved=curved, remove_teal=(label == "wavestead"))
        q_crop = rfa.ink_bounds(gray)
        q_norm = rfa.normalize_word(gray, size=rfa._canonical_size(text))
        q_spans, q_chars = rfa._extract_alnum_spans(q_crop, text) if q_crop is not None else (None, [])

        q_emb = rfa.embed_query(session, gray)
        emb_scores = np.einsum("nd,d->n", vectors, q_emb)
        order = np.argsort(-emb_scores, kind="stable")

        short_idxs, desc_dists = rfa.select_fused_shortlist(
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
        rank_lookup = {int(order[pos]): pos + 1 for pos in range(min(len(order), max(args.embed_pool * 2, 2000)))}

        fitted = []
        for idx_i in short_idxs:
            s = styles[idx_i]
            ref = rfa.resolve_atlas(atlas_lookup, s)
            if ref is None:
                continue
            fit = rfa.fit_atlas_to_query(
                gray,
                text,
                get_atlas(ref),
                query_norm=q_norm,
                query_crop=q_crop,
                query_spans=q_spans,
            )
            if fit is None:
                continue
            true_rank = rank_lookup.get(idx_i)
            if true_rank is None:
                pos = np.flatnonzero(order == idx_i)
                true_rank = int(pos[0]) + 1 if len(pos) else -1
            fitted.append({
                "index": idx_i,
                "atlas_dir": ref.atlas_dir,
                "atlas_key": ref.key,
                "style_name": s["style_name"],
                "family_name": s["family_name"],
                "foundry": s.get("foundry", ref.foundry),
                "source": s.get("source", "google"),
                "embedding_rank": true_rank,
                "embedding_score": float(emb_scores[idx_i]),
                "desc_dist": desc_dists.get(idx_i),
                **fit,
            })

        fitted.sort(key=lambda e: (-e["score"], e["embedding_rank"]))
        substitutes = {}
        variable_subs = []
        if fitted:
            best = fitted[0]
            substitutes = rank_google_substitutes(
                best["atlas_dir"] / "atlas",
                best["atlas_key"],
                g_vecs,
                g_scale,
                g_meta,
                top=args.subs_top,
            )
            if var_data is not None:
                variable_subs = rank_variable_substitutes(
                    best["atlas_dir"] / "atlas",
                    best["atlas_key"],
                    var_data[0],
                    var_data[1],
                    var_data[2],
                    top=args.subs_top,
                )

        top_refs = [
            {k: v for k, v in e.items() if k not in ("canvas", "atlas_dir")}
            for e in fitted[:args.top]
        ]
        results.append({
            "case": label,
            "text": text,
            "shortlist": len(short_idxs),
            "covered_with_atlas": len(fitted),
            "top_adobe_matches": top_refs,
            "google_substitutes_from_top1": substitutes,
            "variable_substitutes_from_top1": variable_subs,
        })
        panels.append((f"{label}: {text!r}", gray, fitted[:4]))

    args.out.mkdir(parents=True, exist_ok=True)
    rfa.render_comparison_sheet(panels, args.out / "adobe-overlays.png")
    report = {
        "scope": "Private end-to-end prototype: logo crop -> FontID + descriptor fusion -> atlas pixel verification "
                 "-> Google/OFL typographic-space substitutes. Original logo identities remain unverified.",
        "index_styles": len(styles),
        "google_space_styles": len(g_meta),
        "seconds": round(time.perf_counter() - t0, 2),
        "cases": results,
    }
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", type=Path, required=True)
    p.add_argument("--atlas-dir", type=Path, action="append", required=True)
    p.add_argument("--google-space", type=Path, required=True)
    p.add_argument("--variable-space", type=Path, help="Optional typographic-variable-index directory")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--descriptors", type=Path)
    p.add_argument("--wavestead", type=Path)
    p.add_argument("--image", type=Path)
    p.add_argument("--text", type=str)
    p.add_argument("--box", type=int, nargs=4, metavar=("L", "T", "R", "B"))
    p.add_argument("--shortlist", type=int, default=60)
    p.add_argument("--per-family", type=int, default=2)
    p.add_argument("--embed-pool", type=int, default=800)
    p.add_argument("--keep-embed", type=int, default=25)
    p.add_argument("--global-desc", type=int, default=10)
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--subs-top", type=int, default=5)
    return p.parse_args(argv)


if __name__ == "__main__":
    rep = run_pipeline(parse_args())
    print(json.dumps(rep, indent=2))
