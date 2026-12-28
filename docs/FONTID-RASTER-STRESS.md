# Real-logo raster stress test

The browser benchmark exercises the curved Lantern heading, straight Voting Library
line and Research Force tagline. It compares clean inputs with JPEG quality 35
and half- and quarter-resolution inputs upsampled to the original dimensions.
Coordinates stay fixed, allowing each output to be scored against the same
clean source mask.

## Method

The built PLATE editor selects the annotated region, runs local OCR and fits
a suggested font. If OCR returns no text, the benchmark can supply the
transcription using `PLATE_REAL_MANUAL_FALLBACK`. Incorrect readings are also
corrected before the final fit. OCR results are recorded before correction.
The SVG text is rendered in Chromium at source-pixel resolution. Intersection
over union (IoU) compares its ink to the clean fixture's approximate,
colour/geometry-based source mask. The curved case uses an annotated region.
Font identity and automatic curve discovery are outside this measurement.

This is a small, controlled stress test. The downsampled images are enlarged
before upload, so it measures loss of detail at fixed coordinates rather than
native small-image behavior. JPEG quality is an additional recompression of
the original JPEG. The clean masks and transcriptions are fixture-specific.
The browser needs the built site, its PLATE wheel and the pinned Pyodide
runtime. Results can vary with fonts and browser versions.

## Reproduce

Build the web site and place the current PLATE wheel in `web/dist` following the
web build instructions. From the repository root, generate a new input directory.

```sh
python -m scripts.make_real_logo_variants /tmp/plate-real-variants-new
```

Then run each variant from `web` with a local Google Fonts checkout. Use new
output directories.

```sh
cd web
for variant in clean jpeg35 half quarter; do
  GOOGLE_FONTS=/path/to/google-fonts \
  PLATE_REAL_VARIANT_DIR=/tmp/plate-real-variants-new/$variant \
  PLATE_REAL_CASES=lantern-heading,lantern-line,research-force-tagline \
  PLATE_REAL_MANUAL_FALLBACK=1 \
  node smoke/real-logo-workflow.mjs ../out/raster-new-$variant
done
cd ..
for variant in clean jpeg35 half quarter; do
  python -m scripts.score_real_logo_workflow out/raster-new-$variant
done
python -m scripts.summarize_real_logo_variants --out out/raster-new-review \
  out/raster-new-{clean,jpeg35,half,quarter}
```

Keep the generated files local when the source artwork or fonts are private.

## Results

| Line | Clean IoU | JPEG 35 | Half | Quarter |
| --- | ---: | ---: | ---: | ---: |
| Lantern heading | 0.789 | 0.795 | 0.767 | 0.799 |
| Voting Library | 0.735 | 0.694 | 0.718 | 0.753 |
| Research Force tagline | 0.722 | 0.494 | timeout | timeout |

All three clean and JPEG readings were exact. Both Lantern readings were
exact at half and quarter resolution. Research Force never reached OCR at
those resolutions within the 90-second browser conversion wait, including
a retry. Missing readings are unmeasured, not OCR errors. JPEG changed the
selected tagline font from Arial to Fragment Mono and reduced the fitted IoU.
These small samples do not establish that lower resolution improves fit.

The browser runs used the existing built wheel. The [local review](../out/real-raster-review-v1/review.html)
shows the source, clean reference, text and overlay for completed cases.
Initial half/quarter runs also timed out. The readiness guard now waits for
the app to mount and retries failed initialization.

## Tracing performance follow-up

A native trace of the half-resolution Research Force variant spent time in
gradient band coordinate extraction and later in shape completion. The
gradient step now extracts coordinates within each cropped mask, preserving
the same canvas coordinates and clipping. A 300-band microbenchmark on a
1207 × 1170 canvas measured 0.816 s before and 0.002 s after, with zero
difference in the resulting values. This is an isolated step measurement.
Native tracing still exceeded 90 seconds for both degraded variants after
the change. The remaining completion work needs separate profiling.

All 16 SVGs produced by `plate bench samples` were byte-identical before and
after the change. Representative rendered SVGs were visually inspected.

## Weak font-search fallback

The manual font search now compares installed common faces when its initial
fit is weak. The same fallback also runs for automatically prepared lines
when straight-line detection has no result.

On the Research Force tagline, the browser selected Helvetica Neue.
Clean IoU rose from 0.722 to 0.786 and JPEG-35 IoU rose from 0.494 to
0.786. The clean and JPEG Lantern heading and line scores were unchanged.
The font identity is unverified. Results depend on locally installed fonts.
The browser comparison used the existing PLATE wheel and the rebuilt web
shell. See the [local before/after review](../out/font-fallback-review/review.html).

## Grayscale OCR fallback

For straight selections, the editor now tries native grayscale when the
initial binary reading is empty or has confidence below 85. It uses the
alternative only when it has text, confidence at least 65 and an improvement
of at least five points. Curved readings and the manual alternate-reading
action retain their previous behavior. Confidence is a heuristic and users
should still review the text.

A Chromium harness uses the actual crop and OCR code with separate workers.
Across three straight lines and four raster conditions, 11 of 12 readings
were exact both before and after selection. On the quarter-resolution Research
Force tagline, grayscale corrected one letter, but the periods were still
missing. Character errors across those 12 readings fell from 3 to 2.

On the existing 288-query synthetic test split, exact readings rose from 144
to 175 and character errors fell from 778 to 614. The rule was examined on
calibration data and the small real sample. These synthetic families may
overlap model development data. The result does not establish general OCR
accuracy or confidence calibration.

The [browser readings](../out/real-raster-ocr-browser.jsonl) include both
passes. Reproduce after building the web assets and generating the variants.

```sh
cd web
node smoke/real-raster-ocr.mjs /tmp/plate-real-variants-new /tmp/plate-ocr-new.jsonl
cd ..
python -m scripts.bench_real_raster_ocr select out/fontid-ocr-preprocessing-output.jsonl
```

A full browser trace of the half-resolution Research Force tagline read the
text correctly and fitted Helvetica Neue at 0.774 IoU against the clean mask.
The trace was slow. See its [local review](../out/real-raster-half-current/review.html).
