# Font matching with OCR errors and missing fonts

This experiment tests how a wrong transcription affects the word-template
reranker. The image is held fixed. Only the text supplied to the template
renderer changes. It also simulates a missing font by removing the query's
entire family from the catalog.

The test uses 24 families, two words per family across three ink heights and
two encodings, for 288 queries per text condition. The transcriptions of the
two words are listed in the script. The original encoder searches the shipped
index plus prototypes for the 48 source families. The reranker examines the top
20 families with locally available font files. The same families were used in
earlier exploratory experiments.

| Transcription | FontID top-one | Reranked top-one | Reranked top-five |
|---|---:|---:|---:|
| Correct | 20.8% | 45.5% | 58.7% |
| One substitution | 20.8% | 43.4% | 57.6% |
| One deletion | 20.8% | 22.9% | 47.6% |

Relative to correct text, a substitution changed top-one by −2.1 percentage
points (95% family bootstrap −4.9 to 0.0). A deletion changed it by −22.6
points (−31.3 to −14.2).

A margin threshold calibrated on correct text for at most 5% missing-family
false acceptance yielded 7.3% on the correct-text test set. Known coverage was
35.4% and accepted-known accuracy was 90.2%. On deletion queries, coverage
fell to 2.4%. These rates are conditional on a synthetic catalog and do not
certify confidence in the browser fitter.

## Decision

Keep font suggestions advisory. The editor asks users to check for missing
letters and offers a spelling hint when ink overlap is low. Verify the
transcription before comparing fonts. No automatic correction or confidence
threshold was deployed.

## Reproduce

Use the separate FontID environment and the verified manifest from
[the independent evaluation](FONTID-INDEPENDENT-EVALUATION.md).

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.bench_fontid_ocr_errors \
  --index web/fonts/fontid --font-root "$GOOGLE_FONTS/ofl" \
  --manifest out/fontid-independent-v1/manifest.json \
  --output out/fontid-ocr-errors-new.json
```

The JSON contains per-query rows, calibration and test metrics for raw score
and margin, and family-bootstrap intervals. Calibration is reported for clean
text and a mixture of text modes. No OCR engine is run in this experiment.

## Cross-check experiments

A projection-count warning was tested against the same family split. At an
excess of one estimated glyph, it warned on 51.7% of deletions and 7.3% of
correct test transcriptions. No tested threshold met the 5% calibration
false-warning target. Touching letters caused the Wavestead crop to be counted
as six glyphs against nine annotated characters. No count warning was shipped.

The local Tesseract.js English model was also run with single-line (PSM 7) and
raw-line (PSM 13) modes on 576 synthetic crops. On 288 test queries, single-line
exact transcription was 53.5% and raw-line was 40.6%. Selecting the higher
confidence yielded 56.3% on test, with a higher deletion rate, and the
calibration split selected single-line by character error rate. No automatic
switch was adopted.

The editor's **Try another reading** action now offers the raw-line result
when it differs. The current text stays in place until the user chooses the
alternative. This is an optional second opinion.

To reproduce the cross-check, prepare the verified manifest as described in
[the independent evaluation](FONTID-INDEPENDENT-EVALUATION.md).

```sh
python -m scripts.bench_fontid_ocr_crosscheck prepare \
  --manifest out/fontid-independent-v1/manifest.json \
  --font-root "$GOOGLE_FONTS/ofl" --output out/crosscheck-input.jsonl
(cd web && node smoke/font-ocr-crosscheck.mjs ../out/crosscheck-input.jsonl ../out/crosscheck-output.jsonl)
python -m scripts.bench_fontid_ocr_crosscheck score out/crosscheck-output.jsonl --output out/crosscheck-summary.json
```

Run `python -m scripts.bench_fontid_missing_letters --help` for the count
experiment. All images and reports remain local.

## Native grayscale experiment

Compared six crop treatments with local Tesseract.js on 576 synthetic crops
from 48 verified Google Fonts families, split equally by family. Native
grayscale won on calibration character error rate. On the 288 test crops its
character error rate was 34.6%, compared with 45.0% for the enlarged binary
control. The paired family-bootstrap difference was −10.4 percentage points
(95% interval −21.2 to −0.2). Exact readings were 52.4% and 50.0% respectively,
with substantial uncertainty. All six methods read the five annotated real
crops correctly, so those examples do not establish a real-logo improvement.

For straight selections, **Try another reading** now uses native grayscale.
The initial reading stays binary and changes only when the user accepts an
alternative. Curved selections retain the raw-line alternative. The browser
also masks neighboring artwork, which the synthetic experiment approximates.

```sh
python -m scripts.bench_fontid_ocr_preprocessing prepare \
  --manifest out/fontid-independent-v1/manifest.json \
  --font-root "$GOOGLE_FONTS/ofl" --output out/ocr-prep-input.jsonl
(cd web && node smoke/font-ocr-preprocessing.mjs ../out/ocr-prep-input.jsonl ../out/ocr-prep-output.jsonl)
python -m scripts.bench_fontid_ocr_preprocessing score out/ocr-prep-output.jsonl --output out/ocr-prep-summary.json
```
