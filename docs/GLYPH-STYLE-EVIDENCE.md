# Intrinsic glyph-style evidence

The experiment measures median distance-transform stroke width, approximate
horizontal/vertical stroke contrast, vertical-edge slant and ink density on
each run. Missing contrast measurements contribute no contrast difference.
These statistics depend on the letters present and can confuse texture with
weight. They are not font identity measurements.

A regularized logistic model was fitted on the 24 development examples from
the [style-gate corpus](WORDMARK-STYLE-GATE.md). The held-out sources contain
12 uniform and 12 mixed examples. The same corpus was examined in the earlier
gain experiment, so this is exploratory evidence. Boundaries and text are known.

| Method | Holdout true positives | False positives | Balanced accuracy | AUC |
|---|---:|---:|---:|---:|
| Fit gain | 5/12 | 2/12 | 0.625 | 0.813 |
| Intrinsic features | 9/12 | 3/12 | 0.750 | 0.847 |
| Features and gain | 10/12 | 3/12 | 0.792 | 0.889 |

The intrinsic model also assigned Mercedes Benz a 0.623 mixed probability,
despite its uniform review label. The three real pilot cases are insufficient
to estimate accuracy. No model should automatically split editor text yet.

Reproduce after generating the [style-gate corpus](WORDMARK-STYLE-GATE.md)

```sh
python -m scripts.bench_intrinsic_style \
  out/style-gate-v1/manifest.json out/style-gate-v1/browser-results.json \
  /tmp/intrinsic-results.json \
  --real-annotations out/wordmark-split-fit-v2/annotations.json \
  --real-labels docs/wordmark-boundary-review-v1.json
```

[Full results and model coefficients](../out/style-gate-v1/intrinsic-results.json)
include per-case features and real pilot scores. The model uses fixed L2
regularization and development-only scaling. A fresh independently labeled
real set is needed to evaluate usefulness and choose an operating point.
