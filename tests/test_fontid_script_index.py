import json

import numpy as np
import pytest

from scripts.evaluate_fontid_script_index import load_shards, summarize


def test_load_shards_checks_dimensions_and_style_indices(tmp_path):
    manifest = {"version": 1, "words_per_style": 2, "dim": 2,
                "groups": {"greek": {"file": "greek.f16.bin", "style_indices": [0]}}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    np.array([[1, 0], [0, 1]], dtype="<f2").tofile(tmp_path / "greek.f16.bin")
    _, shards = load_shards(tmp_path, {"dim": 2, "styles": [{}]})
    assert shards["greek"][1].shape == (1, 2, 2)
    manifest["groups"]["greek"]["style_indices"] = [1]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="indices"):
        load_shards(tmp_path, {"dim": 2, "styles": [{}]})


def test_summary_reports_missing_reference_coverage():
    rows = [{"split": "test", "group": "greek", "condition": "clean", "family": "A",
             "fixed_full_rank": 1, "fixed_covered_rank": 1, "reference_rank": 2},
            {"split": "test", "group": "greek", "condition": "clean", "family": "B",
             "fixed_full_rank": 8, "fixed_covered_rank": None, "reference_rank": None}]
    result = summarize(rows)["test/all/clean"]
    assert result["queries"] == 2 and result["covered"] == 1
    assert result["fixed_full_top5"] == .5
    assert result["paired"]["top5"]["pilot"] == 1.
