"""Focused tests for raster glyph atlas compositing and reranking."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts import rerank_from_atlases as rfa


def _draw_synthetic_atlas(tmp_path: Path, key: str, style_name: str, slug: str, scale_x: float = 1.0,
                          stroke: int = 5, glyph_ok: str = "1") -> rfa.AtlasRef:
    """Create a tiny deterministic A-Z/a-z atlas with distinct geometric shapes."""
    atlas_root = tmp_path / "atlases"
    atlas_dir = atlas_root / "atlas"
    atlas_dir.mkdir(parents=True, exist_ok=True)
    h = 96
    baseline = 70
    cap = 44
    chars = list("ABCEFHILNORT")
    glyph_w = max(12, int(round(32 * scale_x)))
    pad = 4
    total_w = len(chars) * (glyph_w + 2 * pad)
    img = Image.new("L", (total_w, h), 255)
    draw = ImageDraw.Draw(img)
    glyph_meta = []
    x = 0
    for ch in chars:
        x0 = x
        x1 = x + glyph_w + 2 * pad
        l = x + pad
        r = x + pad + glyph_w - 1
        top = baseline - cap
        bot = baseline
        if ch == "A":
            draw.line([(l, bot), ((l + r) // 2, top), (r, bot)], fill=0, width=stroke)
            draw.line([(l + 4, (top + bot) // 2 + 4), (r - 4, (top + bot) // 2 + 4)], fill=0, width=stroke)
        elif ch == "L":
            draw.line([(l + 2, top), (l + 2, bot), (r - 2, bot)], fill=0, width=stroke)
        elif ch == "T":
            draw.line([(l, top + 2), (r, top + 2)], fill=0, width=stroke)
            draw.line([((l + r) // 2, top), ((l + r) // 2, bot)], fill=0, width=stroke)
        elif ch == "E":
            draw.line([(l + 2, top), (l + 2, bot)], fill=0, width=stroke)
            for yy in (top + 2, (top + bot) // 2, bot - 2):
                draw.line([(l + 2, yy), (r - 2, yy)], fill=0, width=stroke)
        elif ch == "N":
            draw.line([(l + 2, bot), (l + 2, top), (r - 2, bot), (r - 2, top)], fill=0, width=stroke)
        elif ch == "H":
            draw.line([(l + 2, top), (l + 2, bot)], fill=0, width=stroke)
            draw.line([(r - 2, top), (r - 2, bot)], fill=0, width=stroke)
            draw.line([(l + 2, (top + bot) // 2), (r - 2, (top + bot) // 2)], fill=0, width=stroke)
        elif ch == "O":
            draw.ellipse([l + 2, top, r - 2, bot], outline=0, width=stroke)
        elif ch == "C":
            draw.arc([l + 2, top, r - 2, bot], start=40, end=320, fill=0, width=stroke)
        elif ch == "B":
            draw.line([(l + 2, top), (l + 2, bot)], fill=0, width=stroke)
            draw.rectangle([l + 2, top, r - 3, (top + bot) // 2], outline=0, width=stroke)
            draw.rectangle([l + 2, (top + bot) // 2, r - 1, bot], outline=0, width=stroke)
        elif ch == "F":
            draw.line([(l + 2, top), (l + 2, bot)], fill=0, width=stroke)
            draw.line([(l + 2, top + 2), (r - 2, top + 2)], fill=0, width=stroke)
            draw.line([(l + 2, (top + bot) // 2), (r - 6, (top + bot) // 2)], fill=0, width=stroke)
        elif ch == "I":
            draw.line([((l + r) // 2, top), ((l + r) // 2, bot)], fill=0, width=stroke)
        elif ch == "R":
            draw.line([(l + 2, top), (l + 2, bot)], fill=0, width=stroke)
            draw.rectangle([l + 2, top, r - 2, (top + bot) // 2], outline=0, width=stroke)
            draw.line([(l + 6, (top + bot) // 2), (r - 2, bot)], fill=0, width=stroke)
        glyph_meta.append({"c": ch, "x0": x0, "x1": x1, "gap": 6.0})
        x = x1

    img.save(atlas_dir / f"{key}.g.png")
    meta = {
        "slug": slug,
        "family_name": style_name.split()[0],
        "style_name": style_name,
        "foundry": "TestFoundry",
        "key": key,
        "band": {"h": h, "baseline": baseline, "cap": cap},
        "glyphs": glyph_meta,
        "track": 6.0,
        "space": 24.0,
        "glyph_ok": glyph_ok == "1",
    }
    (atlas_dir / f"{key}.json").write_text(json.dumps(meta))

    csv_path = atlas_root / "index.csv"
    write_header = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["key", "slug", "family_name", "style_name", "foundry", "source", "glyph_ok"])
        if write_header:
            w.writeheader()
        w.writerow({
            "key": key,
            "slug": slug,
            "family_name": style_name.split()[0],
            "style_name": style_name,
            "foundry": "TestFoundry",
            "source": "adobe-screenshot",
            "glyph_ok": glyph_ok,
        })
    return rfa.AtlasRef(atlas_root, key, slug, style_name.split()[0], style_name, "TestFoundry")


def test_load_and_resolve_atlas_skips_bad_glyph_ok(tmp_path: Path):
    _draw_synthetic_atlas(tmp_path, "good__n4", "Good Regular", "good", glyph_ok="1")
    _draw_synthetic_atlas(tmp_path, "bad__n4", "Bad Regular", "bad", glyph_ok="0")
    lookup = rfa.load_atlas_index([tmp_path / "atlases"])
    assert rfa.resolve_atlas(lookup, {"slug": "good", "family_name": "Good", "style_name": "Good Regular"}) is not None
    assert rfa.resolve_atlas(lookup, {"slug": "bad", "family_name": "Bad", "style_name": "Bad Regular"}) is None
    # Normalized fallback when slug differs.
    assert rfa.resolve_atlas(lookup, {"slug": "", "family_name": "good", "style_name": "GOOD-REGULAR"}) is not None


def test_composite_word_handles_spaces_case_and_negative_tracking(tmp_path: Path):
    ref = _draw_synthetic_atlas(tmp_path, "demo__n4", "Demo Regular", "demo")
    font = rfa.AtlasFont(ref)
    out_std = rfa.composite_word(font, "a b", tracking=0.0)
    assert out_std is not None
    gray_std, boxes_std = out_std
    assert [b[0] for b in boxes_std] == ["a", "b"]
    assert gray_std.shape[0] == 96

    out_wide = rfa.composite_word(font, "AB", tracking=0.3)
    out_tight = rfa.composite_word(font, "AB", tracking=-0.05)
    assert out_wide is not None and out_tight is not None
    assert out_wide[0].shape[1] > out_tight[0].shape[1]
    # Negative tracking must darken-blend without erasing existing ink.
    assert (out_tight[0] < 128).sum() > 100


def test_fit_prefers_matching_width_and_weight_under_tracking_shift(tmp_path: Path):
    ref_true = _draw_synthetic_atlas(tmp_path, "true__n4", "True Regular", "true", scale_x=1.0, stroke=5)
    ref_wide = _draw_synthetic_atlas(tmp_path, "wide__n4", "Wide Regular", "wide", scale_x=1.45, stroke=5)
    ref_bold = _draw_synthetic_atlas(tmp_path, "bold__n7", "Bold Heavy", "bold", scale_x=1.0, stroke=11)

    f_true = rfa.AtlasFont(ref_true)
    f_wide = rfa.AtlasFont(ref_wide)
    f_bold = rfa.AtlasFont(ref_bold)

    # Render query with substantial extra tracking and downsample to mimic a logo crop.
    query_hi, _ = rfa.composite_word(f_true, "LANTERN", tracking=0.28)
    query_lo = np.asarray(Image.fromarray(query_hi).resize((query_hi.shape[1] // 2, query_hi.shape[0] // 2), Image.BICUBIC))
    q_norm = rfa.normalize_word(query_lo)
    q_crop = rfa.ink_bounds(query_lo)
    q_spans = rfa.segment_word_columns(query_lo, len("LANTERN"))
    assert q_spans is not None and len(q_spans) == len("LANTERN")

    s_true = rfa.fit_atlas_to_query(query_lo, "LANTERN", f_true, query_norm=q_norm, query_crop=q_crop, query_spans=q_spans)
    s_wide = rfa.fit_atlas_to_query(query_lo, "LANTERN", f_wide, query_norm=q_norm, query_crop=q_crop, query_spans=q_spans)
    s_bold = rfa.fit_atlas_to_query(query_lo, "LANTERN", f_bold, query_norm=q_norm, query_crop=q_crop, query_spans=q_spans)

    assert s_true is not None and s_wide is not None and s_bold is not None
    assert s_true["score"] > s_wide["score"] + 0.08
    assert s_true["score"] > s_bold["score"] + 0.08
    assert s_true["char_score"] is not None and s_true["char_score"] > s_wide["char_score"]
    assert abs(s_true["tracking"] - 0.28) <= 0.08


def test_render_overlay_and_comparison_sheet(tmp_path: Path):
    ref = _draw_synthetic_atlas(tmp_path, "ov__n4", "Ov Regular", "ov")
    font = rfa.AtlasFont(ref)
    gray, _ = rfa.composite_word(font, "ECHO", tracking=0.1)
    fit = rfa.fit_atlas_to_query(gray, "ECHO", font)
    assert fit is not None
    ov = rfa.render_overlay(gray, fit["canvas"], width=240, height=60)
    assert ov.size == (240, 60) and ov.mode == "RGB"
    out_sheet = tmp_path / "sheet.png"
    rfa.render_comparison_sheet(
        [("demo", gray, [{"style_name": "Ov Regular", "source": "adobe", "embedding_score": 0.9, **fit}])],
        out_sheet,
    )
    assert out_sheet.exists() and out_sheet.stat().st_size > 1000


def test_extract_alnum_spans_ignores_periods_and_refines_tracking(tmp_path: Path):
    ref = _draw_synthetic_atlas(tmp_path, "dot__n4", "Dot Regular", "dot")
    font = rfa.AtlasFont(ref)
    gray, _ = rfa.composite_word(font, "LANTERN. ECHO.", tracking=0.17)
    # Paint two tiny period dots so the crop mimics OCR text with trailing periods.
    canvas = Image.fromarray(gray).convert("L")
    draw = ImageDraw.Draw(canvas)
    # Insert space+dot near the middle and end by widening slightly.
    arr = np.asarray(canvas)
    crop = rfa.ink_bounds(arr)
    assert crop is not None
    # Simulate two small low-height dots placed cleanly at baseline in padded margins.
    padded = np.full((crop.shape[0], crop.shape[1] + 24), 255, dtype=np.uint8)
    padded[:, :crop.shape[1]] = crop
    padded[-5:-1, crop.shape[1] + 4:crop.shape[1] + 8] = 0
    padded[-5:-1, crop.shape[1] + 14:crop.shape[1] + 18] = 0
    spans, chars = rfa._extract_alnum_spans(padded, "LANTERN. ECHO.")
    assert spans is not None and "".join(chars) == "LANTERNECHO"

    # Fine tracking refinement should land closer to 0.17 than the coarse step 0.14 or 0.22.
    fit = rfa.fit_atlas_to_query(padded, "LANTERN. ECHO.", font)
    assert fit is not None
    assert fit["char_score"] is not None
    assert abs(fit["tracking"] - 0.17) <= 0.04
