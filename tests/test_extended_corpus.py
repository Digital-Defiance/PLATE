"""Smoke test for the 6-scene extended bake-off corpus (gradients, stars, rings, text bars)."""
from __future__ import annotations

from pathlib import Path

from plate.bakeoff.corpus import load_truth, make_extended_corpus


def test_make_extended_corpus_generates_six_valid_ground_truth_scenes(tmp_path: Path) -> None:
    paths = make_extended_corpus(tmp_path)
    assert len(paths) == 6
    names = {p.stem for p in paths}
    assert names == {
        "ext_linear_grad",
        "ext_radial_grad",
        "ext_star5",
        "ext_star6",
        "ext_stroke_ring",
        "ext_text_bars",
    }
    for p in paths:
        assert p.exists()
        truth_json = tmp_path / "truth" / f"{p.stem}.json"
        truth_svg = tmp_path / "truth" / f"{p.stem}.svg"
        assert truth_json.exists() and truth_svg.exists()
        loaded = load_truth(truth_json)
        assert len(loaded["objects"]) >= 3
        assert len(loaded["full"]) == len(loaded["objects"])
        assert all(m.sum() > 0 for m in loaded["full"])
