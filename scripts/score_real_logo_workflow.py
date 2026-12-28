"""Score browser-captured text against annotated source regions."""
import argparse
import html
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import cv2
import numpy as np
from PIL import Image


def read_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"))


def dark_ink(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) < 128


def reference_ink(rgb, case, box):
    """Approximate annotated lettering with fixed colour and geometry masks.

    These are pixel proxies for the five fixture lines, not hand-labelled masks.
    They are independent of the outlines selected by the editor.
    """
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if case.startswith("commons-"):
        # Curated Commons inputs are tightly cropped grayscale wordmarks on white.
        return gray < 128
    if case in ("research-force-heading", "research-force-tagline"):
        return gray > 140
    if case == "lantern-line":
        return gray < 120
    if case == "lantern-heading":
        y, x = np.indices(gray.shape)
        x, y = x + box[0] - 512, y + box[1] - 512
        radius = np.hypot(x, y)
        angle = np.degrees(np.arctan2(y, x))
        return (gray < 120) & (radius >= 265) & (radius <= 412) & (angle >= -147) & (angle <= -33)
    if case == "wavestead":
        r, g, b = (rgb[:, :, i].astype(int) for i in range(3))
        return (gray < 110) & (b > r + 2) & (g < 100)
    raise ValueError(f"Unknown reference case: {case}")


def bounds(mask):
    y, x = np.where(mask)
    return [int(x.min()), int(y.min()), int(x.max() + 1), int(y.max() + 1)] if len(x) else None


def compare(reference, candidate):
    if reference.shape != candidate.shape:
        raise ValueError("Image sizes differ")
    nr, nc = int(reference.sum()), int(candidate.sum())
    intersection = int((reference & candidate).sum())
    union = nr + nc - intersection
    result = {"reference_pixels": nr, "candidate_pixels": nc, "iou": intersection / union if union else None,
              "precision": intersection / nc if nc else None, "recall": intersection / nr if nr else None,
              "reference_bounds": bounds(reference), "candidate_bounds": bounds(candidate),
              "mean_edge_distance_px": None}
    if nr and nc:
        kernel = np.ones((3, 3), np.uint8)
        a = reference & ~(cv2.erode(reference.astype(np.uint8), kernel) > 0)
        b = candidate & ~(cv2.erode(candidate.astype(np.uint8), kernel) > 0)
        da = cv2.distanceTransform((~a).astype(np.uint8), cv2.DIST_L2, 5)
        db = cv2.distanceTransform((~b).astype(np.uint8), cv2.DIST_L2, 5)
        result["mean_edge_distance_px"] = float((da[b].mean() + db[a].mean()) / 2)
    return result


def overlay(reference, candidate):
    rgb = np.full((*reference.shape, 3), 255, dtype=np.uint8)
    rgb[reference] = (20, 110, 210)
    rgb[candidate] = (220, 45, 95)
    rgb[reference & candidate] = (75, 40, 115)
    return rgb


def edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def inspect_svg(path, reference):
    """Check that the exported document contains the requested live text."""
    root = ET.parse(path).getroot()
    ns = "{http://www.w3.org/2000/svg}"
    for text in root.iter(ns + "text"):
        if "".join(text.itertext()).strip() == reference:
            return {"live_text": True, "font": text.get("font-family"),
                    "on_path": any(True for _ in text.iter(ns + "textPath"))}
    return {"live_text": False}


