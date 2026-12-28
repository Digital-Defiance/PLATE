import pytest

pytest.importorskip("fontTools")

from scripts.render_commons_wordmark_comparison import winner_difference


def test_winner_difference_handles_missing_candidates():
    case = {"methods": {"combined": [{"score": .7}], "glyph_equal_cost": [{"score": .5}]}}
    assert winner_difference(case) == pytest.approx(.2)
    case["methods"]["combined"] = []
    assert winner_difference(case) is None
