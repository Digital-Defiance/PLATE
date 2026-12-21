"""Owner-provided Lantern logo diagnostic; manual reference is never native output.

Run with the render extra. Source-derived interior samples measure missing ink as
well as wrong colours, so deleting a troublesome ray/letter cannot improve support.
These are local diagnostics, not a complete silhouette or editable-text oracle.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from plate import metrics, pipeline
from plate.baseline import trace_baseline
from plate.config import load

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "samples/fixtures/lantern_voting"
NAVY = np.array([23, 38, 67])
GOLD = np.array([232, 191, 106])
STARS = [(233, 430), (220, 512), (233, 599),
         (790, 430), (803, 512), (790, 599)]
TRANSPARENT_PROBES = [(20, 20), (1000, 20), (20, 1000), (1000, 1000),
                      (511, 280), (330, 246), (310, 860)]


def prepare_source(rgb):
    """Case-specific white-matte removal; keep the ballot's enclosed white paper.

    The paper seed and thresholds are documented annotations, not an automatic
    general-purpose background detector. The untouched JPEG remains the authority.
    """
    value = rgb.min(axis=2)
    labels, _ = ndi.label(value >= 245)
    paper_id = labels[688, 524]
    if not paper_id or paper_id == labels[0, 0]:
        raise ValueError("annotated ballot seed is no longer enclosed white paper")
    paper = ndi.binary_dilation(labels == paper_id, iterations=1)
    core = (value < 215) | paper
    _, nearest = ndi.distance_transform_edt(~core, return_indices=True)
    foreground = rgb[tuple(nearest)].astype(float)
    contrast = 255 - foreground
    alpha = np.clip(np.sum((255-rgb.astype(float))*contrast, axis=2) /
                    np.maximum(np.sum(contrast**2, axis=2), 1), 0, 1)
    alpha[value >= 250] = 0
    alpha[core] = 1
    unmatte = np.clip((rgb-(1-alpha[..., None])*255) /
                      np.maximum(alpha[..., None], 1e-6), 0, 255)
    unmatte[alpha == 0] = 0
    return np.dstack([unmatte, alpha*255]).round().astype(np.uint8)


def render_rgba(svg):
    import cairosvg
    png = cairosvg.svg2png(bytestring=svg.encode(), output_width=1024, output_height=1024)
    return np.asarray(Image.open(io.BytesIO(png)).convert("RGBA"))


def unroll_heading(rgb):
    """Annotated polar crop for the OCR experiment; arc detection is NOT automatic."""
    import cv2
    theta = np.deg2rad(np.linspace(-146, -34, 800))
    radius = np.linspace(408, 272, 200)[:, None]
    x = (512 + radius*np.cos(theta)).astype(np.float32)
    y = (512 + radius*np.sin(theta)).astype(np.float32)
    return cv2.remap(rgb, x, y, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT,
                     borderValue=(255, 255, 255))


def colour_support(samples, wanted):
    """Fraction of required samples that have opaque ink of the expected colour."""
    samples = np.asarray(samples).reshape(-1, 4).astype(float)
    present = samples[:, 3] >= 242
    right = np.max(np.abs(samples[:, :3]-wanted), axis=1) <= 12
    return {"samples": len(samples), "coverage": float(present.mean()),
            "correct_colour_support": float((present & right).mean())}


def ray_samples(rgba, ends):
    a, b = np.asarray(ends, float)
    direction = (b-a)/np.linalg.norm(b-a)
    normal = np.array([-direction[1], direction[0]])
    centres = a + np.linspace(.1, .9, 41)[:, None]*(b-a)
    positions = (centres[:, None, :] + np.array([-1., 0., 1.])[None, :, None]*normal)
    xy = positions.reshape(-1, 2)
    return np.array([ndi.map_coordinates(rgba[:, :, c].astype(float),
                                        [xy[:, 1], xy[:, 0]], order=1)
                     for c in range(4)]).T


def measure(rgba, source, rays):
    ray_rows = [colour_support(ray_samples(rgba, ray["ends"]), GOLD) for ray in rays]
    star_rows = []
    for x, y in STARS:
        patch = source[y-27:y+28, x-27:x+28]
        core = ndi.binary_erosion(patch.max(axis=2) < 110)
        star_rows.append(colour_support(rgba[y-27:y+28, x-27:x+28][core], NAVY))
    core = ndi.binary_erosion(source[830:900, 225:805].max(axis=2) < 110)
    probes = [int(rgba[y, x, 3]) for x, y in TRANSPARENT_PROBES]
    return {
        "rays": ray_rows,
        "minimum_ray_colour_support": min(r["correct_colour_support"] for r in ray_rows),
        "stars": star_rows,
        "minimum_star_colour_support": min(r["correct_colour_support"] for r in star_rows),
        "lower_wordmark": colour_support(rgba[830:900, 225:805][core], NAVY),
        "transparent_probe_alpha": probes,
        "transparent_probes_pass": sum(a == 0 for a in probes),
        "ballot_paper_rgba": rgba[688, 524].tolist(),
    }


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    source_path = FIXTURE / "source.jpeg"
    source = np.asarray(Image.open(source_path).convert("RGB"))
    Image.fromarray(unroll_heading(source)).save(output / "heading-unrolled.png")
    prepared = output / "prepared.png"
    Image.fromarray(prepare_source(source)).save(prepared)
    rays = json.loads((FIXTURE / "source-rays.json").read_text())
    smooth = load("smooth")
    recipe = replace(smooth, work_size=2048, max_colors=24, simplify=.4,
                     snap_primitives=False, complete_hidden=False, remove_background=True,
                     palette=["#ffffff", "#e8bf6a", "#172643", "#f4dea7", "#0b162b",
                              "#ce4242", "#f6e7bf", "#5d5c64", "#c7b285", "#e3c788", "#232137"])
    rows = []
    for key, path, cfg in [("native-smooth-jpeg", source_path, smooth),
                           ("native-source-palette", prepared, recipe),
                           ("vtracer-prepared-control", prepared, smooth),
                           ("manual-clean-reference", None, None)]:
        print(key, flush=True)
        if cfg is None:
            svg = (FIXTURE / "clean.reference.svg").read_text()
        elif key.startswith("vtracer"):
            trace_baseline(path, output / f"{key}.svg", cfg)
            svg = (output / f"{key}.svg").read_text()
        else:
            svg = pipeline.run(path, cfg).svg
        (output / f"{key}.svg").write_text(svg)
        rgba = render_rgba(svg)
        Image.fromarray(rgba).save(output / f"{key}.png")
        row = {"name": key, "automatic_plate": key.startswith("native"),
               "stats": metrics.analyze_svg(svg), "diagnostic": measure(rgba, source, rays)}
        rows.append(row)
        if cfg is not None:
            (output / f"{key}.config.json").write_text(json.dumps(asdict(cfg), indent=2)+"\n")
    receipt = {"source_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
               "scope": "Diagnostic interior sampling; manual reference is output cleanup, not engine recovery.",
               "runs": rows}
    (output / "results.json").write_text(json.dumps(receipt, indent=2)+"\n")
    cards = "".join(f'<article><h2>{html.escape(r["name"])}</h2>'
                    f'<img src="{r["name"]}.svg" alt="{html.escape(r["name"])}">'
                    f'<pre>{html.escape(json.dumps(r, indent=2))}</pre></article>' for r in rows)
    (output / "comparison.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Lantern diagnostic</title>'
        '<style>body{font:16px system-ui;margin:2rem;background:#eee}'
        'main{display:flex;flex-wrap:wrap;gap:1rem}article{width:46%;min-width:300px}'
        'img{width:100%;background:#b7bdc5}pre{white-space:pre-wrap}</style>'
        '<h1>Lantern voting: automatic output and manual reference</h1>'
        '<p>The manual reference includes image-specific cleanup. Sampling is diagnostic; '
        'it does not certify silhouettes, typography or one-shot recognition.</p><main>'+cards+'</main>')
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "out/lantern-benchmark")
    run(parser.parse_args().output)
