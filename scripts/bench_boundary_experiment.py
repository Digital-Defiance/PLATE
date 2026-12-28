"""Compare experimental boundary proposals against frozen local datasets."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.experiment_wordmark_boundaries import propose


def predictions(proposal):
    texture = proposal['texture']['x'] if proposal['texture'] else None
    weight = proposal['weight']['x'] if proposal['weight'] else None
    v1 = proposal['v1']
    def first(*values):
        return next((v for v in values if v is not None), None)
    return {'v1': v1, 'texture': texture, 'weight': weight,
            'v1_texture': first(v1, texture), 'combined': first(v1, texture, weight)}


def metrics(rows, method):
    positive = [r for r in rows if r['expected'] is not None]
    negative = [r for r in rows if r['expected'] is None]
    correct = sum(r['predictions'][method] is not None and
                  abs(r['predictions'][method] - r['expected']) <= r['tolerance'] for r in positive)
    wrong = sum(r['predictions'][method] is not None for r in positive) - correct
    false = sum(r['predictions'][method] is not None for r in negative)
    return {'positive': len(positive), 'correct': correct, 'wrong_location': wrong,
            'missed': len(positive)-correct-wrong, 'negative': len(negative), 'false_splits': false}


def evaluate(cases):
    rows = []
    for name, path, expected, kind in cases:
        with Image.open(path) as image:
            rgba = image.convert('RGBA')
            image = Image.alpha_composite(Image.new('RGBA', rgba.size, 'white'), rgba).convert('RGB')
            proposal = propose(np.asarray(image))
            rows.append({'name': name, 'kind': kind, 'expected': expected,
                         'tolerance': max(8, round(image.width * .03)),
                         'predictions': predictions(proposal)})
    methods = ('v1', 'texture', 'weight', 'v1_texture', 'combined')
    return {'summary': {m: metrics(rows, m) for m in methods},
            'by_kind': {k: {m: metrics([r for r in rows if r['kind'] == k], m) for m in methods}
                        for k in sorted({r['kind'] for r in rows})}, 'cases': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='Local out directory')
    parser.add_argument('manifest', type=Path, help='Reviewed real annotation JSON')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    groups = {}
    real = json.loads(args.manifest.read_text())['cases']
    groups['real_review'] = [(c['text'], args.root / f"commons-wordmark-{c['group']}-v1/png/{c['id']}.png",
                              c['boundary'], c['label']) for c in real if c['label'] != 'ambiguous']
    for name in ('tuned', 'holdout'):
        directory = args.root / f'wordmark-boundary-synthetic-{name}-v2'
        cases = json.loads((directory / 'results.json').read_text())['cases']
        groups[f'synthetic_{name}'] = [(c['id'], directory / 'png' / (c['id'] + '.png'),
                                        c['expected'], c['kind']) for c in cases]
    results = {name: evaluate(cases) for name, cases in groups.items()}
    args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v['summary'] for k, v in results.items()}, indent=2))


if __name__ == '__main__':
    main()
