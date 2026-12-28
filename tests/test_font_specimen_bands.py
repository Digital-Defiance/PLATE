import cv2
import numpy as np
import pytest

from scripts.augment_fontid_atlases import band_token, token_boxes


def specimen(tokens):
    image = np.full((100, 600), 255, np.uint8)
    x = 15
    for token in tokens:
        width = cv2.getTextSize(token, cv2.FONT_HERSHEY_SIMPLEX, 1.5, 2)[0][0]
        cv2.putText(image, token, (x, 65), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 0, 2, cv2.LINE_AA)
        x += width + 25
    return image


def test_anchored_specimen_preserves_punctuation_baseline():
    image = specimen(["H", ".", "!", "H"])
    tokens, boxes, baseline, height = token_boxes(image, "H . ! H")
    assert tokens == ["H", ".", "!", "H"]
    assert len(boxes) == 4
    dot = band_token(image, boxes[1], baseline, height, 128, 84, 50)
    ys, _ = np.where(dot > 100)
    assert len(ys) and 75 <= ys.mean() <= 87


def test_rejects_unanchored_or_incomplete_specimen():
    with pytest.raises(ValueError, match="anchors"):
        token_boxes(specimen([".", "!"]), ". !")
    with pytest.raises(ValueError, match="gaps"):
        token_boxes(specimen(["H"]), "H . ! H")
