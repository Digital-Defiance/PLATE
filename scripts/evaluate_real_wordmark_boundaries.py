"""Evaluate the manually selected real wordmark boundary pilot and controls."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.bench_wordmark_run_boundaries import summarize
from scripts.detect_wordmark_runs import detect


def evaluate(root):
    pilot = root / 'commons-multirun-pilot-v1'
    curated = root / 'commons-wordmark-curated-v1'
    validation = root / 'commons-wordmark-validation-v1'
    cases = []
    for annotation in json.loads((pilot / 'annotations.json').read_text()):
        parts = annotation['parts']
        expected = round((parts[0]['box'][2] + parts[1]['box'][0]) / 2)
        cases.append((annotation['text'], Path(annotation['source']), expected))
    cases.extend([('BUNDESLIGA', curated / 'png/016.png', 580),
                  ('Google play', curated / 'png/027.png', 619)])
    manifest = json.loads((validation / 'manifest.json').read_text())
    by_text = {case['text']: validation / case['image'] for case in manifest['cases']}
    for control in json.loads((pilot / 'uniform-controls.json').read_text()):
        cases.append((control['text'], by_text[control['text']], None))
    rows = []
    for text, path, expected in cases:
        with Image.open(path) as source:
            rgba = source.convert('RGBA')
            image = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba).convert('RGB')
            detected = detect(np.asarray(image))['boundary']
            rows.append({'text': text, 'image': str(path), 'expected': expected,
                         'detected': detected, 'tolerance': max(8, round(image.width * .03))})
    return {'note': 'Manually selected and inspected during development. Not an independent holdout.',
            'summary': summarize(rows), 'cases': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = evaluate(args.root)
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result['summary'], indent=2))


if __name__ == '__main__':
    main()
