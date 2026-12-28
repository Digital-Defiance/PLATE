"""Prepare common-mask whole/split crops for the reviewed boundary pilot.

The text division is manually supplied. The image boundary is snapped to the
nearest empty column gap around the experimental suggestion.
"""
import argparse
import json
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from scripts.bench_boundary_experiment import predictions
from scripts.experiment_wordmark_boundaries import propose

CASES = (('curated', '102', 'aeromexico', ('aero', 'mexico')),
         ('curated', '152', 'macOS Big Sur', ('macOS', 'Big Sur')),
         ('validation', '050', 'Mercedes Benz', ('Mercedes', 'Benz')))


def snap_boundary(image, suggestion):
    ink = np.asarray(image.convert('L')) < 235
    xs = np.flatnonzero(ink.any(axis=0))
    gaps = [(int(a+1), int(b)) for a, b in pairwise(xs) if b-a > 1]
    if not gaps:
        raise ValueError('No empty column gap')
    start, end = min(gaps, key=lambda gap: abs((gap[0]+gap[1])/2 - suggestion))
    if abs((start+end)/2 - suggestion) > max(8, .03 * image.width):
        raise ValueError('No nearby empty column gap')
    return (start+end)//2


def prepare(root, output):
    output.mkdir(parents=True, exist_ok=False)
    (output / 'crops').mkdir()
    (output / 'padded').mkdir()
    annotations, queries = [], []
    for group, ident, text, parts in CASES:
        path = root / f'commons-wordmark-{group}-v1/png/{ident}.png'
        with Image.open(path) as source:
            gray = source.convert('L')
        suggestion = predictions(propose(np.asarray(gray)))['combined']
        if suggestion is None:
            raise ValueError(f'No suggestion for {text}')
        boundary = snap_boundary(gray, suggestion)
        image = gray.point(lambda value: 0 if value < 235 else 255)
        width, height = image.size
        full = output / 'padded' / f'{ident}-full.png'
        ImageOps.expand(image, border=20, fill=255).save(full)
        partrows = []
        for j, (label, box) in enumerate(zip((text, *parts),
                ((0, 0, width, height), (0, 0, boundary, height),
                 (boundary, 0, width, height)), strict=True)):
            crop = image.crop(box)
            crop_path = output / 'crops' / f'{ident}-{j}.png'
            crop.save(crop_path)
            ImageOps.expand(crop, border=20, fill=255).save(output / 'padded' / crop_path.name)
            queries.append({'text': label, 'image': str(crop_path.resolve())})
            if j:
                partrows.append({'text': label, 'box': [box[0]+20, 20, box[2]+20, height+20]})
        annotations.append({'text': text, 'source': str(full.resolve()),
                            'box': [20, 20, width+20, height+20], 'parts': partrows,
                            'suggestion': suggestion, 'snapped_boundary': boundary})
    (output / 'annotations.json').write_text(json.dumps(annotations, indent=2) + '\n')
    (output / 'search-input.json').write_text(json.dumps({'cases': queries}, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    prepare(args.root, args.output)


if __name__ == '__main__':
    main()
