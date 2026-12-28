from scripts.bench_fontid_unicode_ocr import distance, normalize, summarize
import json


def test_unicode_distance_and_normalization():
    assert normalize("  Cafe\u0301\n") == "Café"
    assert distance("Café", "Café") == 0
    assert distance("Café", "Cafe") == 1
    assert distance("", "é") == 1


def test_summary_keeps_punctuation_errors(tmp_path):
    path = tmp_path / "readings.jsonl"
    path.write_text(json.dumps({"language": "fr", "size": 24, "word": "Café!", "reading": "Cafe"}) + "\n")
    result = summarize(path)["fr/24px"]
    assert result == {"queries": 1, "cer": 0.4, "exact": 0}


def test_summary_separates_ocr_models(tmp_path):
    path = tmp_path / "readings.jsonl"
    rows = [{"language": "french", "size": 24, "word": "Café", "reading": reading,
             "ocr_language": language} for language, reading in (("eng", "Cafe"), ("fra", "Café"))]
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    result = summarize(path)
    assert result["french/24px/eng"]["cer"] == .25
    assert result["french/24px/fra"]["cer"] == 0
