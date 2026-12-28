from scripts.bench_wordmark_run_boundaries import summarize


def test_boundary_summary_distinguishes_wrong_locations_and_false_splits():
    rows = [{"expected": 50, "detected": 52, "tolerance": 5},
            {"expected": 50, "detected": 20, "tolerance": 5},
            {"expected": 50, "detected": None, "tolerance": 5},
            {"expected": None, "detected": 20, "tolerance": 5}]
    result = summarize(rows)
    assert result["correct"] == result["wrong_location"] == result["missed"] == 1
    assert result["false_splits"] == 1
    assert result["false_split_rate"] == 1
