# Split-style gate experiment

This experiment asks whether switching fonts improves fit enough over splitting
with one shared face to identify actual style changes. It assumes the boundary
and transcription are known. It does not evaluate the boundary detector.

Each synthetic pair uses the same words in uniform and mixed treatments.
Development uses Lato and IBM Plex Serif as sources. Holdout uses Andika and
Playfair Display. The six candidate faces are distinct from the source fonts.
Chromium fits every candidate to each run, then compares the best shared-face
pair with the best independently selected faces using aggregate ink IoU.
The split locations are supplied by the generator.

The threshold was selected on development balanced accuracy, breaking ties
in favor of fewer false positives and a higher threshold. The held-out set
contains 12 uniform and 12 mixed examples.

| Partition | True positives | False positives | False negatives | True negatives | Balanced accuracy | AUC |
|---|---:|---:|---:|---:|---:|---:|
| Development | 6 | 1 | 6 | 11 | 0.708 | 0.583 |
| Holdout | 5 | 2 | 7 | 10 | 0.625 | 0.813 |

The threshold was 0.02633 IoU gain. Holdout detection was 3/4 weight changes,
2/4 family changes and 0/4 italic changes. The small sample and synthetic
rendering limit interpretation. The threshold is unsuitable for automatic
splitting. The AUC suggests some ranking signal, but does not establish a
reliable operating point. Do not retune on this holdout and call it independent.

Reproduce with local Google Fonts and Chromium installed

```sh
python -m scripts.make_style_gate_cases "$GOOGLE_FONTS" /tmp/plate-style-gate
cd web
node smoke/style-gate-benchmark.mjs /tmp/plate-style-gate/manifest.json /tmp/plate-style-gate/browser-results.json
cd ..
python -m scripts.score_style_gate /tmp/plate-style-gate/browser-results.json /tmp/plate-style-gate/gate-results.json
```

[Per-case browser scores](../out/style-gate-v1/browser-results.json) and
[gate results](../out/style-gate-v1/gate-results.json) are local. Editor
behavior remains unchanged. Independent real-logo annotations are still needed.
