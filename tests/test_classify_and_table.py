"""Tests for automatic typographic classification and offline Adobe-to-OFL table."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from scripts import build_adobe_to_ofl_table as btbl
from scripts import classify_atlas_styles as cas
from scripts.typographic_space import FEATURES, distances


def _make_vec(
    flare: float = 0.72,
    stroke: float = 0.14,
    h_stroke: float = 0.12,
    width: float = 0.70,
    mono: bool = False,
    slant: float = 0.0,
) -> np.ndarray:
    v = np.full(len(FEATURES), np.nan, dtype=np.float32)
    idx = {f: i for i, f in enumerate(FEATURES)}
    for i, ch in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"):
        if mono:
            v[i] = width
        else:
            v[i] = 0.25 * width if ch in "iIljt" else (1.35 * width if ch in "WMmw" else width)
    v[idx["x_height"]] = 0.70
    v[idx["ascender"]] = 1.0
    v[idx["descender"]] = 0.25
    v[idx["overshoot"]] = 0.02
    v[idx["stroke"]] = stroke
    v[idx["vertical_stroke"]] = stroke
    v[idx["horizontal_stroke"]] = h_stroke
    v[idx["slant"]] = slant
    v[idx["terminal_flare"]] = flare
    v[idx["density"]] = 0.35
    v[idx["O_var_x"]] = 0.13
    v[idx["O_var_y"]] = 0.13
    return v


def test_classify_vector_tags_serif_sans_mono_condensed_italic() -> None:
    sans = cas.classify_vector(_make_vec(flare=0.72, stroke=0.14, width=0.52, slant=0.16))
    assert sans["category"] == "Sans Serif"
    assert sans["width_class"] == "condensed"
    assert sans["slant_class"] == "italic"
    assert "geometric" in sans["tags"]

    slab = cas.classify_vector(_make_vec(flare=1.40, stroke=0.16, h_stroke=0.14, width=0.72))
    assert slab["category"] == "Slab Serif"

    mono = cas.classify_vector(_make_vec(flare=1.80, stroke=0.14, width=0.65, mono=True))
    assert mono["category"] == "Monospace"
    assert mono["is_mono"] is True


def test_vectorized_distances_match_typographic_space_exactly() -> None:
    rng = np.random.default_rng(7)
    Q = rng.uniform(0.1, 1.5, size=(5, len(FEATURES))).astype(np.float32)
    C = rng.uniform(0.1, 1.5, size=(12, len(FEATURES))).astype(np.float32)
    Q[0, 3:7] = np.nan
    C[2, 5:10] = np.nan
    scale = rng.uniform(0.05, 0.5, size=len(FEATURES)).astype(np.float32)

    vt, vl, vs = btbl._vectorized_distances_chunk(Q, C, scale, layout_weight=0.5)
    for i in range(len(Q)):
        rt, rl, rs = distances(Q[i], C, scale, layout_weight=0.5)
        np.testing.assert_allclose(vt[i], rt, atol=1e-6)
        np.testing.assert_allclose(vl[i], rl, atol=1e-6)
        np.testing.assert_allclose(vs[i], rs, atol=1e-6)


def test_ofl_category_model_and_sqlite_table_artifacts() -> None:
    model_path = Path("out/typographic-classifications/ofl-category-model.json")
    var_cls_path = Path("out/typographic-classifications/variable-ofl.json")
    db_path = Path("out/adobe-to-ofl-table/adobe_to_ofl.sqlite")
    if not (model_path.exists() and var_cls_path.exists() and db_path.exists()):
        pytest.skip("Local classification/table artifacts not built")

    model = json.loads(model_path.read_text(encoding="utf-8"))
    assert model["cv_5fold_family_accuracy"] >= 0.94
    assert "zero Adobe" in model["source"]

    var_doc = json.loads(var_cls_path.read_text(encoding="utf-8"))
    serif_uncat = [
        r for r in var_doc["styles"]
        if not r.get("catalog_category") and "serif" in r["family_name"].casefold()
    ]
    assert len(serif_uncat) >= 30
    assert all(r["category"] == "Serif" for r in serif_uncat)

    # Classic substitution sanity checks purely from numeric descriptors.
    gar = btbl.lookup(db_path, "Adobe Garamond Pro Regular", limit=1)
    assert gar and gar[0]["category"] == "Serif"
    assert any("garamond" in x["family"].casefold() for x in gar[0]["static_ofl"][:3])

    fut = btbl.lookup(db_path, "Futura PT Book", limit=1)
    assert fut and fut[0]["category"] == "Sans Serif"
    assert any("jost" in x["family"].casefold() for x in fut[0]["variable_ofl"][:3])


def test_extract_alnum_spans_recovers_touching_lowres_glyphs() -> None:
    from scripts.rerank_from_atlases import _extract_alnum_spans

    # Two dark bars bridged by a light gray JPEG/AA bleed pixel (value 182).
    crop = np.full((18, 22), 255, dtype=np.uint8)
    crop[2:16, 2:7] = 20
    crop[2:16, 7:9] = 182  # AA bridge that defeats single threshold=200
    crop[2:16, 9:14] = 20
    spans, chars = _extract_alnum_spans(crop, "II")
    assert spans is not None and len(spans) == 2 and chars == ["I", "I"]


def test_select_top_static_upgrades_non_latin_clone_to_latin_name() -> None:
    vecs = np.zeros((3, 72), dtype=np.float32)
    vecs[2, :10] = 0.5  # distinct family
    metas = [
        {"family_name": "Noto Sans Malayalam", "style_name": "Noto Sans Malayalam Thin", "key": "k0"},
        {"family_name": "Noto Sans", "style_name": "Noto Sans Thin", "key": "k1"},
        {"family_name": "Inter", "style_name": "Inter Thin", "key": "k2"},
    ]
    dists = np.array([0.20, 0.21, 0.30], dtype=np.float32)
    chosen = btbl._select_top_static(
        dists, dists, dists, vecs, metas, ["Sans Serif"] * 3, "Sans Serif", 0.99, top=2
    )
    fams = [c["family"] for c in chosen]
    assert fams == ["Noto Sans", "Inter"]
