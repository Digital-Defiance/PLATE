# FontID robustness and confidence

The automated benchmark renders two words in each of 200 cataloged font
families. It tests clean, JPEG quality 35, quarter-resolution downsample and
upsample, Gaussian blur, and an 8-degree rotation. Each image is ranked against
the full shipped index twice. In the second ranking the source family is
removed to simulate an unknown font. All styles of that family are excluded.

Families are split deterministically between threshold calibration and test.
The model itself was not retrained on this split and may have seen these
families during training. This is a synthetic retrieval stress test, and
unknowns are simulated by catalog exclusion. It does not measure OCR,
real-logo performance or recognition of fonts unseen during training.
Python preprocessing approximates the browser's resizing.

## Results

The test split contains 95 families and 950 known queries, paired with 950
catalog-excluded queries. At the margin threshold of 0.32820, the system
accepted 206 known queries, 205 correctly, and falsely accepted 22 unknowns.
The threshold was selected on the separate calibration families to limit their
empirical unknown false-accept rate to 5%.

| Signal | Known coverage | Accuracy of accepted known | Unknown false acceptance |
|---|---:|---:|---:|
| Family margin | 21.7% | 99.5% | 2.3% |
| Top cosine score | 7.9% | 2.7% | 7.8% |

The margin is the top score minus the score of the next distinct family.
The raw score threshold performed poorly in this experiment. Without
abstention, known top-one accuracy was 57.9%. Family-cluster bootstrap
95% intervals for the fixed margin threshold were 16.5–27.4% coverage,
98.4–100% accepted-known accuracy and 0.6–4.4% unknown false acceptance.
These intervals condition on the chosen threshold.

| Condition | Known top-one accuracy |
|---|---:|
| Clean | 74.2% |
| JPEG | 74.2% |
| Small | 15.8% |
| Blur | 66.3% |
| Rotation | 58.9% |

PLATE displays an advisory for the leading catalog family. A large margin
is not a probability or a verified font identity. The subsequent
[original-checkpoint holdout pilot](FONTID-LOWRES-PILOT.md) found poor
accepted-match accuracy on a small unseen-family sample. The editor still requires review. The build enables the advisory only
when the model, vector index and metadata hashes match the evaluated files.

## Reproduce

Use a separate environment with Pillow, NumPy, OpenCV, fontTools and
onnxruntime. Point `FONT_ROOT` at a local font collection containing families
in the index.

```sh
OPENBLAS_NUM_THREADS=1 python scripts/bench_fontid_robustness.py \
  --index web/fonts/fontid --fonts "$FONT_ROOT" --count 200 --seed 42 \
  --output out/fontid-robustness-v1.json
```

The report records per-query metrics, the index hashes and family-bootstrap
intervals. No font files or rendered specimens are copied. Use
`--confidence-out /tmp/fontid-confidence.json` to export a candidate
configuration after reviewing the results. Replace the checked-in calibration
only after evaluating the new model and index.

## Small-text preprocessing experiment

The native low-resolution experiment renders two words from each of 120
families, downsamples to 1/2, 1/4 and 1/8 size, and tests PNG and JPEG inputs.
It compares the existing pipeline with 3× cubic interpolation, sharpening and
Otsu binarization. The 65 calibration families select a method by top-one
accuracy. The 55 test families are held out from that selection.

| Method | Test top-one | Test top-five | Top-one change, 95% family interval |
|---|---:|---:|---:|
| Baseline | 26.21% | 36.06% | — |
| Cubic | 26.21% | 36.21% | 0.00 pp [−1.67, +1.67] |
| Sharpen | 25.45% | 35.00% | −0.76 pp [−2.73, +1.06] |
| Binary | 12.27% | 20.15% | −13.94 pp [−17.43, −10.30] |

Cubic was selected on calibration data and showed no top-one gain on test.
No preprocessing change was shipped. At 1/8 size, all methods had zero
top-one accuracy in this sample. The model may have seen these families
during training, and the experiment does not include real logos or OCR.

The editor now warns when detected lettering is below 16 source pixels high.
This is a conservative heuristic, not a calibrated probability. A larger
original image can help when one exists.

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.bench_fontid_small_text \
  --index web/fonts/fontid --fonts "$FONT_ROOT" --count 120 --seed 91 \
  --output out/fontid-small-text-v2.json
```
