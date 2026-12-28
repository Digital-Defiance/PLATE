"""Generate controlled wordmark rasters and evaluate run-boundary detection."""
import argparse
import json
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts.detect_wordmark_runs import detect

FONT_FILES = ("lato/Lato-Regular.ttf", "lato/Lato-Bold.ttf",
              "lato/Lato-Italic.ttf", "ibmplexserif/IBMPlexSerif-Regular.ttf",
              "ibmplexserif/IBMPlexSerif-Bold.ttf", "abrilfatface/AbrilFatface-Regular.ttf")
FONT_SETS = {"pilot": FONT_FILES, "holdout": (
    "barlow/Barlow-Regular.ttf", "barlow/Barlow-Bold.ttf", "barlow/Barlow-Italic.ttf",
    "andika/Andika-Regular.ttf", "andika/Andika-Bold.ttf", "anton/Anton-Regular.ttf")}
WORDS = ("HARBOR", "MOSAIC", "NORTH", "VECTOR", "SUNFIELD", "LUMEN", "CRESCENT",
         "CIRCUIT", "ORCHARD", "SUMMIT", "SILVER", "ATLAS", "RIVER", "MOTION",
         "PRISM", "SIGNAL", "STUDIO", "PIONEER", "MARKET", "VALLEY")


def summarize(rows):
    positive = [r for r in rows if r["expected"] is not None]
    negative = [r for r in rows if r["expected"] is None]
    correct = sum(r["detected"] is not None and abs(r["detected"] - r["expected"]) <= r["tolerance"]
                  for r in positive)
    wrong = sum(r["detected"] is not None for r in positive) - correct
    false = sum(r["detected"] is not None for r in negative)
    return {"positive": len(positive), "negative": len(negative), "correct": correct,
            "wrong_location": wrong, "missed": len(positive) - correct - wrong,
            "false_splits": false, "recall": correct / len(positive) if positive else None,
            "false_split_rate": false / len(negative) if negative else None}


def generate(font_root, output, count=40, seed=981, font_set="pilot"):
    output.mkdir(parents=True, exist_ok=False)
    (output / "png").mkdir()
    rng = random.Random(seed)
    paths = [font_root / "ofl" / name for name in FONT_SETS[font_set]]
    fonts = [ImageFont.truetype(str(path), 80) for path in paths]
    rows = []
    for kind in ("uniform", "color", "weight", "family"):
        for _ in range(count):
            left, right = rng.sample(WORDS, 2)
            if rng.random() < .5:
                left, right = left.title(), right.title()
            first = rng.randrange(len(fonts))
            second = first
            if kind == "weight":
                first, second = (0, 1) if rng.random() < .5 else (3, 4)
            elif kind == "family":
                second = rng.choice([i for i in range(len(fonts)) if i != first])
            tones = (35, 35) if kind != "color" else (145, 35)
            gap = rng.randint(12, 36)
            image = Image.new("L", (1600, 160), 255)
            draw = ImageDraw.Draw(image)
            x, baseline = 10, 110
            draw.text((x, baseline), left, font=fonts[first], fill=tones[0], anchor="ls")
            x += round(draw.textlength(left, font=fonts[first]))
            boundary = x + gap // 2
            x += gap
            draw.text((x, baseline), right, font=fonts[second], fill=tones[1], anchor="ls")
            ink = np.asarray(image) < 235
            ys, xs = np.where(ink)
            box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
            image = image.crop(box)
            expected = boundary - box[0] if kind != "uniform" else None
            key = f"{len(rows):04d}"
            image.save(output / "png" / (key + ".png"))
            detected = detect(np.asarray(image))["boundary"]
            rows.append({"id": key, "kind": kind, "expected": expected, "detected": detected,
                         "tolerance": max(8, round(image.width * .03))})
    return {"seed": seed, "font_set": font_set, "summary": summarize(rows), "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font_root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=40, help="Examples per kind")
    parser.add_argument("--seed", type=int, default=981)
    parser.add_argument("--font-set", choices=FONT_SETS, default="pilot")
    args = parser.parse_args()
    result = generate(args.font_root, args.output, args.count, args.seed, args.font_set)
    (args.output / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["summary"], indent=2))


if __name__ == "__main__":
    main()
