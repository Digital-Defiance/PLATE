"""Diagnostic for the owner-provided glossy pencil/chain JPEG.

Run from the repository root with the render extra. This adds no tracing heuristic:
native PLATE variants and plain VTracer are evaluated against the same source.
The independently redrawn reference is reported separately, never as PLATE output.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.signal import savgol_filter

from plate import metrics, pipeline
from plate.baseline import trace_baseline
from plate.config import Config, load
from plate.raster import render_svg

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "samples/fixtures/gemini_pencil_chain"

# Interior rectangles; exclude actual material boundaries and white negative space.
# Coordinates are measured on the original JPEG, independent of converter output.
GRADIENT_ROIS = {
    "cyan_top": (655, 475, 708, 496),
    "cyan_bottom": (655, 561, 708, 580),
    "pencil_cap": (403, 255, 430, 279),
}
# (x0, x1, y0, y1, crossing direction, ideal half-coverage boundary).
STRAIGHT_EDGES = {
    "middle_top": (491, 541, 465, 483, "top", 471),
    "middle_bottom": (485, 539, 573, 590, "bottom", 583),
    "cyan_top": (656, 706, 465, 483, "top", 471),
    "cyan_bottom": (656, 706, 573, 590, "bottom", 583),
}


def boundary_positions(rgb, bounds):
    """Half-ink crossings in source pixel-centre coordinates; missing columns are NaN."""
    x0, x1, y0, y1, side, _ = bounds
    ink = 1 - rgb[y0:y1, x0:x1].astype(float).min(axis=2) / 255
    positions = []
    for col in ink.T:
        occupied = np.flatnonzero(col >= .5)
        if not len(occupied):
            positions.append(float("nan"))
            continue
        k = occupied[0] if side == "top" else occupied[-1]
        neighbour = k - 1 if side == "top" else k + 1
        if neighbour < 0 or neighbour >= len(col):
            positions.append(float("nan"))
            continue
        fraction = (.5 - col[k]) / (col[neighbour] - col[k])
        positions.append(y0 + k + fraction * (neighbour - k))
    return np.array(positions)


def edge_statistics(positions, ideal):
    """Keep missing edges and placement errors separate from apparent smoothness."""
    valid = np.isfinite(positions)
    values = positions[valid]
    if not len(values):
        return {"coverage": 0., "wobble_px": None, "offset_px": None, "peak_to_peak_px": None}
    return {"coverage": float(valid.mean()), "wobble_px": float(values.std()),
                "offset_px": float(values.mean() - ideal),
                "peak_to_peak_px": float(np.ptp(values))}


def measure(rgb, source):
    gradients = {}
    for name, (x0, y0, x1, y1) in GRADIENT_ROIS.items():
        actual = rgb[y0:y1, x0:x1].astype(float).mean(axis=1)
        wanted = source[y0:y1, x0:x1].astype(float).mean(axis=1)
        # Gentle filtering suppresses JPEG ringing without erasing vector colour steps.
        actual_s = gaussian_filter1d(actual, .7, axis=0)
        wanted_s = gaussian_filter1d(wanted, .7, axis=0)
        gradients[name] = {
            "profile_rmse": float(np.sqrt(np.mean((actual-wanted)**2))),
            "curvature_rmse": float(np.sqrt(np.mean(
                (np.diff(actual_s, n=2, axis=0)-np.diff(wanted_s, n=2, axis=0))**2))),
        }
    edges = {name: edge_statistics(boundary_positions(rgb, b), b[-1])
             for name, b in STRAIGHT_EDGES.items()}
    # Outer lower-left chain arc. Remove its broad curve; retain local edge ripples.
    # x<444 intersects the separate cyan link: it must not be mistaken for this arc.
    arc = boundary_positions(rgb, (444, 478, 545, 590, "bottom", 0))
    valid = np.isfinite(arc)
    curve_ripple = None
    if valid.all():
        curve_ripple = float(np.sqrt(np.mean((arc-savgol_filter(arc, 15, 3))**2)))
    return {"gradient_regions": gradients, "straight_edges": edges,
                "curve_coverage": float(valid.mean()), "curve_ripple_px": curve_ripple}


def write_report(directory, source_path, rows):
    """Self-contained source/output comparison; preserve each output's actual role."""
    source_url = "data:image/jpeg;base64,"+base64.b64encode(source_path.read_bytes()).decode()
    cards = [f'<article><h2>Original JPEG</h2><img src="{source_url}"></article>']
    for label, row in rows.items():
        svg = (directory / f"{label}.svg").read_text().split("?>")[-1]
        error = np.mean([r["profile_rmse"] for r in row["gradient_regions"].values()])
        cards.append(f'<article><h2>{html.escape(label)}</h2>'
                     f'<p>{html.escape(row["role"])}</p>{svg}'
                     f'<p>{row["shapes"]} objects · {row["gradients"]} gradients · '
                     f'SSIM {row.get("ssim")} · gradient profile RMSE {error:.3f}</p></article>')
    (directory / "comparison.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Pencil/chain benchmark</title>'
        '<style>body{font:15px system-ui;background:#eee;margin:24px}'
        'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:20px}'
        'article{background:white;padding:16px}img,svg{width:100%;height:auto}'
        'h2{font-size:18px}p{line-height:1.5}</style>'
        '<h1>Pencil, chain and cloud</h1><p>The clean reference is an image-specific redraw. '
        'It is not an automatic PLATE result. The Gemini alternate changes the composition '
        'and is shown for structural ideas only.</p><main>'+"".join(cards)+'</main>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "out/gemini-pencil-benchmark")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    source_path = FIXTURE / "source.jpeg"
    source = np.asarray(Image.open(source_path).convert("RGB"))
    rgba = np.dstack((source, np.full(source.shape[:2], 255, np.uint8)))
    rows = {}

    def record(label, svg, role, cfg=None, seconds=None):
        (args.output / f"{label}.svg").write_text(svg)
        rgb = render_svg(svg, (1024, 1024))
        Image.fromarray(rgb).save(args.output / f"{label}.png")
        row = dict(role=role, **metrics.analyze_svg(svg),
                   **metrics.fidelity(svg, rgba), **measure(rgb, source))
        if cfg is not None:
            row["config"] = asdict(cfg)
        if seconds is not None:
            row["trace_seconds"] = seconds
        rows[label] = row
        print(f"{label}: shapes={row['shapes']} gradients={row['gradients']} "
              f"SSIM={row.get('ssim')} profile_RMSE="
              f"{np.mean([r['profile_rmse'] for r in row['gradient_regions'].values()]):.3f}",
              flush=True)

    variants = {
        "plate-default": Config(),
        "plate-max": load("max"),
        "plate-smooth": load("smooth"),
        "plate-palette": load(config_path=FIXTURE / "palette-recipe.toml"),
    }
    for label, cfg in variants.items():
        result = pipeline.run(source_path, cfg)
        record(label, result.svg, "automatic PLATE output", cfg, result.stats["t_total"])
    baseline_path = args.output / "vtracer.svg"
    trace_baseline(source_path, baseline_path, Config())
    record("vtracer", baseline_path.read_text(), "plain VTracer control", Config())
    record("clean-reference", (FIXTURE / "clean.reference.svg").read_text(),
           "independent image-specific reconstruction; not PLATE output")
    # Different viewBox/composition: shown for structure, excluded from numeric comparison.
    alternate = (FIXTURE / "gemini.alternate.svg").read_text()
    (args.output / "gemini-alternate.svg").write_text(alternate)
    report = {"source_sha256": hashlib.sha256(source_path.read_bytes()).hexdigest(),
                  "source_metrics": measure(source, source), "results": rows}
    (args.output / "results.json").write_text(json.dumps(report, indent=2)+"\n")
    write_report(args.output, source_path, rows)
    page = args.output / "comparison.html"
    page.write_text(page.read_text().replace('</main>', '<article><h2>Gemini alternate</h2>'
                    '<p>512×512 simplified redesign; layout and terminal count differ.</p>'
                    +alternate+'</article></main>'))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
