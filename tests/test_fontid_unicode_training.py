import json

import numpy as np
import pytest

from scripts.train_fontid_unicode_pilot import load_records, rank_family, summarize


def test_rank_uses_best_style_per_family():
    index = np.array([[0., 1.], [1., 0.], [.8, .6]], dtype=np.float32)
    ids = np.array([0, 0, 1])
    assert rank_family(np.array([1., 0.]), index, ids, 2, 0) == 1
    assert rank_family(np.array([1., 0.]), index, ids, 2, 1) == 2


def test_manifest_rejects_original_holdout_leakage(tmp_path):
    (tmp_path / "image.png").touch()
    manifest = tmp_path / "manifest.jsonl"
    row = {"family": "Test Font", "split": "train", "original_holdout": True, "image": "image.png"}
    manifest.write_text(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="holdout leakage"):
        load_records(manifest, {"testfont"}, {"testfont"})
    row.update(split="test")
    manifest.write_text(json.dumps(row) + "\n")
    assert load_records(manifest, {"testfont"}, {"testfont"}) == [row]


def test_summary_separates_splits_and_groups():
    rows = [
        {"split": "test", "group": "greek", "family": "A", "baseline_rank": 6, "pilot_rank": 2},
        {"split": "test", "group": "greek", "family": "B", "baseline_rank": 1, "pilot_rank": 1},
        {"split": "validation", "group": "arabic", "family": "C", "baseline_rank": 1, "pilot_rank": 7},
    ]
    result = summarize(rows)
    assert result["test"]["overall"]["baseline_top5"] == .5
    assert result["test"]["groups"]["greek"]["pilot_top5"] == 1.
    assert result["validation"]["overall"]["pilot_top1"] == 0.


def test_supplemental_evaluation_rejects_training_overlap():
    from scripts.evaluate_fontid_unicode_extra import check_extra

    row = {"family": "Test Font", "split": "test", "original_holdout": False}
    with pytest.raises(ValueError, match="overlaps"):
        check_extra([row], [{"family": "Test Font"}], {"testfont"}, set())
    check_extra([row], [], {"testfont"}, set())


def test_reserved_families_are_stable_and_family_wide():
    from scripts.build_unicode_reserved_eval import reserved_family

    assert reserved_family("Test Font", 714) == reserved_family("test-font", 714)
    selected = [reserved_family(f"Font {i}", 714) for i in range(100)]
    assert 0 < sum(selected) < len(selected)


def test_paired_bootstrap_uses_families_as_clusters():
    from scripts.summarize_fontid_unicode import paired_metrics

    rows = [{"family": "A", "baseline_rank": 6, "pilot_rank": 1},
            {"family": "A", "baseline_rank": 6, "pilot_rank": 1}]
    result = paired_metrics(rows, resamples=20)
    assert result["families"] == 1
    assert result["top5"]["delta_ci95"] == [1., 1.]


def test_reference_rank_uses_best_matching_word():
    from scripts.evaluate_fontid_script_references import ranks

    assert ranks(np.array([.1, .9, .8]), np.array([0, 0, 1]), 2, 0) == 1
