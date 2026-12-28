import pytest

from scripts.search_native_wordmark_catalog import (
    coordinates,
    diverse_top,
    resolve_font,
)


def test_coordinates_and_diversity():
    axis = [("wght", 100, 400, 900)]
    assert coordinates(axis, None) == {"wght": 400}
    assert coordinates(axis, [700]) == {"wght": 700}
    with pytest.raises(ValueError):
        coordinates(axis, [400, 700])
    rows = [{"key": "a", "family": "A", "score": .9},
            {"key": "b", "family": "a", "score": .8},
            {"key": "c", "family": "B", "score": .7}]
    assert [r["key"] for r in diverse_top(rows, 3, per_family=1)] == ["a", "c"]


def test_resolve_font_uses_local_checkout(tmp_path):
    font = tmp_path / "ofl/demo/font.ttf"
    font.parent.mkdir(parents=True)
    font.write_bytes(b"font")
    assert resolve_font("/old/ofl/demo/font.ttf", tmp_path) == font
    assert resolve_font("/old/ofl/demo/missing.ttf", tmp_path) is None
