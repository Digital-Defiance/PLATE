"""Suggest conservative horizontal run boundaries in a wordmark raster."""
import argparse
import json
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def components(gray, rgb=None):
    """Measure large connected ink components, ignoring small marks."""
    gray = np.asarray(gray, dtype=np.uint8)
    if gray.ndim != 2 or min(gray.shape) < 2:
        return []
    mask = (gray < 235).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    height = gray.shape[0]
    result = []
    for i in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[i])
        if h < .35 * height or area < max(10, .0015 * height * height):
            continue
        selected = labels[y:y+h, x:x+w] == i
        contours, _ = cv2.findContours(selected.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        perimeter = sum(cv2.arcLength(c, True) for c in contours)
        if perimeter <= 0:
            continue
        inside = cv2.erode(selected.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        if not inside.any():
            inside = selected
        color = (np.median(rgb[y:y+h, x:x+w][inside], axis=0).tolist()
                 if rgb is not None else None)
        result.append({"left": x, "right": x+w, "height": h, "color": color,
                       "tone": float(np.median(gray[y:y+h, x:x+w][inside])),
                       "stroke": max(1e-6, 2 * area / perimeter / h)})
    return sorted(result, key=lambda c: c["left"])


def mad(values):
    values = np.asarray(values, dtype=float)
    return float(np.median(np.abs(values - np.median(values))))


def detect(image):
    """Return a single supported boundary or None, with diagnostic evidence."""
    image = np.asarray(image, dtype=np.uint8)
    rgb = image if image.ndim == 3 and image.shape[2] == 3 else None
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY) if rgb is not None else image
    chars = components(gray, rgb)
    if len(chars) < 4:
        return {"boundary": None, "candidates": []}
    gaps = [max(0, b["left"] - a["right"]) for a, b in pairwise(chars)]
    positive = [g for g in gaps if g > 0]
    typical_gap = float(np.median(positive)) if positive else 1.
    candidates = []
    for i in range(2, len(chars)-1):
        left, right = chars[:i], chars[i:]
        edge = max(c["right"] for c in left)
        next_edge = min(c["left"] for c in right)
        if next_edge <= edge:
            continue
        tones = [[c["tone"] for c in group] for group in (left, right)]
        strokes = [np.log([c["stroke"] for c in group]) for group in (left, right)]
        tone = abs(float(np.median(tones[0]) - np.median(tones[1]))) / 255
        tone_noise = max(float(np.mean(np.abs(np.asarray(v) - np.median(v)))) for v in tones) / 255
        stroke = abs(float(np.median(strokes[0]) - np.median(strokes[1])))
        stroke_noise = max(mad(v) for v in strokes)
        gap_ratio = (next_edge - edge) / max(1., typical_gap)
        tone_ok = tone >= .18 and tone_noise <= .10
        color_delta = color_noise = 0.
        if rgb is not None:
            colors = [np.asarray([c["color"] for c in group]) for group in (left, right)]
            centers = [np.median(v, axis=0) for v in colors]
            color_delta = float(np.linalg.norm(centers[0] - centers[1]) / (255 * np.sqrt(3)))
            color_noise = max(float(np.mean(np.linalg.norm(v - center, axis=1)))
                              for v, center in zip(colors, centers)) / (255 * np.sqrt(3))
        color_ok = color_delta >= .18 and color_noise <= .10
        stroke_ok = stroke >= .50 and stroke_noise <= .30 and gap_ratio >= 1.15
        tight_weight_change = (len(left) >= 4 and len(right) >= 4 and
                               stroke >= .40 and stroke_noise <= .10)
        separated_style_change = (stroke >= .35 and stroke_noise <= .20 and gap_ratio >= 2.5)
        score = max((tone - tone_noise) / .18 if tone_ok else 0.,
                    (color_delta - color_noise) / .18 if color_ok else 0.,
                    stroke / .45 if stroke_ok else 0.,
                    stroke / .40 if tight_weight_change else 0.,
                    (stroke / .30) * min(2., gap_ratio / 2.5) if separated_style_change else 0.)
        candidates.append({"x": (edge + next_edge) // 2, "tone_delta": tone,
                           "color_delta": color_delta, "color_noise": color_noise,
                           "tone_noise": tone_noise, "stroke_noise": stroke_noise,
                           "stroke_log_ratio": stroke, "gap_ratio": gap_ratio,
                           "score": score})
    best = max(candidates, key=lambda c: c["score"], default=None)
    return {"boundary": best["x"] if best and best["score"] > 0 else None, "candidates": candidates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    with Image.open(args.image) as source:
        rgba = source.convert("RGBA")
        background = Image.new("RGBA", rgba.size, "white")
        result = detect(np.asarray(Image.alpha_composite(background, rgba).convert("RGB")))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
