"""Extensive edge-case, invariance, and security tests for the atlas verifier stack."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from scripts import build_atlas_descriptors as bad
from scripts import export_web_variable_index as ewvi
from scripts import logo_to_opensource as lto
from scripts import match_logo as ml
from scripts import rerank_from_atlases as rfa
from tests.test_rerank_from_atlases import _draw_synthetic_atlas


# ---------------------------------------------------------------------------
# rerank_from_atlases edge cases
# ---------------------------------------------------------------------------

def test_canonical_size_clamps_short_and_long_strings():
    assert rfa._canonical_size("") == (192, 32)
    assert rfa._canonical_size("LANTERN") == (192, 32)
    assert rfa._canonical_size("A" * 20) == (280, 32)
    assert rfa._canonical_size("A" * 100) == (512, 32)


def test_composite_word_empty_and_punctuation_only_returns_none(tmp_path: Path):
    ref = _draw_synthetic_atlas(tmp_path, "p__n4", "P Regular", "p")
    font = rfa.AtlasFont(ref)
    assert rfa.composite_word(font, "") is None
    assert rfa.composite_word(font, "   ") is None
    assert rfa.composite_word(font, "...---!!!") is None


def test_composite_word_darken_blend_never_erases_ink(tmp_path: Path):
    ref = _draw_synthetic_atlas(tmp_path, "db__n4", "DB Regular", "db")
    font = rfa.AtlasFont(ref)
    single, _ = rfa.composite_word(font, "O", tracking=0.0)
    pair, _ = rfa.composite_word(font, "OO", tracking=-0.18)
    assert single is not None and pair is not None
    # Dark ink pixel count of overlapping "OO" must be >= single "O".
    assert (pair < 128).sum() >= (single < 128).sum()


def test_extract_alnum_spans_handles_empty_and_punctuation_mismatch():
    blank = np.full((32, 64), 255, dtype=np.uint8)
    spans, chars = rfa._extract_alnum_spans(blank, "TEST")
    assert spans is None and chars == []

    spans2, chars2 = rfa._extract_alnum_spans(blank, "...")
    assert spans2 is None and chars2 == []


def test_select_fused_shortlist_respects_per_family_and_no_desc(tmp_path: Path):
    lookup = rfa.load_atlas_index([tmp_path / "missing"])
    styles = [
        {"slug": "a", "family_name": "Alpha", "style_name": "Alpha Regular"},
        {"slug": "a", "family_name": "Alpha", "style_name": "Alpha Medium"},
        {"slug": "a", "family_name": "Alpha", "style_name": "Alpha Bold"},
        {"slug": "b", "family_name": "Beta", "style_name": "Beta Regular"},
        {"slug": "c", "family_name": "Gamma", "style_name": "Gamma Regular"},
    ]
    order = np.array([0, 1, 2, 3, 4], dtype=np.int64)
    short, dists = rfa.select_fused_shortlist(order, styles, lookup, shortlist=4, per_family=2, desc_cache=None)
    assert short == [0, 1, 3, 4]  # Alpha Bold (2) capped by per_family=2
    assert dists == {}


def test_fit_atlas_rejects_low_coverage_and_blank_query(tmp_path: Path):
    ref = _draw_synthetic_atlas(tmp_path, "cov__n4", "Cov Regular", "cov")
    font = rfa.AtlasFont(ref)
    comp, _ = rfa.composite_word(font, "LANTERN", tracking=0.0)
    # Query text mostly missing from synthetic atlas ("ABCEFHILNORT").
    assert rfa.fit_atlas_to_query(comp, "ZZZZZZZQQQQQ", font) is None
    blank = np.full((32, 128), 255, dtype=np.uint8)
    assert rfa.fit_atlas_to_query(blank, "LANTERN", font) is None


# ---------------------------------------------------------------------------
# build_atlas_descriptors edge cases & subset parity
# ---------------------------------------------------------------------------

def test_extract_glyph_stats_rejects_blank_and_1px():
    assert bad.extract_glyph_stats(np.full((1, 20), 0, dtype=np.uint8)) is None
    assert bad.extract_glyph_stats(np.full((20, 20), 255, dtype=np.uint8)) is None
    img = np.full((20, 20), 255, dtype=np.uint8)
    img[2:18, 8:12] = 0
    stats = bad.extract_glyph_stats(img)
    assert stats is not None
    tw, th, dens, stem = stats
    assert tw == 4 and th == 16 and 0.9 < dens <= 1.0 and stem == 4.0


def test_score_descriptors_subset_matches_full_matrix(tmp_path: Path):
    ref0 = _draw_synthetic_atlas(tmp_path, "s0__n4", "S0 Regular", "s0", scale_x=0.85, stroke=3)
    _draw_synthetic_atlas(tmp_path, "s1__n4", "S1 Regular", "s1", scale_x=1.0, stroke=5)
    _draw_synthetic_atlas(tmp_path, "s2__n4", "S2 Regular", "s2", scale_x=1.35, stroke=8)
    _draw_synthetic_atlas(tmp_path, "s3__n4", "S3 Regular", "s3", scale_x=1.6, stroke=11)

    cp = tmp_path / "desc.npz"
    bad.build_cache([tmp_path / "atlases"], cp, workers=1)
    cache = bad.load_descriptor_cache(cp)
    comp, _ = rfa.composite_word(rfa.AtlasFont(ref0), "LANTERN", tracking=0.1)
    crop = rfa.ink_bounds(comp)
    spans, chars = rfa._extract_alnum_spans(crop, "LANTERN")
    assert spans is not None

    full = bad.score_descriptors(cache, crop, spans, chars, None)
    subset_rows = np.array([2, 0, 3], dtype=np.int32)
    sub = bad.score_descriptors(cache, crop, spans, chars, subset_rows)
    assert full is not None and sub is not None
    assert np.allclose(sub, full[subset_rows], atol=1e-6)


# ---------------------------------------------------------------------------
# dedup / flare / Latin priority invariants
# ---------------------------------------------------------------------------

def test_dedup_priority_prefers_latin_over_plain_over_non_latin_and_color():
    v = np.full(72, 0.5, dtype=np.float32)
    v[70] = 0.7
    vecs = np.stack([v.copy() for _ in range(5)])
    names = ["bitcount ink", "anek gujarati", "plain family", "kalnia glaze", "anek latin"]
    picked = lto._dedup_and_filter_candidates(
        np.arange(5, dtype=np.int64), vecs, v, top=1, flare_gate=True, dedup_tol=0.012, names=names,
    )
    assert picked == [4]  # "anek latin" wins over plain, non-latin, ink, glaze

    # Without a "latin" variant, plain family beats non-latin / color clones.
    picked_no_latin = lto._dedup_and_filter_candidates(
        np.array([0, 1, 2, 3], dtype=np.int64), vecs[:4], v, top=1, flare_gate=True, dedup_tol=0.012, names=names[:4],
    )
    assert picked_no_latin == [2]


def test_dedup_fallback_returns_top_when_no_serif_candidates_exist():
    v_q = np.full(72, 0.5, dtype=np.float32)
    v_q[70] = 1.4  # serif target
    v_a = v_q.copy()
    v_a[70] = 0.7
    v_b = v_q.copy()
    v_b[70] = 0.7
    v_b[0:5] = 0.9  # mean_abs_diff = 2.0 / 72 = 0.028 > dedup_tol (distinct font)
    vecs = np.stack([v_a, v_b])
    picked = lto._dedup_and_filter_candidates(
        np.array([0, 1], dtype=np.int64), vecs, v_q, top=2, flare_gate=True, dedup_tol=0.012,
    )
    assert picked == [0, 1]


# ---------------------------------------------------------------------------
# export_web_variable_index guards
# ---------------------------------------------------------------------------

def test_export_web_variable_index_rejects_adobe_and_shape_mismatch(tmp_path: Path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "features.json").write_text(json.dumps([f"f{i}" for i in range(4)]))
    (src / "fonts.json").write_text(json.dumps([{"path": "/x.ttf", "family": "Adobe Fake", "axes": []}]))
    np.savez(src / "vectors.npz", vectors=np.zeros((1, 4), np.float32), scale=np.ones(4, np.float32))
    with pytest.raises(ValueError, match="non-OFL"):
        ewvi.export_web_index(src, tmp_path / "out1")

    (src / "fonts.json").write_text(json.dumps([{"path": "/x.ttf", "family": "Valid", "axes": []}]))
    np.savez(src / "vectors.npz", vectors=np.zeros((2, 4), np.float32), scale=np.ones(4, np.float32))
    with pytest.raises(ValueError, match="Shape mismatch"):
        ewvi.export_web_index(src, tmp_path / "out2")


# ---------------------------------------------------------------------------
# match_logo security (HTML escaping) & graceful empty handling
# ---------------------------------------------------------------------------

def test_match_logo_report_escapes_html_and_handles_empty_matches(tmp_path: Path):
    ov = tmp_path / "ov.png"
    Image.new("RGB", (32, 16), "white").save(ov)
    case = {
        "case": "xss",
        "text": "<script>alert(1)</script>",
        "top_adobe_matches": [],
        "google_substitutes_from_top1": {},
    }
    out = ml.write_single_report(tmp_path / "report.html", case, ov, None, [])
    body = out.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in body


def test_check_var_fonts_accessible_handles_missing_and_valid(tmp_path: Path):
    assert ml._check_var_fonts_accessible(None) is False
    assert ml._check_var_fonts_accessible(tmp_path / "nope") is False
    vs = tmp_path / "vs"
    vs.mkdir()
    fake = tmp_path / "font.ttf"
    fake.write_bytes(b"ok")
    (vs / "fonts.json").write_text(json.dumps([{"path": str(fake), "family": "Demo", "axes": []}]))
    assert ml._check_var_fonts_accessible(vs) is True
