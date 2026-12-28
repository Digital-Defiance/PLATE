import pytest

from scripts.bench_width_holdout import paired_summary


def test_paired_summary_uses_family_differences():
    rows = [
        {"methods": {"combined": {"hit": True, "regret": 0.0, "clean_fit": 0.8},
                     "glyph_equal_cost": {"hit": False, "regret": 0.1, "clean_fit": 0.7}}},
        {"methods": {"combined": {"hit": True, "regret": 0.0, "clean_fit": 0.8},
                     "glyph_equal_cost": {"hit": True, "regret": 0.0, "clean_fit": 0.8}}},
    ]
    result = paired_summary(rows, 42)
    assert result["hit"]["delta"] == pytest.approx(0.5)
    assert result["regret"]["delta"] == pytest.approx(-0.05)
    assert result["clean_fit"]["delta"] == pytest.approx(0.05)
