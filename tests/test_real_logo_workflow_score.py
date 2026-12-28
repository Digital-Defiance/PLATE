import numpy as np
import pytest

from scripts.score_real_logo_workflow import compare, edit_distance, inspect_svg, overlay, reference_ink


def test_commons_wordmark_reference_uses_dark_ink():
    rgb = np.array([[[0, 0, 0], [255, 255, 255], [127, 127, 127]]], dtype=np.uint8)
    assert reference_ink(rgb, "commons-027", [0, 0, 3, 1]).tolist() == [[True, False, True]]


def test_compare_identical_and_shifted_masks():
    a = np.zeros((12, 12), dtype=bool)
    a[3:7, 3:7] = True
    same = compare(a, a)
    assert same["iou"] == 1
    assert same["mean_edge_distance_px"] == 0
    b = np.roll(a, 1, axis=1)
    assert compare(a, b)["iou"] == pytest.approx(0.6)
    assert compare(a, b)["mean_edge_distance_px"] > 0
    assert compare(a, np.zeros_like(a))["precision"] is None
    with pytest.raises(ValueError):
        compare(a, a[:2])


def test_reference_geometry_excludes_artwork_and_overlay_marks_overlap():
    rgb = np.full((20, 20, 3), 255, dtype=np.uint8)
    rgb[5:8, 5:8] = 0
    rgb[15:17, 15:17] = 0
    ink = reference_ink(rgb, "lantern-line", [0, 0, 20, 20])
    assert ink.sum() == 13
    # The ring near the heading's centre is outside its annotated radial band.
    ink = reference_ink(rgb, "lantern-heading", [500, 240, 520, 260])
    assert ink.sum() == 9
    assert tuple(overlay(ink, ink)[5, 5]) == (75, 40, 115)


def test_ocr_edit_distance():
    assert edit_distance("voting library", "voting librar") == 1
    assert edit_distance("", "abc") == 3


def test_svg_check_recognizes_live_curved_text(tmp_path):
    svg = tmp_path / "sample.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><text font-family="Example"><textPath>LANTERN</textPath></text></svg>')
    assert inspect_svg(svg, "LANTERN") == {"live_text": True, "font": "Example", "on_path": True}
    assert inspect_svg(svg, "OTHER") == {"live_text": False}