def run(folder):
    data = json.loads((folder / "results.json").read_text())
    cards = []
    for row in data["cases"]:
        name = row["case"]
        reading = " ".join(row.get("initial", {}).get("words", "").casefold().split())
        reference = " ".join(row["reference"].casefold().split())
        row["ocr_character_errors"] = edit_distance(reference, reading)
        row["ocr_exact"] = reading == reference
        svg = folder / f"{name}.svg"
        if svg.exists():
            row["svg_check"] = inspect_svg(svg, row["reference"])
        paths = [folder / f"{name}-{kind}.png" for kind in ("source", "text")]
        if all(p.exists() for p in paths):
            source, text = map(read_rgb, paths)
            if row.get("inputVariant"):
                original = Path(__file__).resolve().parents[1] / row["image"]
                with Image.open(original) as image:
                    clean = image.convert("RGB").crop(row.get("evaluation", row["box"]))
                    clean.save(folder / f"{name}-reference.png")
                    source = np.asarray(clean)
            replacement = dark_ink(text)
            target = reference_ink(source, name, row.get("evaluation", row["box"]))
            selected = folder / f"{name}-selected.png"
            if selected.exists():
                row["selection_vs_reference"] = compare(target, dark_ink(read_rgb(selected)))
            row["text_vs_reference"] = compare(target, replacement)
            for candidate in row.get("candidateComparisons", []):
                if candidate["captured"]:
                    pixels = dark_ink(read_rgb(folder / candidate["filename"]))
                    candidate["vs_reference"] = compare(target, pixels)
            Image.fromarray(overlay(target, replacement)).save(folder / f"{name}-overlay.png")
        cards.append(row)
    data["summary"] = {"cases": len(cards), "exact_ocr": sum(r["ocr_exact"] for r in cards),
                       "character_errors": sum(r["ocr_character_errors"] for r in cards),
                       "reference_characters": sum(len(" ".join(r["reference"].casefold().split())) for r in cards),
                       "rendered_cases": sum("text_vs_reference" in r for r in cards)}
    (folder / "scored.json").write_text(json.dumps(data, indent=2) + "\n")
    parts = []
    esc = lambda v: html.escape(str(v))
    for row in cards:
        name = row["case"]
        images = []
        for kind in ("source", "reference", "selected", "text", "result", "overlay"):
            if (folder / f"{name}-{kind}.png").exists():
                images.append(f'<figure><figcaption>{kind}</figcaption><img src="{name}-{kind}.png"></figure>')
        for candidate in row.get("candidateComparisons", []):
            if "vs_reference" in candidate:
                label = candidate["fit"]["family"]
                iou = candidate["vs_reference"]["iou"]
                images.append(f'<figure><figcaption>{esc(label)} · {iou:.3f}</figcaption>'
                              f'<img src="{esc(candidate["filename"])}"></figure>')
        metrics = row.get("text_vs_reference", {})
        score = metrics.get("iou")
        parts.append(f'<section><h2>{esc(name)}</h2><p>Reference: {esc(row["reference"])} · OCR: {esc(row.get("initial", {}).get("words", ""))}</p>'
                     f'<p>Font: {esc(row.get("corrected", {}).get("family", "unknown"))} · text IoU: '
                     f'{score:.3f}' + '</p>' if score is not None else
                     f'<section><h2>{esc(name)}</h2><p>{esc(row.get("error", "No rendered comparison"))}</p>')
        parts[-1] += '<div class="images">' + "".join(images) + '</div></section>'
    page = """<!doctype html><meta charset="utf-8"><title>PLATE real-logo workflow</title>
<style>body{font:16px system-ui;max-width:1200px;margin:2rem auto;padding:0 1rem;background:#f5f5f5;color:#222}
section{background:white;padding:1rem;margin:1rem 0;border-radius:8px}.images{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem}
figure{margin:0;overflow:auto}img{max-width:100%;background:white}figcaption{font-weight:600}</style>
<h1>PLATE real-logo workflow</h1><p>Blue is source ink, pink is replacement, purple is overlap.
Source masks use fixture-specific colour and geometry thresholds and are approximate.</p>"""
    (folder / "review.html").write_text(page + "".join(parts))
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    data = run(args.folder)
    for row in data["cases"]:
        metric = row.get("text_vs_reference", {})
        print(row["case"], "IoU", metric.get("iou"), "edge px", metric.get("mean_edge_distance_px"),
              row.get("error", ""))
