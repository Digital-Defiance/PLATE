"""Score frozen single-reviewer wordmark annotations against the detector."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image

from scripts.detect_wordmark_runs import detect


def summarize(rows):
    split = [r for r in rows if r['label'] == 'split']
    uniform = [r for r in rows if r['label'] == 'uniform']
    correct = sum(r['detected'] is not None and abs(r['detected'] - r['boundary']) <= r['tolerance']
                  for r in split)
    proposed = sum(r['detected'] is not None for r in split)
    false = sum(r['detected'] is not None for r in uniform)
    return {'split': len(split), 'correct': correct, 'wrong_location': proposed - correct,
            'missed': len(split) - proposed, 'uniform': len(uniform), 'false_splits': false,
            'ambiguous': sum(r['label'] == 'ambiguous' for r in rows),
            'recall': correct / len(split) if split else None,
            'false_split_rate': false / len(uniform) if uniform else None}


def evaluate(manifest, root):
    rows = []
    for case in manifest['cases']:
        if case['group'] not in ('curated', 'validation') or not (len(case['id']) == 3 and case['id'].isdigit()):
            raise ValueError('Invalid image identifier')
        if case['label'] not in ('split', 'uniform', 'ambiguous'):
            raise ValueError('Invalid label')
        path = root / f"commons-wordmark-{case['group']}-v1" / 'png' / (case['id'] + '.png')
        with Image.open(path) as source:
            image = source.convert('L')
            if hashlib.sha256(image.tobytes()).hexdigest() != case['pixel_sha256']:
                raise ValueError(f'Image hash mismatch: {path}')
            detected = detect(np.asarray(image))['boundary']
            rows.append({**case, 'detected': detected, 'tolerance': max(8, round(image.width * .03))})
    return {'summary': summarize(rows), 'cases': rows}


def review_html(rows, root, destination):
    """Build a local, inspectable page with reference and detected boundaries."""
    cards = []
    for row in rows:
        path = root / f"commons-wordmark-{row['group']}-v1" / 'png' / (row['id'] + '.png')
        src = quote(os.path.relpath(path.resolve(), destination.parent.resolve()))
        with Image.open(path) as image:
            width = image.width
        markers = ''
        for key, css in [('boundary', 'reference'), ('detected', 'detected')]:
            if row[key] is not None:
                markers += f'<i class="{css}" style="left:{100 * row[key] / width:.3f}%"></i>'
        title = html.escape(f"{row['group']} {row['id']} · {row['text']}")
        note = html.escape(row.get('note', ''))
        cards.append(f'<article><b>{title}</b> · {row["label"]}<div class="picture">'
                     f'<img src="{src}" alt="">{markers}</div><small>{note}</small></article>')
    return '''<!doctype html><meta charset="utf-8"><title>Wordmark boundary review</title>
<style>body{font:16px system-ui;margin:2rem;background:#eee}main{display:grid;
grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}article{background:white;
padding:12px;min-width:0}.picture{position:relative;width:fit-content;max-width:100%;margin:12px 0}
img{display:block;max-width:100%;height:auto}i{position:absolute;top:0;bottom:0;border-left:2px solid}
.reference{border-color:#16803b}.detected{border-color:#d22}</style>
<h1>Wordmark boundary review</h1><p>Green marks the reviewed boundary. Red marks the detector suggestion.
Labels are exploratory and can be challenged.</p><main>''' + ''.join(cards) + '</main>'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--review-html', type=Path)
    args = parser.parse_args()
    result = evaluate(json.loads(args.manifest.read_text()), args.root)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    if args.review_html:
        args.review_html.write_text(review_html(result['cases'], args.root, args.review_html))
    print(json.dumps(result['summary'], indent=2))


if __name__ == '__main__':
    main()
