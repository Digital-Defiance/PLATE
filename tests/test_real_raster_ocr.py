import pytest

from scripts.bench_real_raster_ocr import score, score_selection


def test_ocr_score_groups_conditions_and_counts_errors():
    rows = [
        {"condition": "quarter", "method": "binary3", "word": "Hello", "reading": "Helo"},
        {"condition": "quarter", "method": "gray1", "word": "Hello", "reading": " HELLO "},
    ]
    result = score(rows)
    assert result["quarter/binary3"] == {"queries": 1, "exact": 0, "errors": 1, "characters": 5}
    assert result["quarter/gray1"] == {"queries": 1, "exact": 1, "errors": 0, "characters": 5}


def test_selection_only_uses_confident_alternative_for_uncertain_reading():
    rows = []
    for case, confidence in [("weak", 73), ("strong", 90)]:
        base = {"case": case, "word": "Hello", "condition": "quarter"}
        rows.extend([{**base, "method": "binary3", "reading": "Helo", "confidence": confidence},
                     {**base, "method": "gray1", "reading": "Hello", "confidence": 95}])
    result = score_selection(rows)["quarter"]
    assert result["selected_gray"] == 1
    assert result["binary_errors"] == 2
    assert result["selected_errors"] == 1
    with pytest.raises(ValueError, match="paired"):
        score_selection(rows[:-1])
