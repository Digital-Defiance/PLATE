import pytest

from scripts.run_wordmark_browser_batches import batches, merge


def test_batches_preserve_methods_and_merge_rankings():
    entry = {"text": "A", "faces": [{"key": "x"}, {"key": "y"}],
             "methods": {"first": ["x", "y"], "second": ["y"]}}
    parts = list(batches(entry, 1))
    assert [p["methods"] for p in parts] == [
        {"first": ["x"], "second": []}, {"first": ["y"], "second": ["y"]}]
    results = [
        {"text": "A", "lineDetected": True, "missing": [],
         "methods": {"first": [{"key": "x", "score": .2}], "second": []}},
        {"text": "A", "lineDetected": True, "missing": [],
         "methods": {"first": [{"key": "y", "score": .8}], "second": [{"key": "y", "score": .8}]}},
    ]
    result = merge(results, "A", entry["methods"])
    assert result["methods"]["first"][0]["key"] == "y"
    with pytest.raises(ValueError):
        list(batches(entry, 0))
