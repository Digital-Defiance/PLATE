from scripts.bench_fontid_ocr_crosscheck import choose, edit_counts, measure


def test_edit_counts_and_rules():
    assert edit_counts("Harbor", "Harbr") == (1, 0, 1, 0)
    row = {"word": "Harbor", "single": {"words": "Harbr", "confidence": 80},
           "raw": {"words": "Harbor", "confidence": 65}}
    assert choose(row, "single") == "Harbr"
    assert choose(row, "longer") == "Harbor"
    assert measure([row], "longer")["exact"] == 1
