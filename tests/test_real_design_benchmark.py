from PIL import Image
import pytest

from scripts.bench_real_design import Region, character_error, crop_region, text_alignment, white_composite


def test_character_error_preserves_punctuation_and_ignores_case():
    assert character_error("ON THE RECORD.", "on the record.") == 0
    assert character_error("ON THE RECORD.", "ON THE RECORD") == pytest.approx(1 / 14)
    with pytest.raises(ValueError):
        character_error("", "text")


def test_crop_rejects_out_of_bounds_annotations():
    image = Image.new("RGBA", (20, 10), (0, 0, 0, 0))
    assert white_composite(image).getpixel((0, 0)) == (255, 255, 255)
    assert crop_region(image, Region("A", (1, 2, 5, 6))).size == (4, 4)
    with pytest.raises(ValueError):
        crop_region(image, Region("A", (1, 2, 21, 6)))


def test_alignment_penalizes_missing_and_shifted_ink():
    source = Image.new("RGB", (30, 20), "white")
    source.paste("black", (5, 5, 10, 15))
    shifted = Image.new("RGB", source.size, "white")
    shifted.paste("black", (8, 5, 13, 15))
    assert text_alignment(source, source)["ink_iou"] == 1
    assert 0 < text_alignment(source, shifted)["ink_iou"] < 1
    assert text_alignment(source, Image.new("RGB", source.size, "white"))["ink_iou"] == 0
