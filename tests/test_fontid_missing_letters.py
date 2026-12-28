import numpy as np

from scripts.bench_fontid_missing_letters import character_count, estimate_glyphs, warns


def test_glyph_count_and_warning():
    gray = np.full((30, 60), 255, np.uint8)
    for x in (5, 20, 35):
        gray[6:24, x:x+7] = 0
    assert estimate_glyphs(gray) == 3
    assert character_count("A B!") == 2
    assert warns(3, "AB", 1)
    assert not warns(3, "ABC", 1)
    assert not warns(None, "AB", 1)
    assert estimate_glyphs(np.full((10, 10), 255, np.uint8)) is None


def test_dark_background():
    gray = np.zeros((30, 60), np.uint8)
    gray[5:25, 5:12] = 255
    gray[5:25, 25:32] = 255
    assert estimate_glyphs(gray) == 2
