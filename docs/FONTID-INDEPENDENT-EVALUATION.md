# Independent FontID low-resolution evaluation

The two local fine-tuning pilots were compared against the shipped encoder on
48 Google Fonts OFL families absent from the original checkpoint's class
inventory, the shipped index and both pilot reports. The available local
snapshot did not provide the requested 200–500 suitable independent families.
The files were checked against Git blob hashes in the Google Fonts upstream
OFL tree `eb231e7408fd8a974e453cd33b4cc44eb4abb78c`. Faces that could not render
the test words were excluded. Some families are related variants, which limits
how independent the results are.

A fixed family split used 24 families for threshold calibration and 24 for
testing. Four query words per family were rendered under six conditions. The
new gallery used four different words per family embedded by the original
encoder. All models searched the same gallery plus the shipped index. Unknown
queries simulated a missing family by removing all its styles from retrieval.
This measures synthetic word retrieval, including related distractors, and
does not measure OCR or real-logo accuracy.

| Test top-one | Original | Pilot 1 | Pilot 2 |
|---|---:|---:|---:|
| Clean | 86.5% | 82.3% | 84.4% |
| Small | 57.3% | 57.3% | 56.2% |
| Tiny | 2.1% | 2.1% | 2.1% |
| JPEG | 51.0% | 54.2% | 53.1% |
| Blur | 51.0% | 51.0% | 52.1% |
| Rotation | 74.0% | 65.6% | 69.8% |
| Overall | 53.6% | 52.1% | 53.0% |
| Overall top-five | 77.4% | 77.3% | 78.1% |

Pilot 1 changed overall top-one by −1.6 percentage points (95% family
bootstrap −5.2 to +1.7); pilot 2 changed it by −0.7 points (−3.8 to +2.1).
Pilot 2's clean change was −2.1 points (−5.2 to 0.0). Its JPEG improvement
was +2.1 points (−4.2 to +9.4). Both pilots lost rotation accuracy.

At thresholds selected for at most 5% false acceptance on calibration,
test unknown false acceptance was 7.5%, 7.1% and 7.1% for the original,
pilot 1 and pilot 2. Known-query coverage was 7.8%, 7.6% and 7.3%.
The margin remains an advisory ranking signal.

## Decision

Keep the shipped encoder. Neither pilot shows a reliable overall benefit on
this small independent set. Prioritize better handling of tiny text and
rotation, and collect verified real-logo word labels before another release
decision. Related-family leakage and the original-encoder gallery can affect
these measurements.

## Reproduce

Use the separate FontID environment with PyTorch, timm, ONNX Runtime,
fontTools, NumPy, Pillow and OpenCV. Supply the original checkpoint and its
source index, a local Google Fonts OFL directory, and the complete GitHub
Trees API JSON for the upstream OFL tree at the SHA above (recursive=1).

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.evaluate_fontid_independent \\
  --checkpoint "$FONT_CHECKPOINT" --training-index "$TRAINING_CSV" \\
  --index web/fonts/fontid --font-root "$GOOGLE_FONTS/ofl" \\
  --upstream-tree "$OFL_TREE_JSON" \\
  --exclude-report out/fontid-lowres-pilot-v1/results.json \\
  --exclude-report out/fontid-lowres-pilot-v2/results.json \\
  --pilot out/fontid-lowres-pilot-v1/pilot.pt \\
  --pilot out/fontid-lowres-pilot-v2/pilot.pt \\
  --out out/fontid-independent-new --device mps
```

The output directory must be new. It contains the verified file manifest,
per-query results, summary and paired bootstrap deltas. No font binaries or
models are published by this script.
