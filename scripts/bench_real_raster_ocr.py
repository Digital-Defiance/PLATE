"""Prepare and score local OCR comparisons on the real-logo raster variants."""
import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.bench_fontid_ocr_crosscheck import edit_counts
from scripts.bench_fontid_ocr_preprocessing import prepare_image
from scripts.bench_fontid_real_wordmarks import read_crop, source_cases
from scripts.make_real_logo_variants import CONDITIONS, SOURCES

METHODS = ("binary3", "gray1")


def prepare(variants, output):
    with output.open("x") as stream:
        for condition in CONDITIONS:
            folder = variants / condition
            manifest = json.loads((folder / "manifest.json").read_text())["files"]
            for name, original, box, words, curved in source_cases():
                source = original.relative_to(Path(__file__).resolve().parents[1]).as_posix()
                if source not in SOURCES:
                    continue
                path = folder / manifest[source]
                if curved:
                    gray = read_crop(path, box, True)
                else:
                    with Image.open(path) as image:
                        gray = np.asarray(image.convert("L").crop(box))
                for method in METHODS:
                    buf = io.BytesIO()
                    Image.fromarray(prepare_image(gray, method)).save(buf, format="PNG")
                    stream.write(json.dumps({"case": name, "condition": condition, "method": method,
                                             "word": words, "image": base64.b64encode(buf.getvalue()).decode()}) + "\n")


def score(rows):
    groups = {}
    for row in rows:
        key = row["condition"] + "/" + row["method"]
        g = groups.setdefault(key, {"queries": 0, "exact": 0, "errors": 0, "characters": 0})
        truth = " ".join(row["word"].casefold().split())
        reading = " ".join(row["reading"].casefold().split())
        errors = edit_counts(truth, reading)[0]
        g["queries"] += 1
        g["exact"] += int(errors == 0)
        g["errors"] += errors
        g["characters"] += len(truth)
    return groups


def score_selection(rows):
    """Evaluate the browser's bounded grayscale selection rule on paired reads."""
    pairs = {}
    for row in rows:
        if row["method"] not in METHODS:
            continue
        key = tuple(row.get(k) for k in ("split", "family", "case", "word", "height", "encoding", "condition"))
        pair = pairs.setdefault(key, {})
        if row["method"] in pair:
            raise ValueError("Duplicate OCR reading")
        pair[row["method"]] = row
    groups = {}
    for key, pair in pairs.items():
        if set(pair) != set(METHODS):
            raise ValueError("Expected paired binary and grayscale readings")
        first, gray = pair["binary3"], pair["gray1"]
        use = ((not first["reading"].strip() or first["confidence"] < 85)
               and bool(gray["reading"].strip()) and gray["confidence"] >= 65
               and gray["confidence"] >= (first["confidence"] if first["reading"].strip() else 0) + 5)
        selected = gray if use else first
        group = groups.setdefault(key[0] or key[-1] or "real",
                                  {"queries": 0, "selected_gray": 0, "binary_errors": 0,
                                   "selected_errors": 0, "binary_exact": 0, "selected_exact": 0})
        truth = " ".join(first["word"].casefold().split())
        errors = [edit_counts(truth, " ".join(r["reading"].casefold().split()))[0]
                  for r in (first, selected)]
        group["queries"] += 1
        group["selected_gray"] += int(use)
        group["binary_errors"] += errors[0]
        group["selected_errors"] += errors[1]
        group["binary_exact"] += int(errors[0] == 0)
        group["selected_exact"] += int(errors[1] == 0)
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("variants", type=Path)
    prep.add_argument("output", type=Path)
    scoring = sub.add_parser("score")
    scoring.add_argument("readings", type=Path)
    selection = sub.add_parser("select")
    selection.add_argument("readings", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.variants, args.output)
    else:
        rows = [json.loads(line) for line in args.readings.read_text().splitlines() if line]
        print(json.dumps(score_selection(rows) if args.command == "select" else score(rows), indent=2))
