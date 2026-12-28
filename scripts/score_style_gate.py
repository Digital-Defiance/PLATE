"""Calibrate a split-style gain threshold on development pairs only."""
import argparse
import json
from pathlib import Path


def confusion(rows, threshold):
    tp = sum(r['label'] == 'mixed' and r['gain'] >= threshold for r in rows)
    fp = sum(r['label'] == 'uniform' and r['gain'] >= threshold for r in rows)
    positives = sum(r['label'] == 'mixed' for r in rows)
    negatives = len(rows) - positives
    fn, tn = positives-tp, negatives-fp
    return {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn,
            'balanced_accuracy': .5 * (tp/max(1, positives) + tn/max(1, negatives))}


def calibrate(rows):
    if {r['label'] for r in rows} != {'uniform', 'mixed'}:
        raise ValueError('Calibration requires both labels')
    values = sorted({r['gain'] for r in rows})
    thresholds = [*values, values[-1] + 1e-9]
    return max(thresholds, key=lambda t: (confusion(rows, t)['balanced_accuracy'],
                                         -confusion(rows, t)['fp'], t))


def auc(rows):
    positive = [r['gain'] for r in rows if r['label'] == 'mixed']
    negative = [r['gain'] for r in rows if r['label'] == 'uniform']
    if not positive or not negative:
        return None
    return sum((a > b) + .5 * (a == b) for a in positive for b in negative) / (len(positive)*len(negative))


def evaluate(rows):
    development = [r for r in rows if r['partition'] == 'development']
    threshold = calibrate(development)
    result = {'threshold': threshold, 'rule': 'separate IoU minus best shared-face IoU >= threshold'}
    for partition in ('development', 'holdout'):
        subset = [r for r in rows if r['partition'] == partition]
        result[partition] = {**confusion(subset, threshold), 'auc': auc(subset),
                             'by_change': {kind: confusion([r for r in subset if r['change'] == kind], threshold)
                                           for kind in sorted({r['change'] for r in subset})}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = evaluate(json.loads(args.results.read_text())['cases'])
    args.output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
