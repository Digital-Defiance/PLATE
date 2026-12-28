import numpy as np
from PIL import Image

from scripts.bench_crop_width_rhythm import (
    aligned_widths,
    component_widths,
    degrade_ink,
    glyph_transcription,
    merge_shortlists,
    read_stressed_crop,
    width_rhythm_scores,
)
from scripts.font_shape_finder import CHARS


def test_component_widths_normalize_by_median_letter_height():
    image = np.zeros((40, 60), np.uint8)
    image[10:30, 5:15] = 255
    image[10:30, 35:55] = 255
    observed, reason = component_widths(image, "AB")
    assert reason is None
    np.testing.assert_allclose(observed, [0.5, 1.0])


def test_component_widths_reports_touching_letters_and_punctuation():
    touching = np.zeros((30, 30), np.uint8)
    touching[5:25, 5:25] = 255
    widths, reason = component_widths(touching, "AB")
    assert widths is None
    assert "components" in reason
    widths, reason = component_widths(touching, "A.")
    assert widths is None
    assert "unsupported" in reason


def test_width_rhythm_scores_rank_matching_letter_width_pattern_first():
    candidate_widths = np.zeros((2, len(CHARS)), np.float32)
    a, b = CHARS.index("A"), CHARS.index("B")
    candidate_widths[0, [a, b]] = [0.5, 1.0]
    candidate_widths[1, [a, b]] = [1.0, 0.5]
    scores = width_rhythm_scores(candidate_widths, "AB", np.asarray([0.5, 1.0]))
    assert scores[0] == 0
    assert scores[0] < scores[1]


def test_merge_shortlists_is_stable_and_deduplicates_styles():
    assert merge_shortlists([4, 2, 4], [2, 1, 8], glyph_top=2, width_top=2) == [4, 2, 1]


def test_glyph_fallback_removes_punctuation_and_rejects_unsupported_letters():
    assert glyph_transcription("RECORD. ON THE RECORD.") == "RECORD ON THE RECORD"
    assert glyph_transcription("DON’T") == "DONT"
    assert glyph_transcription("東京") is None
    assert glyph_transcription("...") is None


def test_stress_preserves_canvas_and_rejects_unknown_condition():
    import pytest

    image = np.zeros((30, 60), np.uint8)
    image[5:25, 10:20] = 255
    for condition in ("clean", "jpeg35", "half", "quarter", "blur"):
        result = degrade_ink(image, condition)
        assert result.shape == image.shape
        assert result.dtype == image.dtype
    with pytest.raises(ValueError, match="Unknown condition"):
        degrade_ink(image, "unknown")


def test_stress_reads_raster_before_thresholding(tmp_path):
    image = np.full((40, 80), 255, np.uint8)
    image[10:30, 12:26] = 30
    path = tmp_path / "crop.png"
    Image.fromarray(image).save(path)
    for condition in ("clean", "jpeg35", "half", "quarter", "blur"):
        ink = read_stressed_crop(path, condition)
        assert ink is not None
        assert ink.max() == 255


def test_alignment_splits_touching_ink_and_ignores_punctuation_width():
    widths = np.full((2, len(CHARS)), 0.7, np.float32)
    widths[:, CHARS.index("A")] = 0.5
    widths[:, CHARS.index("B")] = 1.0
    touching = np.zeros((30, 45), np.uint8)
    touching[5:25, 2:12] = 255
    touching[5:25, 13:33] = 255
    touching[14:16, 12:14] = 255
    result, reason = aligned_widths(touching, "AB", widths)
    assert reason is None
    assert len(result) == 2
    assert result[0] < result[1]

    punctuated = np.zeros((30, 60), np.uint8)
    punctuated[5:25, 2:12] = 255
    punctuated[21:25, 15:19] = 255
    punctuated[5:25, 23:43] = 255
    result, reason = aligned_widths(punctuated, "A.B", widths)
    assert reason is None
    np.testing.assert_allclose(result, [10, 20])


def test_alignment_rejects_unsupported_or_implausible_text():
    widths = np.full((1, len(CHARS)), 0.7, np.float32)
    image = np.zeros((20, 20), np.uint8)
    image[3:17, 3:17] = 255
    result, reason = aligned_widths(image, "東京", widths)
    assert result is None and reason == "unsupported transcription"
    result, reason = aligned_widths(image, "ABCDEFGHIJKL", widths)
    assert result is None
    assert reason in ("no feasible alignment", "alignment cost too high")
