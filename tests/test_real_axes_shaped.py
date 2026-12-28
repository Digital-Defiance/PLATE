import pytest

from scripts.fit_real_axes_shaped import optimize_axes


def test_axis_search_improves_and_stays_in_range():
    seen = []

    def score(values):
        seen.append(values)
        return {"fit": 1-(values[0]-623)**2/1_000_000,
                "scale": 1., "tracking_em": 0.}

    result = optimize_axes([("wght", 100, 400, 900)], [400], score)
    assert result["fit"] > .99
    assert abs(result["axes"]["wght"]-623) < 25
    assert all(100 <= value[0] <= 900 for value in seen)
    assert result["axis_evaluations"] == len(set(seen))


def test_static_axes_and_ties_keep_initial_state():
    score = lambda values: {"fit": .5, "scale": 1., "tracking_em": 0.}
    result = optimize_axes([], [], score)
    assert result["axes"] == {}
    assert result["axis_evaluations"] == 1
    tie = optimize_axes([("wght", 100, 400, 900)], [400], score)
    assert tie["axes"] == {"wght": 400}


def test_axis_validation():
    score = lambda values: {"fit": .5, "scale": 1., "tracking_em": 0.}
    with pytest.raises(ValueError, match="count"):
        optimize_axes([("wght", 100, 400, 900)], [], score)
    with pytest.raises(ValueError, match="outside"):
        optimize_axes([("wght", 100, 400, 900)], [1000], score)
