import numpy as np
import pytest
from PIL import Image

from scripts.bench_fontid_robustness import (
    bootstrap_metrics, calibrate, confidence, degrade, family_hits, family_split, metrics, query_windows,
)


def test_family_ranking_excludes_all_styles_and_margin_is_distinct():
    hits = family_hits([.9, .8, .7, .6], ["a", "a", "b", "c"])
    assert hits == [("a", .9), ("b", .7), ("c", .6)]
    assert confidence(hits)["margin"] == pytest.approx(.2)
    assert family_hits([.9, .8, .7], ["a", "a", "b"], "a") == [("b", .7)]
    with pytest.raises(ValueError):
        confidence([("a", .9)])


def test_calibration_uses_only_supplied_rows_and_can_abstain():
    rows = [
        {"catalog_present": True, "correct": True, "margin": .2, "score": .9},
        {"catalog_present": True, "correct": False, "margin": .01, "score": .7},
        {"catalog_present": False, "correct": False, "margin": .05, "score": .8},
    ]
    threshold = calibrate(rows, 0, "margin")
    result = metrics(rows, threshold)
    assert result["unknown_false_accept"] == 0
    assert result["accepted_known_accuracy"] == 1
    assert result["known_coverage"] == .5
    with pytest.raises(ValueError):
        calibrate(rows[:2], 0)


def test_degradations_and_windows_are_valid_and_repeatable():
    image = Image.new("L", (90, 30), 255)
    for condition in ("clean", "jpeg", "small", "blur", "rotate"):
        gray = np.asarray(degrade(image, condition))
        windows = query_windows(gray, 96, 384)
        assert all(w.shape == (96, 384) for w in windows)
    assert family_split("example", 42) == family_split("example", 42)

def test_bootstrap_keeps_family_variants_together():
    rows = [{"family": "a", "catalog_present": True, "correct": True, "margin": .8},
            {"family": "a", "catalog_present": False, "correct": False, "margin": .1}]
    intervals = bootstrap_metrics(rows, .5, "margin", draws=20)
    assert intervals["accepted_known_accuracy"] == [1., 1.]
    assert intervals["unknown_false_accept"] == [0., 0.]
