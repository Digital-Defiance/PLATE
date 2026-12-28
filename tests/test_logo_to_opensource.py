"""Focused tests for end-to-end Adobe atlas -> Google/OFL typographic-space handoff."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from scripts import logo_to_opensource as lto
from scripts import typographic_space as ts
from tests.test_rerank_from_atlases import _draw_synthetic_atlas


def test_rank_google_substitutes_returns_balanced_layout_and_style(tmp_path: Path):
    ref_query = _draw_synthetic_atlas(tmp_path, "adobe__n4", "Adobe Regular", "adobe", scale_x=1.0, stroke=5)
    # Build a tiny fake Google typographic-space index using real atlas features.
    doc, glyphs = lto.read_atlas(ref_query.atlas_dir / "atlas", ref_query.key)
    v_match = ts.describe(doc, glyphs)
    v_wide = v_match.copy()
    v_wide[:62] *= 1.5
    v_bold = v_match.copy()
    v_bold[66:72] *= 2.0

    vectors = np.stack([v_wide, v_match, v_bold]).astype(np.float32)
    _, scale = ts.fit_scaler(vectors)
    meta = [
        {"key": "wide", "family_name": "WideGF", "style_name": "WideGF Regular"},
        {"key": "match", "family_name": "MatchGF", "style_name": "MatchGF Regular"},
        {"key": "bold", "family_name": "BoldGF", "style_name": "BoldGF Black"},
    ]

    subs = lto.rank_google_substitutes(ref_query.atlas_dir / "atlas", ref_query.key, vectors, scale, meta, top=3)
    assert set(subs.keys()) == {"balanced", "layout", "style"}
    for mode in ("balanced", "layout", "style"):
        assert subs[mode][0]["key"] == "match"
        assert subs[mode][0]["distance"] <= subs[mode][1]["distance"]

    var_fonts = [
        {"family": "wide var", "axes": [["wght", 100, 400, 700]]},
        {"family": "match var", "axes": [["wght", 100, 400, 700], ["wdth", 75, 100, 125]]},
        {"family": "bold var", "axes": [["wght", 400, 700, 900]]},
    ]
    var_subs = lto.rank_variable_substitutes(ref_query.atlas_dir / "atlas", ref_query.key, vectors, scale, var_fonts, top=2)
    assert len(var_subs) == 2
    assert var_subs[0]["family"] == "match var"
    assert var_subs[0]["axes"] == ["wght", "wdth"]


def test_dedup_and_flare_gate_drops_clones_and_prefers_matching_serif_class():
    # Candidate 0 and 1 share identical Latin vectors (multi-script clones); candidate 2 is serif; 3 is sans.
    v_q = np.full(72, 0.5, dtype=np.float32)
    v_q[70] = 1.35  # serif target flare
    v_clone_a = v_q.copy()
    v_clone_a[70] = 0.70  # sans clone
    v_clone_b = v_clone_a.copy()
    v_serif = v_q.copy()
    v_serif[70] = 1.25
    v_serif[0] = 0.55
    v_sans = v_q.copy()
    v_sans[70] = 0.72
    v_sans[0] = 0.65

    vecs = np.stack([v_clone_a, v_clone_b, v_serif, v_sans])
    order = np.array([0, 1, 2, 3], dtype=np.int64)
    picked = lto._dedup_and_filter_candidates(order, vecs, v_q, top=3, flare_gate=True, dedup_tol=0.012)
    # Serif candidate (2) must lead; duplicate sans clone (1) must be collapsed out.
    assert picked[0] == 2
    assert not (0 in picked and 1 in picked)


def test_load_categories_maps_lowercase_families(tmp_path: Path):
    import json
    from scripts.optimize_logo_axes import _load_categories

    cat_path = tmp_path / "google-catalog.json"
    cat_path.write_text(json.dumps([
        {"family": "Kreon", "category": "Serif"},
        {"family": "Roboto Flex", "category": "Sans Serif"},
    ]))
    cats = _load_categories(cat_path)
    assert cats["kreon"] == "Serif"
    assert cats["roboto flex"] == "Sans Serif"


def test_dedup_prefers_latin_named_family_over_non_latin_clone():
    v = np.full(72, 0.5, dtype=np.float32)
    v[70] = 0.7
    vecs = np.stack([v.copy(), v.copy(), v.copy()])
    names = ["anek telugu", "anek tamil", "anek latin"]
    picked = lto._dedup_and_filter_candidates(
        np.array([0, 1, 2], dtype=np.int64),
        vecs,
        v,
        top=1,
        flare_gate=True,
        dedup_tol=0.012,
        names=names,
    )
    # Even when ``top=1`` stops early, ``anek latin`` later in the list must replace ``anek telugu``.
    assert picked == [2]
