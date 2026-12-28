import os
from pathlib import Path

import numpy as np
import pytest
from PIL import ImageFont

from scripts.bench_shaped_rewrites import (
    bounded_scale,
    choose,
    iou_scaled,
    relative_error,
    summarize,
    tracking_for_advance,
)
from scripts.shaped_layout import Shaper, harfbuzz
from scripts.shaped_raster import Rasterizer, freetype


@pytest.fixture
def dejavu():
    try:
        harfbuzz()
        path = Path(ImageFont.truetype("DejaVuSans.ttf", 12).path)
    except (RuntimeError, OSError):
        pytest.skip("HarfBuzz or DejaVu Sans is unavailable")
    return path


def test_shaping_uses_kerning_and_ligatures(dejavu):
    with Shaper(dejavu) as font:
        assert 0 < font.cap_height() < 1
        assert font.width("AV") < font.width("A") + font.width("V")
        assert len(font.shape("ffi")) < 3
        assert all(g.glyph_id for g in font.shape("café"))
        assert font.width("") == 0
        with pytest.raises(ValueError, match="missing glyph"):
            font.width("\U0010ffff")
    with pytest.raises(ValueError, match="closed"):
        font.width("A")


def test_invalid_variations(dejavu):
    with Shaper(dejavu) as font:
        with pytest.raises(ValueError, match="variation"):
            font.shape("A", {"weight": 400})
        with pytest.raises(ValueError, match="variation"):
            font.shape("A", {"wght": float("nan")})


def test_raster_uses_shaped_positions(dejavu):
    try:
        freetype()
    except RuntimeError:
        pytest.skip("FreeType is unavailable")
    with Shaper(dejavu) as font, Rasterizer(dejavu) as raster:
        image = raster.render(font, "AV office", {})
        assert image.shape[0] == 128
        assert image.max() == 255
        assert np.array_equal(image, raster.render(font, "AV office", {}))
        assert not np.array_equal(image, raster.render(font, "VA office", {}))
    with pytest.raises(ValueError, match="closed"):
        raster.render(font, "A", {})


def test_variable_axes_affect_shaping_and_raster():
    path = os.environ.get("PLATE_TEST_VARIABLE_FONT")
    if not path:
        pytest.skip("Set PLATE_TEST_VARIABLE_FONT to test a local variable font")
    from scripts.fit_variable_space import axes

    axis = next(a for a in axes(Path(path)) if a[0] == "wght")
    with Shaper(Path(path)) as font, Rasterizer(Path(path)) as raster:
        light, heavy = {axis[0]: axis[1]}, {axis[0]: axis[3]}
        a = raster.render(font, "Weight AV", light)
        b = raster.render(font, "Weight AV", heavy)
        assert not np.array_equal(a, b)
        assert np.array_equal(a, raster.render(font, "Weight AV", light))


def test_scale_and_layout_controls():
    assert bounded_scale(2, 1) == 1.25
    assert bounded_scale(1, 2) == .8
    assert bounded_scale(1.1, 1) == 1.1
    assert relative_error(2, 1.8) == pytest.approx(.1)
    assert choose(.8, 1) > choose(.8, 1.2)
    with pytest.raises(ValueError):
        bounded_scale(0, 1)
    with pytest.raises(ValueError):
        relative_error(1, 0)
    with pytest.raises(ValueError):
        summarize([])
    assert tracking_for_advance(5., 4., .7, 11) == pytest.approx(.07)
    assert tracking_for_advance(10., 4., .7, 11) == pytest.approx(.08)
    assert tracking_for_advance(5., 4., .7, 1) == 0
    with pytest.raises(ValueError):
        tracking_for_advance(0, 4, .7, 11)


def test_scaled_iou_accepts_normalized_band_heights():
    image = np.zeros((64, 80), np.uint8)
    image[8:56, 10:70] = 255
    assert iou_scaled(image, image, 1.) == 1.
    assert iou_scaled(image, image, .8) < 1.


def test_paired_summary():
    def metrics(error):
        return {"original_relative_error": 0., "rewrite_relative_error": error,
                "original_iou": .7, "rewrite_iou": .6}

    rows = [{"pixel_fitted_scale": metrics(.2), "pixel_shaped_scale": metrics(.1),
             "layout_shaped_scale": metrics(.1), "shaped_tracking": metrics(.1)}]
    result = summarize(rows)
    assert result["tracking_minus_pixel_rewrite_error"] == pytest.approx(-.1)
    assert result["tracking_wins"] == 1
