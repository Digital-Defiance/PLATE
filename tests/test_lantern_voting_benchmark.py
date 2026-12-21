"""Source integrity and non-vacuous coverage/colour diagnostics for the real logo."""
import hashlib
import importlib.util
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from PIL import Image

from plate.raster import have_renderer

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "samples/fixtures/lantern_voting"
spec = importlib.util.spec_from_file_location("bench_lantern", ROOT / "scripts/bench_lantern_voting.py")
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_original_source_is_preserved():
    assert hashlib.sha256((FIXTURE / "source.jpeg").read_bytes()).hexdigest() == (
        "a09dc87abf31cfeac6fa5049ac95c21308824115509f6bf749802a72c55db890")
    with Image.open(FIXTURE / "source.jpeg") as image:
        assert image.size == (1024, 1024) and image.format == "JPEG"


def test_white_matte_preparation_preserves_paper_and_opens_counters():
    rgb = np.asarray(Image.open(FIXTURE / "source.jpeg").convert("RGB"))
    rgba = bench.prepare_source(rgb)
    for x, y in bench.TRANSPARENT_PROBES:
        assert rgba[y, x, 3] == 0
    assert rgba[688, 524, 3] == 255
    assert rgba[688, 524, :3].min() >= 250  # retain the JPEG's nearly-white paper
    # The red flame must survive; automatic palettes currently lose it.
    assert np.count_nonzero((rgba[:, :, 0] > 150) & (rgba[:, :, 1] < 100) &
                            (rgba[:, :, 2] < 100) & (rgba[:, :, 3] == 255)) > 1500


def test_colour_support_penalizes_inclusions_and_missing_ink():
    samples = np.tile([232, 191, 106, 255], (20, 1))
    assert bench.colour_support(samples, bench.GOLD)["correct_colour_support"] == 1
    samples[:5, :3] = 255  # white inclusion in a ray
    result = bench.colour_support(samples, bench.GOLD)
    assert result["coverage"] == 1 and result["correct_colour_support"] == .75
    samples[:, 3] = 0  # deletion is not a successful fix
    assert bench.colour_support(samples, bench.GOLD)["correct_colour_support"] == 0
    assert bench.colour_support(samples, bench.GOLD)["coverage"] == 0


def test_clean_reference_has_editable_rays_stars_and_no_raster_payload():
    root = ET.fromstring((FIXTURE / "clean.reference.svg").read_text())
    rays = [e for e in root.iter() if e.get("id", "").startswith("Sun_ray_")]
    stars = [e for e in root.iter() if e.get("id", "").startswith("Star_")]
    assert len(rays) == 16 and len(stars) == 6
    assert all(e.get("stroke") == "#e8bf6a" and e.get("stroke-width") == "6.65" for e in rays)
    assert all(e.tag.endswith("}polygon") and len(e.get("points").split()) == 10 for e in stars)
    assert not any(e.tag.rsplit("}", 1)[-1] in {"image", "script", "filter"} for e in root.iter())
    # Outlined lettering is still a recorded gap; do not claim live text was recovered.
    assert not any(e.tag.endswith("}text") for e in root.iter())


def test_annotated_heading_crop_retains_both_end_letters():
    rgb = np.asarray(Image.open(FIXTURE / "source.jpeg").convert("RGB"))
    crop = bench.unroll_heading(rgb)
    assert crop.shape == (200, 800, 3)
    # Both the previously missed L and the final N contain substantial dark ink.
    assert np.count_nonzero(crop[30:175, :95].max(axis=2) < 110) > 2500
    assert np.count_nonzero(crop[30:175, -100:].max(axis=2) < 110) > 4000


@pytest.mark.skipif(not have_renderer(), reason="render extra required")
def test_manual_reference_retains_source_supported_ink_and_transparency():
    source = np.asarray(Image.open(FIXTURE / "source.jpeg").convert("RGB"))
    rays = json.loads((FIXTURE / "source-rays.json").read_text())
    rgba = bench.render_rgba((FIXTURE / "clean.reference.svg").read_text())
    result = bench.measure(rgba, source, rays)
    assert result["minimum_ray_colour_support"] == 1
    assert result["minimum_star_colour_support"] > .98
    assert result["lower_wordmark"]["correct_colour_support"] > .99
    assert result["transparent_probes_pass"] == 7
    assert result["ballot_paper_rgba"] == [255, 255, 255, 255]
    # Source-supported flat R foot: the earlier cleanup cut away these pixels.
    assert np.all(rgba[886:888, 643:651, 3] == 255)
    assert np.max(np.abs(rgba[886:888, 643:651, :3].astype(int)-bench.NAVY)) <= 1


@pytest.mark.skipif(not have_renderer(), reason="render extra required")
def test_native_jpeg_with_remove_background_keeps_red_and_knocks_out_white():
    """The original JPEG, converted natively with remove_background: the red flame and
    trim survive (JPEG noise used to drop them from the palette), the background is
    transparent outside, in the counters and between the rings, and the white ballot
    card stays opaque."""
    from dataclasses import replace

    from plate import pipeline
    from plate.config import load

    source = np.asarray(Image.open(FIXTURE / "source.jpeg").convert("RGB"))
    rays = json.loads((FIXTURE / "source-rays.json").read_text())
    svg = pipeline.run(FIXTURE / "source.jpeg", replace(load("smooth"), remove_background=True)).svg
    rgba = bench.render_rgba(svg)
    result = bench.measure(rgba, source, rays)
    assert result["minimum_ray_colour_support"] == 1
    assert result["lower_wordmark"]["correct_colour_support"] > .98
    assert result["transparent_probes_pass"] == 7
    assert result["ballot_paper_rgba"] == [255, 255, 255, 255]
    red = np.linalg.norm(source.astype(float) - (206, 66, 66), axis=2) < 50
    painted = rgba[red]
    assert np.mean((painted[:, 3] == 255) & (np.abs(painted[:, :3].astype(int) - (214, 62, 62)).max(axis=1) <= 24)) > .9


@pytest.mark.skipif(not have_renderer(), reason="render extra required")
def test_slanted_flat_ring_ends_are_not_given_upturned_round_caps():
    """The outer ring's two ends are flat, slanted cuts. Noisy JPEG edges left the stroke
    fitter without a coverage contour, so its flat-cap check was skipped and each end got a
    round cap with an upturned bulge. The flat-cut check now falls back to the mask outline."""
    from plate import pipeline
    from plate.config import load

    source = np.asarray(Image.open(FIXTURE / "source.jpeg").convert("L")) < 128
    rgba = bench.render_rgba(pipeline.run(FIXTURE / "source.jpeg", load("logo")).svg)
    painted = (rgba[..., 3] > 127) & (rgba[..., :3].max(axis=2) < 128)
    for x0, y0, x1, y1 in [(440, 255, 480, 290), (555, 255, 590, 290)]:
        a, b = source[y0:y1, x0:x1], painted[y0:y1, x0:x1]
        # A round cap paints 20+ pixels beyond the flat cut; the flat end paints a handful.
        assert (b & ~a).sum() <= 14
