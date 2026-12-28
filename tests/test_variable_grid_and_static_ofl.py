"""Unit tests for kerning valley splitting, variable-axis grid sampling, and static OFL export."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from scripts.build_variable_grid_index import _sample_axis_presets
from scripts.export_web_static_ofl_index import export_static_ofl_index, parse_static_variant
from scripts.export_web_variable_index import export_web_index
from scripts.rerank_from_atlases import _extract_alnum_spans, _split_touching_spans


def test_split_touching_spans_splits_deep_kerning_valley() -> None:
    # Synthetic touching pair ("LA"-like): two 12px-tall dark stems joined by a 1px bridge at x=8..9.
    h, w = 20, 24
    crop = np.full((h, w), 255, dtype=np.uint8)
    crop[4:16, 2:8] = 0
    crop[15:16, 8:10] = 0  # 1px kerning touch (height 1 vs local peak 12 -> ratio 0.083 <= 0.65)
    crop[4:16, 10:16] = 0
    crop[4:16, 19:22] = 0  # third separate glyph 'I'

    raw_spans = [(2, 16), (19, 22)]
    split = _split_touching_spans(crop, raw_spans, target_count=3)
    assert split is not None and len(split) == 3
    assert split[0][0] == 2 and 8 <= split[0][1] <= 10
    assert split[1][0] == split[0][1] and split[1][1] == 16
    assert split[2] == (19, 22)


def test_extract_alnum_spans_recovers_tight_touching_word() -> None:
    # Dark ink on white background (255 = white, 0 = black ink)
    img = np.full((24, 30), 255, dtype=np.uint8)
    img[4:18, 3:9] = 0
    img[17:18, 9:11] = 0  # touching foot
    img[4:18, 11:17] = 0
    img[4:18, 21:26] = 0
    spans, chars = _extract_alnum_spans(img, "LAN")
    assert spans is not None and len(spans) == 3
    assert chars == ["L", "A", "N"]


def test_sample_axis_presets_default_first_and_crosses_wght_wdth() -> None:
    axes = [
        ["wght", 200.0, 400.0, 900.0],
        ["wdth", 75.0, 100.0, 125.0],
        ["opsz", 8.0, 14.0, 72.0],
    ]
    presets = _sample_axis_presets(axes)
    # First preset must always be exact default tuple.
    assert presets[0][0] == (400.0, 100.0, 14.0)
    assert presets[0][1] == {"wght": 400.0, "wdth": 100.0}
    # Includes condensed, normal, and extended widths + multiple weights.
    wdths = {p[1]["wdth"] for p in presets}
    wghts = {p[1]["wght"] for p in presets}
    assert {75.0, 100.0, 125.0}.issubset(wdths)
    assert len(wghts) >= 4
    # Non-sampled axes stay pinned to default.
    assert all(p[0][2] == 14.0 for p in presets)


def test_export_web_variable_index_places_primary_defaults_at_rows_0_to_count(tmp_path: Path) -> None:
    src = tmp_path / "grid"
    src.mkdir()
    dim = 126
    features = [f"f_{i}" for i in range(dim)]
    fonts = [
        {"family": "alpha sans", "path": "/local/secret/Alpha.ttf", "axes": [["wght", 100, 400, 900]]},
        {"family": "beta serif", "path": "/local/secret/Beta.ttf", "axes": [["wght", 300, 400, 700]]},
    ]
    # Grouped by font in input: font 0 has 2 rows (default 400, bold 750), font 1 has 2 rows (default 400, bold 700).
    vecs = np.zeros((4, dim), dtype=np.float32)
    vecs[0, :] = 1.0  # font 0 default
    vecs[1, :] = 2.0  # font 0 bold
    vecs[2, :] = 3.0  # font 1 default
    vecs[3, :] = 4.0  # font 1 bold
    instances = [
        {"font_index": 0, "preset": {"wght": 400.0}},
        {"font_index": 0, "preset": {"wght": 750.0}},
        {"font_index": 1, "preset": {"wght": 400.0}},
        {"font_index": 1, "preset": {"wght": 700.0}},
    ]
    np.savez_compressed(src / "vectors.npz", vectors=vecs, scale=np.ones(dim, dtype=np.float32))
    (src / "features.json").write_text(json.dumps(features), encoding="utf-8")
    (src / "fonts.json").write_text(json.dumps(fonts), encoding="utf-8")
    (src / "instances.json").write_text(json.dumps(instances), encoding="utf-8")

    out = tmp_path / "web_var"
    summary = export_web_index(src, out)
    assert summary["count"] == 2
    assert summary["instances"] == 4

    meta_raw = (out / "variable-index.json").read_text(encoding="utf-8")
    assert "/local/secret" not in meta_raw
    meta = json.loads(meta_raw)
    # Rows 0 and 1 must be primary default instances for font 0 and font 1!
    assert meta["instances"][0] == {"f": 0, "a": {"wght": 400.0}}
    assert meta["instances"][1] == {"f": 1, "a": {"wght": 400.0}}
    f16 = np.fromfile(out / "variable-vectors.f16.bin", dtype=np.float16).reshape(4, dim)
    assert float(f16[0, 0]) == 1.0
    assert float(f16[1, 0]) == 3.0


def test_export_static_ofl_index_quantizes_nans_and_deduplicates_clones(tmp_path: Path) -> None:
    assert parse_static_variant("SemiBold Italic", ["400", "400i", "600", "600i", "700"]) == ("600", "italic")
    assert parse_static_variant("ExtraBold", ["400", "700"]) == ("700", "normal")

    src = tmp_path / "static_src"
    src.mkdir()
    dim = 126
    features = ["terminal_flare" if i == 70 else f"f_{i}" for i in range(dim)]
    styles = [
        {"key": "s0", "family_name": "Noto Sans Telugu", "style_name": "Bold", "local_path": "/Users/secret/a.ttf"},
        {"key": "s1", "family_name": "Noto Sans", "style_name": "Bold", "local_path": "/Users/secret/b.ttf"},
        {"key": "s2", "family_name": "EB Garamond", "style_name": "Italic", "local_path": "/Users/secret/c.ttf"},
        {"key": "s3", "family_name": "Unlisted Private", "style_name": "Regular", "local_path": "/Users/secret/d.ttf"},
    ]
    vecs = np.full((4, dim), 0.5, dtype=np.float32)
    vecs[0, 10] = np.nan
    vecs[1, 10] = np.nan  # exact clone of s0, should upgrade to Latin "Noto Sans"
    vecs[2, :] = 1.25
    vecs[2, 70] = 1.45

    np.savez_compressed(src / "vectors.npz", vectors=vecs, scale=np.full(dim, 0.2, dtype=np.float32))
    (src / "features.json").write_text(json.dumps(features), encoding="utf-8")
    (src / "styles.json").write_text(json.dumps(styles), encoding="utf-8")

    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        json.dumps([
            {"family": "Noto Sans Telugu", "category": "Sans Serif", "variants": ["400", "700"]},
            {"family": "Noto Sans", "category": "Sans Serif", "variants": ["400", "700"]},
            {"family": "EB Garamond", "category": "Serif", "variants": ["400", "400i", "700"]},
        ]),
        encoding="utf-8",
    )

    out = tmp_path / "static_out"
    res = export_static_ofl_index(src, catalog, out)
    assert res["styles"] == 2
    assert res["families"] == 2

    raw_json = (out / "static-ofl-index.json").read_text(encoding="utf-8")
    assert "/Users/" not in raw_json
    assert "Unlisted" not in raw_json
    meta = json.loads(raw_json)
    assert meta["families"] == ["Noto Sans", "EB Garamond"]
    assert meta["styles"] == [[0, 700, 0], [1, 400, 1]]

    q = np.fromfile(out / "static-ofl-vectors.i8.bin", dtype=np.int8).reshape(2, dim)
    assert int(q[0, 10]) == -128  # NaN sentinel preserved
    deq = float(meta["q_center"][70]) + int(q[1, 70]) * float(meta["q_step"][70])
    assert abs(deq - 1.45) < 0.02
