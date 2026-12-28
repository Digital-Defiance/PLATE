import numpy as np
import pytest

from scripts.fit_real_variable import TextRenderer, fit_instance


def test_axis_fit_keeps_control_and_bounds():
    seen = []

    def score(values):
        seen.append(values)
        return {"fit": 1 - (values[0] - 623) ** 2 / 1_000_000}

    result = fit_instance([("wght", 100, 400, 900)], [400], score)
    assert result["baseline"]["axes"] == {"wght": 400}
    assert result["optimized"]["fit"] > result["baseline"]["fit"]
    assert abs(result["optimized"]["axes"]["wght"] - 623) < 25
    assert all(100 <= v[0] <= 900 for v in seen)
    assert result["axis_evaluations"] == len(set(seen)) == len(seen)


def test_static_instance_and_ties_preserve_control():
    static = fit_instance([], [], lambda _: {"fit": .5})
    assert static["baseline"] == static["optimized"]
    assert static["axis_evaluations"] == 1
    tied = fit_instance([("wght", 100, 400, 900)], [400], lambda _: {"fit": .5})
    assert tied["optimized"]["axes"] == {"wght": 400}


def test_invalid_axis_coordinates():
    axis = [("wght", 100, 400, 900)]
    with pytest.raises(ValueError, match="count"):
        fit_instance(axis, [], lambda _: {})
    with pytest.raises(ValueError, match="bounds"):
        fit_instance(axis, [1000], lambda _: {})


def test_tracking_respects_spaces_in_text():
    renderer = TextRenderer.__new__(TextRenderer)
    renderer.size = 100
    ink = np.full((2, 2), 255, np.uint8)
    glyphs = [(0, 0, 0, ink), (2, 10, 0, ink)]
    image = renderer.compose(glyphs, .05)
    assert image.shape == (2, 22)
    assert image[:, 20:].sum() == 4*255
