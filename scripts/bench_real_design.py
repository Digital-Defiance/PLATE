"""Benchmark real logo tracing and annotated text crops.

Run with the render extra. Optional FontID inference uses a separate Python
environment with onnxruntime and the plate-fontid checkout.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import cv2
from PIL import Image

from plate import metrics, pipeline
from plate.baseline import trace_baseline
from plate.bakeoff.score import fidelity
from plate.config import load
from plate.raster import render_svg

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Region:
    text: str
    box: tuple[int, int, int, int] | None = None
    curved: bool = False
    expected_family: str | None = None


@dataclass(frozen=True)
class Case:
    name: str
    source: Path
    regions: tuple[Region, ...]
    upscale: float = 1.0
    transparent: bool = False


def cases(wavestead: Path | None = None) -> list[Case]:
    result = [
        Case("research-force", ROOT / "samples/fixtures/research_force_logo.jpeg", (
            Region("RESEARCH FORCE", (40, 930, 1110, 1025)),
            Region("INDEPENDENT RESEARCH. ON THE RECORD.", (165, 1060, 980, 1105)),
        ), upscale=2),
        Case("lantern", ROOT / "samples/fixtures/lantern_voting/source.jpeg", (
            Region("VOTING LIBRARY", (220, 825, 805, 900)),
            Region("LANTERN", curved=True),
        ), transparent=True),
    ]
    if wavestead is not None:
        result.append(Case("wavestead", wavestead, (
            Region("Wavestead", (710, 245, 2110, 490), expected_family="VAG Rounded"),
        ), transparent=True))
    return result


def white_composite(image: Image.Image) -> Image.Image:
    rgba = image.convert("RGBA")
    background = Image.new("RGBA", rgba.size, "white")
    return Image.alpha_composite(background, rgba).convert("RGB")


def normalized_text(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def character_error(expected: str, actual: str) -> float:
    """Levenshtein distance divided by the normalized reference length."""
    a, b = normalized_text(expected), normalized_text(actual)
    if not a:
        raise ValueError("Reference text must contain letters or numbers")
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (left != right)))
        previous = current
    return previous[-1] / len(a)


def crop_region(image: Image.Image, region: Region) -> Image.Image:
    if region.curved:
        # The Lantern crop uses its existing hand-annotated polar transform.
        spec = importlib.util.spec_from_file_location("lantern_bench", ROOT / "scripts/bench_lantern_voting.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return Image.fromarray(module.unroll_heading(np.asarray(image.convert("RGB"))))
    if region.box is None:
        raise ValueError("Straight regions require a bounding box")
    left, top, right, bottom = region.box
    if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
        raise ValueError(f"Region {region.box} exceeds image {image.size}")
    return image.crop(region.box)


def ocr_image(image: Image.Image) -> Image.Image:
    """Prepare a high-contrast line for the optional Tesseract CLI diagnostic."""
    import cv2
    gray = np.asarray(image.convert("L"))
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    if np.median(border) < 128:
        gray = 255 - gray
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return Image.fromarray(binary)


def text_alignment(source: Image.Image, rendered: Image.Image) -> dict:
    """Compare foreground masks in a fixed annotated text region."""
    if source.size != rendered.size:
        raise ValueError("Text crops must have the same dimensions")
    a = np.asarray(ocr_image(source)) < 128
    b = np.asarray(ocr_image(rendered)) < 128
    union = int(np.count_nonzero(a | b))
    if not a.any() or not b.any():
        return {"ink_iou": 0.0 if union else None, "mean_ink_distance_px": None}
    distance_a = cv2.distanceTransform((~a).astype(np.uint8), cv2.DIST_L2, 5)
    distance_b = cv2.distanceTransform((~b).astype(np.uint8), cv2.DIST_L2, 5)
    return {"ink_iou": float(np.count_nonzero(a & b) / union),
            "mean_ink_distance_px": float((distance_a[b].mean() + distance_b[a].mean()) / 2)}


def read_ocr(image: Image.Image, executable: str | None) -> str | None:
    if not executable:
        return None
    buffer = io.BytesIO()
    ocr_image(image).save(buffer, format="PNG")
    result = subprocess.run([executable, "stdin", "stdout", "--psm", "7"],
                            input=buffer.getvalue(), capture_output=True, check=True, timeout=60)
    return " ".join(result.stdout.decode().split())


def run(output: Path, selected: list[Case], font_python: Path | None = None,
        font_index: Path | None = None, fontid_root: Path | None = None, reuse: bool = False) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    previous = {}
    if reuse:
        previous = {row["name"]: row for row in json.loads((output / "results.json").read_text())["cases"]}
    tesseract = shutil.which("tesseract")
    rows = []
    queries = []
    for case in selected:
        folder = output / case.name
        folder.mkdir(exist_ok=True)
        with Image.open(case.source) as raw:
            source = white_composite(raw)
        source.save(folder / "source.png")
        cfg = replace(load("smooth"), upscale=case.upscale, remove_background=case.transparent)
        digest = hashlib.sha256(case.source.read_bytes()).hexdigest()
        if reuse:
            old = previous[case.name]
            if old["source_sha256"] != digest:
                raise ValueError(f"Source changed for {case.name}")
            svg = (folder / "plate.svg").read_text(encoding="utf-8")
            seconds = old["seconds"]
        else:
            cv2.setRNGSeed(0)
            start = time.perf_counter()
            svg = pipeline.run(case.source, cfg).svg
            seconds = time.perf_counter() - start
            (folder / "plate.svg").write_text(svg, encoding="utf-8")
        # Limit metric resolution while retaining original coordinates for text crops.
        size = source.size
        rendered = Image.fromarray(render_svg(svg, size))
        rendered.save(folder / "plate.png")
        scale = min(1, 1024 / max(size))
        metric_size = tuple(max(8, round(n * scale)) for n in size)
        ref = np.asarray(source.resize(metric_size, Image.Resampling.LANCZOS))
        scores = fidelity(svg, ref)
        control_path = folder / "vtracer.svg"
        if reuse:
            control_seconds = old["vtracer"]["seconds"]
        else:
            start = time.perf_counter()
            trace_baseline(case.source, control_path, cfg)
            control_seconds = time.perf_counter() - start
        control_svg = control_path.read_text(encoding="utf-8")
        Image.fromarray(render_svg(control_svg, size)).save(folder / "vtracer.png")
        control_scores = fidelity(control_svg, ref)
        regions = []
        for number, region in enumerate(case.regions):
            source_crop = crop_region(source, region)
            rendered_crop = crop_region(rendered, region)
            crop_path = folder / f"text-{number}-source.png"
            source_crop.save(crop_path)
            rendered_crop.save(folder / f"text-{number}-plate.png")
            recognized = read_ocr(source_crop, tesseract)
            rendered_text = read_ocr(rendered_crop, tesseract)
            entry = {"expected": region.text, "assisted_curve": region.curved,
                     "box": region.box,
                     "source_ocr": recognized, "plate_ocr": rendered_text,
                     "alignment": text_alignment(source_crop, rendered_crop),
                     "source_cer": None if recognized is None else character_error(region.text, recognized),
                     "plate_cer": None if rendered_text is None else character_error(region.text, rendered_text),
                     "expected_family": region.expected_family}
            regions.append(entry)
            queries.append({"image": str(crop_path.resolve()), "entry": entry})
        text_elements = sum(el.tag.rsplit("}", 1)[-1] == "text" for el in ET.fromstring(svg).iter())
        rows.append({"name": case.name, "source_sha256": digest,
                     "config": old["config"] if reuse and "config" in old else asdict(cfg),
                     "seconds": seconds, "fidelity": scores, "editability": metrics.analyze_svg(svg),
                     "live_text_elements": text_elements, "regions": regions,
                     "vtracer": {"seconds": control_seconds, "fidelity": control_scores,
                                 "editability": metrics.analyze_svg(control_svg)}})
    if font_python and font_index and fontid_root:
        request = output / "font-queries.json"
        request.write_text(json.dumps([q["image"] for q in queries]), encoding="utf-8")
        command = [str(font_python), "-B", str(ROOT / "scripts/bench_font_worker.py"),
                   "--index", str(font_index), "--fontid-root", str(fontid_root), str(request)]
        response = subprocess.run(command, capture_output=True, text=True, check=True, timeout=600)
        matches = json.loads(response.stdout)
        for query, hits in zip(queries, matches, strict=True):
            query["entry"]["font_top5"] = hits
            expected = query["entry"]["expected_family"]
            if expected:
                query["entry"]["expected_family_rank"] = next(
                    (i for i, hit in enumerate(hits, 1)
                     if expected.casefold() in hit["family_name"].casefold()), None)
    report = {"ocr_backend": "Tesseract CLI, single-line mode" if tesseract else None,
              "scope": "Annotated crops; curved Lantern uses a manual transform. Font names are candidates.",
              "cases": rows}
    if font_index:
        report["font_index_sha256"] = hashlib.sha256((font_index / "index.f16.bin").read_bytes()).hexdigest()
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    cards = "".join(
        f'<article><h2>{html.escape(row["name"])}</h2><div class="pair">'
        f'<figure><img src="{row["name"]}/source.png"><figcaption>Source</figcaption></figure>'
        f'<figure><img src="{row["name"]}/plate.png"><figcaption>PLATE</figcaption></figure>'
        f'<figure><img src="{row["name"]}/vtracer.png"><figcaption>VTracer</figcaption></figure></div>'
        f'<pre>{html.escape(json.dumps(row, indent=2))}</pre></article>' for row in rows)
    (output / "comparison.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>PLATE real design benchmark</title>'
        '<style>body{font:16px system-ui;margin:2rem;background:#eee}.pair{display:flex}'
        'figure{width:31%;margin:1%}img{width:100%}pre{white-space:pre-wrap}</style>'
        '<h1>Real design benchmark</h1>' + cards, encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "out/real-design-benchmark")
    parser.add_argument("--wavestead", type=Path)
    parser.add_argument("--font-python", type=Path)
    parser.add_argument("--font-index", type=Path)
    parser.add_argument("--fontid-root", type=Path)
    parser.add_argument("--reuse", action="store_true", help="Recalculate scores using saved SVGs")
    args = parser.parse_args()
    font_args = (args.font_python, args.font_index, args.fontid_root)
    if any(font_args) and not all(font_args):
        parser.error("Provide all three FontID options together")
    run(args.output, cases(args.wavestead), *font_args, reuse=args.reuse)
