import numpy as np

from scripts.detect_wordmark_runs import detect


def bars(tones):
    image = np.full((60, 150), 255, np.uint8)
    for i, tone in enumerate(tones):
        image[5:55, 5+i*23:15+i*23] = tone
    return image


def test_detects_tone_change_and_rejects_uniform():
    result = detect(bars([80, 80, 80, 10, 10, 10]))
    assert result["boundary"] is not None
    assert 60 < result["boundary"] < 80
    assert detect(bars([30] * 6))["boundary"] is None


def test_short_or_empty_ink_abstains():
    assert detect(np.full((20, 30), 255, np.uint8))["boundary"] is None
    assert detect(bars([20, 20, 20]))["boundary"] is None


def test_detects_equal_luminance_different_colors():
    image = np.repeat(bars([255] * 6)[..., None], 3, axis=2)
    for i in range(6):
        image[5:55, 5+i*23:15+i*23] = (220, 0, 0) if i < 3 else (0, 112, 0)
    assert 60 < detect(image)["boundary"] < 80
