"""Render optimized Google/OFL variable fonts over the 5 real-logo source crops.

Shows source (red) vs tuned variable font (blue) vs overlap (dark) and reports
coarse-to-fine tracked normalized correlation (NCC) and soft overlap directly
against the actual logo pixels.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts import rerank_from_atlases as rfa
from scripts.bench_fontid_real_wordmarks import read_crop, source_cases
from scripts.bench_fontid_text_rerank import ink_bounds


def render_var_font(
    font_path: Path,
    text: str,
    axes_values: Dict[str, float],
    tracking: float = 0.0,
    space_scale: float = 1.0,
    size: int = 96,
) -> Optional[np.ndarray]:
    """Render ``text`` from a variable ``.ttf`` with exact fitted axis values."""
    from fontTools.ttLib import TTFont

    with TTFont(str(font_path), lazy=True) as tt:
        if "fvar" not in tt:
            return None
        axis_tags = [(a.axisTag, a.minValue, a.defaultValue, a.maxValue) for a in tt["fvar"].axes]
    font = ImageFont.truetype(str(font_path), size)
    vals = [
        float(np.clip(axes_values.get(tag, dflt), lo, hi))
        for tag, lo, dflt, hi in axis_tags
    ]
    font.set_variation_by_axes(vals)

    extra = size * tracking
    space_w = max(4.0, font.getlength(" ") * space_scale)
    advances = []
    for i, ch in enumerate(text):
        adv = space_w if ch.isspace() else font.getlength(ch)
        if i < len(text) - 1 and not ch.isspace() and not text[i + 1].isspace():
            adv += extra
        advances.append(adv)
    canvas_w = max(24, int(round(sum(advances))) + size)
    canvas = Image.new("L", (canvas_w, size * 2), 255)
    draw = ImageDraw.Draw(canvas)
    x = float(size // 2)
    y = float(size // 3)
    for ch, adv in zip(text, advances):
        if not ch.isspace():
            draw.text((x, y), ch, font=font, fill=0)
        x += adv
    return np.asarray(canvas)


def fit_var_to_crop(query_gray: np.ndarray, text: str, hit: dict) -> Optional[dict]:
    path = Path(hit["path"])
    axes_vals = hit.get("axes", {})
    canon = rfa._canonical_size(text)
    q_norm = rfa.normalize_word(query_gray, size=canon)
    if q_norm is None:
        return None
    best = None
    for tr in (-0.08, -0.04, 0.0, 0.04, 0.08, 0.14, 0.20, 0.28):
        img = render_var_font(path, text, axes_vals, tracking=tr)
        if img is None:
            continue
        c_norm = rfa.normalize_word(img, size=canon)
        if c_norm is None:
            continue
        s = rfa.score_word_pair(q_norm, c_norm)
        if best is None or s["score"] > best["score"]:
            best = {**s, "tracking": tr, "space_scale": 1.0, "canvas": img}
    if best is None:
        return None
    if " " in text.strip():
        btr = best["tracking"]
        for sp in (0.7, 0.85, 1.25, 1.55, 1.9):
            img = render_var_font(path, text, axes_vals, tracking=btr, space_scale=sp)
            if img is None:
                continue
            c_norm = rfa.normalize_word(img, size=canon)
            if c_norm is None:
                continue
            s = rfa.score_word_pair(q_norm, c_norm)
            if s["score"] > best["score"]:
                best = {**s, "tracking": btr, "space_scale": sp, "canvas": img}
    return best


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--varopt", type=Path, required=True)
    p.add_argument("--wavestead-crop", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()

    src_map = {label: (path, box, text, curved) for label, path, box, text, curved in source_cases(None)}
    data = json.loads(args.varopt.read_text())
    rows = []
    panels: List[Tuple[str, np.ndarray, List[dict]]] = []

    for c in data["cases"]:
        label = c["case"]
        text = c["text"]
        if label == "text-0-source":
            with Image.open(args.wavestead_crop) as im:
                box = (0, 0, im.width, im.height)
            gray = read_crop(args.wavestead_crop, box, curved=False, remove_teal=False)
        else:
            path, box, _txt, curved = src_map[label]
            gray = read_crop(path, box, curved=curved, remove_teal=False)

        fitted_hits = []
        for hit in c["optimized_variable_matches"]:
            fit = fit_var_to_crop(gray, text, hit)
            if fit is None:
                continue
            fitted_hits.append({
                "family": hit["family"],
                "axes": hit["axes"],
                "descriptor_init": hit["initial_distance"],
                "descriptor_opt": hit["score"],
                **fit,
            })
        fitted_hits.sort(key=lambda e: -e["score"])
        panel_entries = []
        for e in fitted_hits[:3]:
            panel_entries.append({
                "style_name": e["family"],
                "family_name": e["family"],
                "source": "var",
                "embedding_rank": f"d{e['descriptor_opt']:.2f}",
                "score": e["score"],
                "char_score": None,
                "tracking": e["tracking"],
                "space_scale": e["space_scale"],
                "canvas": e["canvas"],
            })
        panels.append((f"{label}: {text!r} (tuned variable OFL)", gray, panel_entries))
        rows.append({
            "case": label,
            "text": text,
            "adobe_ref": f"{c['adobe_family']} / {c['adobe_style']}",
            "matches": [{k: v for k, v in e.items() if k != "canvas"} for e in fitted_hits],
        })
        if fitted_hits:
            b = fitted_hits[0]
            print(f"{label:24s} -> {b['family']:20s} ncc={b['ncc']:.3f} soft={b['soft']:.3f} score={b['score']:.3f} tr={b['tracking']:+.2f} sp={b['space_scale']:.2f}")

    args.out.mkdir(parents=True, exist_ok=True)
    rfa.render_comparison_sheet(panels, args.out / "varopt-overlays.png")
    (args.out / "varopt-pixel-scores.json").write_text(json.dumps({"cases": rows}, indent=2) + "\n")
    print(f"Saved {args.out / 'varopt-overlays.png'}")


if __name__ == "__main__":
    main()
