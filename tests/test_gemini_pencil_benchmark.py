"""Independent fixture provenance and checks on the new diagnostic measurements."""
import hashlib
import importlib.util
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pytest
from PIL import Image

from plate.raster import have_renderer, render_svg

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "samples/fixtures/gemini_pencil_chain"


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name+".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_owner_supplied_files_are_preserved_verbatim():
    assert hashlib.sha256((FIXTURE / "source.jpeg").read_bytes()).hexdigest() == (
        "6f624e85a0c79164e5c106f64caf9c69cdcd66ef53d441ded135ffd6cc0f8c71")
    assert hashlib.sha256((FIXTURE / "gemini.alternate.svg").read_bytes()).hexdigest() == (
        "9c894a46bdd46849bed75b520af3b013c98a00ea67286f67bf32cda00aaacfc4")
    with Image.open(FIXTURE / "source.jpeg") as image:
        assert image.size == (1024, 1024) and image.format == "JPEG"


def test_clean_reference_is_reproducible_and_has_real_vector_gradients():
    expected = (FIXTURE / "clean.reference.svg").read_text()
    assert script("make_gemini_pencil_reference").make_reference(FIXTURE / "source.jpeg") == expected
    root = ET.fromstring(expected)
    ids = [e.get("id") for e in root.iter() if e.get("id")]
    assert len(ids) == len(set(ids))
    assert not any(e.tag.rsplit("}", 1)[-1] in {"image", "filter", "use", "script"}
                   for e in root.iter())
    gradients = [e for e in root.iter() if e.tag.endswith("}linearGradient")]
    assert len(gradients) == 14
    for g in gradients:
        offsets = [float(e.get("offset")) for e in g]
        assert offsets[0] == 0 and offsets[-1] == 1 and offsets == sorted(offsets)
    for e in root.iter():
        for value in e.attrib.values():
            if value.startswith("url(#"):
                assert value[5:-1] in ids


def test_edge_measurement_detects_waves_offsets_and_missing_geometry():
    b = script("bench_gemini_pencil")
    crisp = np.zeros(50)+471
    waved = crisp+np.sin(np.arange(50)/3)
    assert b.edge_statistics(crisp, 471)["wobble_px"] == 0
    assert b.edge_statistics(waved, 471)["wobble_px"] > .6
    assert b.edge_statistics(crisp+4, 471)["offset_px"] == 4
    absent = b.edge_statistics(np.full(50, np.nan), 471)
    assert absent["coverage"] == 0 and absent["wobble_px"] is None


def test_boundary_extraction_uses_fractional_coverage_and_detects_absence():
    b = script("bench_gemini_pencil")
    rgb = np.full((12, 10, 3), 255, np.uint8)
    rgb[5:] = 0
    positions = b.boundary_positions(rgb, (0, 10, 0, 12, "top", 5))
    assert np.allclose(positions, 4.5)
    rgb[:] = 255
    assert np.isnan(b.boundary_positions(rgb, (0, 10, 0, 12, "top", 5))).all()


def test_gradient_measurement_rejects_flat_or_quantized_substitutes():
    b = script("bench_gemini_pencil")
    source = np.full((1024, 1024, 3), 255, np.uint8)
    for x0, y0, x1, y1 in b.GRADIENT_ROIS.values():
        source[y0:y1, x0:x1] = np.linspace(20, 200, y1-y0).astype(np.uint8)[:, None, None]
    same = b.measure(source, source)
    flat = b.measure(np.full_like(source, 110), source)
    quantized = b.measure((source//40)*40, source)
    for name in b.GRADIENT_ROIS:
        assert same["gradient_regions"][name]["profile_rmse"] == 0
        assert flat["gradient_regions"][name]["profile_rmse"] > 40
        assert quantized["gradient_regions"][name]["curvature_rmse"] > 1


@pytest.mark.skipif(not have_renderer(), reason="reference edge check requires Cairo")
def test_reference_chain_edges_are_straight_and_present():
    b = script("bench_gemini_pencil")
    source = np.asarray(Image.open(FIXTURE / "source.jpeg").convert("RGB"))
    rgb = render_svg((FIXTURE / "clean.reference.svg").read_text(), (1024, 1024))
    measured = b.measure(rgb, source)
    for row in measured["straight_edges"].values():
        assert row["coverage"] == 1
        assert row["wobble_px"] < .01
        assert abs(row["offset_px"]) < 1
    # The source's cyan-link end is a different object; don't include it in this arc.
    assert b.measure(source, source)["curve_ripple_px"] < .1
