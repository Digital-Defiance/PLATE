import numpy as np
import pytest
from scipy import ndimage as ndi

from plate.masks import Mask, bbox_neighbours, touches
from plate.bezier import resample_closed
from plate.geometry import contours_xy, poly_area
from plate.stages.complete import _dilate_square, _outlines


@pytest.mark.parametrize("gap", [0, 1, 2, 5])
def test_bbox_candidates_preserve_all_touching_pairs_and_input_order(gap):
    rng = np.random.default_rng(24)
    masks = []
    for _ in range(65):
        height, width = rng.integers(1, 12, size=2)
        y = int(rng.integers(0, 60 - height))
        x = int(rng.integers(0, 80 - width))
        masks.append(Mask(rng.random((height, width)) > .4, y, x))
    candidates = bbox_neighbours(masks, gap)
    for i, a in enumerate(masks):
        assert candidates[i] == sorted(set(candidates[i]))
        assert i not in candidates[i]
        expected = [j for j, b in enumerate(masks) if i != j and touches(a, b, (60, 80), gap)]
        actual = [j for j in candidates[i] if touches(a, masks[j], (60, 80), gap)]
        assert actual == expected


@pytest.mark.parametrize("radius", [1, 2, 3, 5])
def test_disk_dilation_matches_scipy_at_image_edges(radius):
    rng = np.random.default_rng(15)
    mask = Mask(rng.random((7, 9)) > .55, 0, 3)
    grown = mask.dilated(radius, (12, 15))
    yy, xx = np.ogrid[-radius:radius + 1, -radius:radius + 1]
    disk = yy * yy + xx * xx <= radius * radius + 1e-9
    canvas = np.zeros(grown.a.shape, bool)
    canvas[mask.y0-grown.y0:mask.y0-grown.y0+7, mask.x0-grown.x0:mask.x0-grown.x0+9] = mask.a
    np.testing.assert_array_equal(grown.a, ndi.binary_dilation(canvas, structure=disk))


@pytest.mark.parametrize("iterations", [1, 2, 3])
def test_square_dilation_matches_scipy_with_zero_border(iterations):
    rng = np.random.default_rng(18)
    mask = rng.random((31, 47)) > .93
    expected = ndi.binary_dilation(mask, structure=np.ones((3, 3), bool), iterations=iterations)
    np.testing.assert_array_equal(_dilate_square(mask, iterations), expected)


@pytest.mark.parametrize("offset", [(0, 0), (13, 21), (28, 40)])
def test_cropped_outlines_match_full_canvas(offset):
    mask = np.zeros((48, 65), bool)
    y, x = offset
    mask[y:y+12, x:x+15] = True
    mask[y+3:y+7, x+3:x+8] = False
    expected = [resample_closed(c, 1.0) for c in contours_xy(mask)
                if len(c) >= 12 and poly_area(c) > 0]
    actual = _outlines(mask)
    assert len(actual) == len(expected)
    for a, b in zip(actual, expected):
        np.testing.assert_allclose(a, b, atol=1e-10, rtol=0)
    assert _outlines(np.zeros_like(mask)) == []
