"""Experimental texture and stroke-width boundary proposals for wordmarks."""
import argparse
import json
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts.detect_wordmark_runs import detect as detect_v1


def features(image):
    gray = np.asarray(image, dtype=np.uint8)
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_RGB2GRAY)
    mask = (gray < 180).astype(np.uint8)
    padded = np.pad(mask, ((1, 1), (0, 0)))
    runs = np.sum(padded[1:] > padded[:-1], axis=0)
    distance = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    ridge = (distance >= cv2.dilate(distance, np.ones((3, 3), np.uint8))) & (distance > 0)
    return mask, runs, distance, ridge


def texture_proposal(mask, runs):
    xs = np.flatnonzero(mask.any(axis=0))
    if len(xs) < 40:
        return None
    values = (runs[xs] >= 4).astype(float)
    minimum = max(20, round(len(xs) * .18))
    sums = np.cumsum(values)
    best = None
    for i in range(minimum, len(xs) - minimum):
        left = sums[i-1] / i
        right = (sums[-1] - sums[i-1]) / (len(xs) - i)
        if max(left, right) < .65 or min(left, right) > .20 or abs(left-right) < .55:
            continue
        score = abs(left-right) * np.sqrt(i * (len(xs)-i) / len(xs)**2)
        if best is None or score > best['score']:
            best = {'x': int((xs[i-1] + xs[i]) // 2), 'score': float(score),
                    'left_fraction': float(left), 'right_fraction': float(right)}
    return best


def weight_proposal(mask, distance, ridge):
    height, width = mask.shape
    xs = np.flatnonzero(mask.any(axis=0))
    if len(xs) < 40:
        return None
    gaps = [(int(a+1), int(b)) for a, b in pairwise(xs) if b-a > 1]
    typical = float(np.median([b-a for a, b in gaps])) if gaps else 1.

    def median(start, end):
        values = distance[:, start:end][ridge[:, start:end]]
        return float(np.median(values)) if len(values) >= 10 else None

    best = None
    for a, b in gaps:
        x = (a+b) // 2
        if b-a < max(.22 * height, 2 * typical) or min(x, width-x) < .18 * width:
            continue
        left_mid, right_mid = x//2, (x+width)//2
        halves = [median(0, left_mid), median(left_mid, x),
                  median(x, right_mid), median(right_mid, width)]
        if any(v is None for v in halves):
            continue
        left, right = median(0, x), median(x, width)
        if not left or not right:
            continue
        ratio = max(left/right, right/left)
        # Each half must support the same direction of weight change.
        direction = np.sign(left-right)
        if ratio < 1.25 or any(np.sign(l-r) != direction for l in halves[:2] for r in halves[2:]):
            continue
        score = float(np.log(ratio))
        if best is None or score > best['score']:
            best = {'x': x, 'score': score, 'ratio': ratio}
    return best


def propose(image):
    mask, runs, distance, ridge = features(image)
    texture = texture_proposal(mask, runs)
    weight = weight_proposal(mask, distance, ridge)
    return {'v1': detect_v1(image)['boundary'],
            'texture': texture, 'weight': weight}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    args = parser.parse_args()
    with Image.open(args.image) as image:
        rgba = image.convert('RGBA')
        image = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba).convert('RGB')
        print(json.dumps(propose(np.asarray(image)), indent=2))


if __name__ == '__main__':
    main()
