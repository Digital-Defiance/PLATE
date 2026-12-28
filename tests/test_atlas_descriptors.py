"""Focused unit tests for compact atlas descriptor extraction and Stage-1.5 fusion."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from scripts import build_atlas_descriptors as bad
from scripts import rerank_from_atlases as rfa
from tests.test_rerank_from_atlases import _draw_synthetic_atlas


def test_build_and_score_descriptors_ranks_matching_width_and_weight_first(tmp_path: Path):
    ref_true = _draw_synthetic_atlas(tmp_path, "true__n4", "True Regular", "true", scale_x=1.0, stroke=5)
    _draw_synthetic_atlas(tmp_path, "wide__n4", "Wide Regular", "wide", scale_x=1.55, stroke=5)
    _draw_synthetic_atlas(tmp_path, "bold__n7", "Bold Heavy", "bold", scale_x=1.0, stroke=12)

    cache_path = tmp_path / "descriptors.npz"
    summary = bad.build_cache([tmp_path / "atlases"], cache_path, workers=2)
    assert summary["styles"] == 3 and cache_path.exists()

    cache = bad.load_descriptor_cache(cache_path)
    font_true = rfa.AtlasFont(ref_true)
    comp = rfa.composite_word(font_true, "LANTERN", tracking=0.2)
    assert comp is not None
    crop = rfa.ink_bounds(comp[0])
    assert crop is not None
    spans, chars = rfa._extract_alnum_spans(crop, "LANTERN")
    assert spans is not None and "".join(chars) == "LANTERN"

    dists = bad.score_descriptors(cache, crop, spans, chars)
    assert dists is not None and len(dists) == 3
    best_key = cache["keys"][int(np.argmin(dists))]
    assert best_key == "true__n4"
    assert dists[cache["by_key"]["true__n4"]] < dists[cache["by_key"]["wide__n4"]]
    assert dists[cache["by_key"]["true__n4"]] < dists[cache["by_key"]["bold__n7"]]


def test_select_fused_shortlist_rescues_deep_embedding_candidate(tmp_path: Path):
    ref_true = _draw_synthetic_atlas(tmp_path, "true__n4", "True Regular", "true", scale_x=1.0, stroke=5)
    _draw_synthetic_atlas(tmp_path, "wide__n4", "Wide Regular", "wide", scale_x=1.6, stroke=5)
    _draw_synthetic_atlas(tmp_path, "bold__n7", "Bold Heavy", "bold", scale_x=1.0, stroke=12)
    _draw_synthetic_atlas(tmp_path, "thin__n2", "Thin Light", "thin", scale_x=0.75, stroke=2)

    cache_path = tmp_path / "descriptors.npz"
    bad.build_cache([tmp_path / "atlases"], cache_path, workers=2)
    cache = bad.load_descriptor_cache(cache_path)
    lookup = rfa.load_atlas_index([tmp_path / "atlases"])

    styles = [
        {"slug": "wide", "family_name": "Wide", "style_name": "Wide Regular"},
        {"slug": "bold", "family_name": "Bold", "style_name": "Bold Heavy"},
        {"slug": "thin", "family_name": "Thin", "style_name": "Thin Light"},
        {"slug": "true", "family_name": "True", "style_name": "True Regular"},
    ]
    # Pretend FontID ranked the true font LAST (index 3), outside keep_embed=1 and shortlist=2.
    order = np.array([0, 1, 2, 3], dtype=np.int64)
    comp = rfa.composite_word(rfa.AtlasFont(ref_true), "LANTERN", tracking=0.1)
    assert comp is not None
    crop = rfa.ink_bounds(comp[0])
    assert crop is not None
    spans, chars = rfa._extract_alnum_spans(crop, "LANTERN")
    assert spans is not None

    short, dists = rfa.select_fused_shortlist(
        order,
        styles,
        lookup,
        shortlist=2,
        per_family=1,
        desc_cache=cache,
        query_crop=crop,
        query_spans=spans,
        query_chars=chars,
        embed_pool=4,
        keep_embed=1,
    )
    assert 0 in short  # kept top FontID anchor
    assert 3 in short  # rescued by descriptor matching
    assert 3 in dists


def test_fit_atlas_optimizes_space_scale_for_multiword_lines(tmp_path: Path):
    ref = _draw_synthetic_atlas(tmp_path, "sp__n4", "Sp Regular", "sp")
    font = rfa.AtlasFont(ref)
    comp = rfa.composite_word(font, "ONE TWO", tracking=0.04, space_scale=1.65)
    assert comp is not None
    fit = rfa.fit_atlas_to_query(comp[0], "ONE TWO", font)
    assert fit is not None
    assert fit["space_scale"] >= 1.25
    assert fit["word_score"] > 0.8
