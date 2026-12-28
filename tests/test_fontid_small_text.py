import numpy as np
import pytest
from PIL import Image, ImageDraw

from scripts.bench_fontid_small_text import METHODS, low_resolution, prepare, summarize


def test_small_inputs_and_preprocessing():
    image = Image.new("L", (120, 48), 255)
    ImageDraw.Draw(image).rectangle((20, 10, 80, 35), fill=0)
    for encoding in ("png", "jpeg"):
        small = low_resolution(image, .25, encoding)
        assert small.shape == (12, 30)
        for method in METHODS:
            result = prepare(small, method)
            assert result.dtype == np.uint8
            assert result.shape == (small.shape if method == "baseline" else (36, 90))
    with pytest.raises(ValueError):
        prepare(np.zeros((2, 2)), "missing")


def test_paired_summary_and_missing_queries():
    rows = [{"family": family, "method": method, "correct": method != "baseline", "top5": method != "baseline"}
            for family in ("a", "b") for method in METHODS]
    result = summarize(rows, draws=20)
    assert result["sharpen"]["delta_vs_baseline"] == 1
    assert result["sharpen"]["delta_95"] == [1, 1]
    with pytest.raises(ValueError):
        summarize(rows[:-1], draws=20)
