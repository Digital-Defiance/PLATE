"""Evaluate intrinsic run differences on the paired synthetic style corpus."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.optimize import minimize
from scipy.special import expit

from scripts.glyph_style_evidence import describe, difference
from scripts.score_style_gate import auc, calibrate, confusion

FEATURES = ('stroke', 'contrast', 'slant', 'density')


def fit_logistic(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    center, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > 1e-8, scale, 1.)
    z = (x-center) / scale

    def objective(w):
        logits = z @ w[1:] + w[0]
        loss = np.logaddexp(0, logits).sum() - y @ logits + .5 * (w[1:] @ w[1:])
        residual = expit(logits) - y
        gradient = np.r_[residual.sum(), z.T @ residual + w[1:]]
        return loss, gradient

    result = minimize(objective, np.zeros(z.shape[1]+1), jac=True, method='BFGS')
    return {'center': center.tolist(), 'scale': scale.tolist(), 'weights': result.x.tolist()}


def predict(model, x):
    z = (np.asarray(x) - model['center']) / model['scale']
    weights = np.asarray(model['weights'])
    return expit(z @ weights[1:] + weights[0])


def extract(manifest, browser):
    browser = {r['id']: r for r in browser['cases']}
    rows = []
    for row in manifest['cases']:
        with Image.open(row['image']) as image:
            left = describe(np.asarray(image.crop((0, 0, row['boundary'], image.height)).convert('L')))
            right = describe(np.asarray(image.crop((row['boundary'], 0, image.width, image.height)).convert('L')))
        diff = difference(left, right)
        if diff is None:
            raise ValueError(f"Missing glyph evidence for {row['id']}")
        rows.append({'id': row['id'], 'partition': row['partition'], 'label': row['label'],
                     'change': row['change'], 'gain': browser[row['id']]['gain'],
                     'difference': diff, 'contrast_valid': [left['contrast_valid'], right['contrast_valid']]})
    return rows


def evaluate(rows):
    dev = [r for r in rows if r['partition'] == 'development']
    labels = [r['label'] == 'mixed' for r in dev]
    threshold = calibrate(dev)
    models = {}
    for name, combined in [('intrinsic', False), ('combined', True)]:
        x = [r['difference'] + ([r['gain']] if combined else []) for r in dev]
        models[name] = fit_logistic(x, labels)
    result = {'gain_threshold': threshold, 'features': list(FEATURES), 'models': models}
    for name, model in models.items():
        x = [r['difference'] + ([r['gain']] if name == 'combined' else []) for r in rows]
        for row, probability in zip(rows, predict(model, x), strict=True):
            row[name] = float(probability)
    for partition in ('development', 'holdout'):
        subset = [r for r in rows if r['partition'] == partition]
        result[partition] = {}
        for method in ('gain', 'intrinsic', 'combined'):
            scored = [{**r, 'gain': r[method]} for r in subset]
            cutoff = threshold if method == 'gain' else .5
            result[partition][method] = {**confusion(scored, cutoff), 'auc': auc(scored),
                'by_change': {k: confusion([r for r in scored if r['change'] == k], cutoff)
                              for k in sorted({r['change'] for r in scored})}}
    return {**result, 'cases': rows}


def real_pilot(annotations, labels, model):
    by_text = {row['text']: row['label'] for row in labels['cases']}
    rows = []
    for case in annotations:
        with Image.open(case['source']) as image:
            runs = [describe(np.asarray(image.crop(tuple(part['box'])).convert('L')))
                    for part in case['parts']]
        diff = difference(*runs)
        if diff is None:
            continue
        rows.append({'text': case['text'], 'review_label': by_text[case['text']],
                     'difference': diff, 'probability': float(predict(model, [diff])[0])})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('manifest', 'browser', 'output'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--real-annotations', type=Path)
    parser.add_argument('--real-labels', type=Path)
    args = parser.parse_args()
    rows = extract(json.loads(args.manifest.read_text()), json.loads(args.browser.read_text()))
    result = evaluate(rows)
    if bool(args.real_annotations) != bool(args.real_labels):
        parser.error('Supply both real annotations and real labels')
    if args.real_annotations:
        result['real_pilot'] = real_pilot(json.loads(args.real_annotations.read_text()),
                                         json.loads(args.real_labels.read_text()), result['models']['intrinsic'])
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ('development', 'holdout')}, indent=2))

if __name__ == '__main__':
    main()
