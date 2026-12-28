import numpy as np
import pytest

from scripts.evaluate_fontid_real_script_wordmarks import order_candidates
from scripts.prepare_fontid_real_script_wordmarks import rasterize


def test_rankings_share_families_and_fixed_uses_best_style():
    styles = [{"family_name": "A"}, {"family_name": "A"}, {"family_name": "B"}]
    fixed = np.array([[0., 1.], [1., 0.], [.8, .6]], dtype=np.float32)
    refs = np.array([[[.1, .9], [.2, .8]], [[.9, .1], [.8, .2]]], dtype=np.float32)
    fixed_order, reference_order = order_candidates(np.array([1., 0.]), fixed, [0, 2], styles, refs)
    assert fixed_order == [0, 2]
    assert reference_order == [2, 0]


def test_svg_external_resources_are_rejected():
    with pytest.raises(ValueError, match="External"):
        rasterize(b'<svg xmlns="http://www.w3.org/2000/svg"><use href="https://example.org/a.svg"/></svg>')
    with pytest.raises(ValueError, match="outlined"):
        rasterize(b'<svg xmlns="http://www.w3.org/2000/svg"><text>hello</text></svg>')
