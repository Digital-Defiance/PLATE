import numpy as np
import pytest

from scripts.bench_fontid_ocr_preprocessing import METHODS, prepare_image


def test_preprocessing_preserves_ink_and_border():
    gray = np.full((18, 40), 255, np.uint8)
    gray[5:13, 9:14] = 0
    gray[5:13, 22:27] = 0
    for method in METHODS:
        result = prepare_image(gray, method)
        assert result.dtype == np.uint8
        assert np.all(result[:16] == 255)
        assert result.min() == 0
        assert result.shape[0] > 32
    with pytest.raises(ValueError):
        prepare_image(gray, "unknown")


def test_low_contrast_empty_and_inverted():
    blank = np.full((10, 10), 240, np.uint8)
    assert np.all(prepare_image(blank, "binary3") == 255)
    dark = np.full((15, 30), 15, np.uint8)
    dark[4:11, 8:13] = 235
    assert prepare_image(dark, "binary3").min() == 0


def test_paired_family_bootstrap():
    from scripts.bench_fontid_ocr_preprocessing import paired_change
    rows = [{"family": f, "word": "Harbor", "height": 8, "encoding": "png",
             "method": m, "reading": "Harbr" if m == "binary3" else "Harbor"}
            for f in ("a", "b") for m in ("binary3", "gray3")]
    result = paired_change(rows, "gray3", draws=20)
    assert result["cer_delta"] == pytest.approx(-1 / 6)
    assert result["exact_delta_95"] == [1, 1]
    with pytest.raises(ValueError):
        paired_change(rows[:-1], "gray3", draws=20)
