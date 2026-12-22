# Real design benchmark

The benchmark compares PLATE's smooth preset with plain VTracer on the
Research Force and Lantern fixtures. An optional Wavestead image adds a
transparent wordmark case. The original files remain the source of truth.

Run with the render and development extras installed.

```bash
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python -B scripts/bench_real_design.py
```

To include the owner's Wavestead image and the private FontID index, use

```bash
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python -B scripts/bench_real_design.py \
  --wavestead ${PLATE_WAVESTEAD_ROOT}/assets/wavestead.png \
  --font-python ${PLATE_FONTID_ROOT}/.venv/bin/python3 \
  --font-index out/fontid-adobe-preview \
  --fontid-root ${PLATE_FONTID_ROOT}/font_id
```

Open `out/real-design-benchmark/comparison.html` for source, PLATE and VTracer
renders. The directory also contains SVGs, text crops and `results.json`.
Use `--reuse` to recalculate measurements from saved SVGs after checking changes
to the benchmark. Omit it to rerun the tracing engine.

## Measurements

- Fidelity uses the existing SSIM, edge F1, topology and smoothness metrics at
  a maximum dimension of 1024 pixels.
- Editability reports SVG objects, anchors and live text count. The tracer
  currently produces outlined lettering.
- When the Tesseract CLI is installed, annotated crops are read in single-line
  mode. Character error includes punctuation and ignores case and repeated
  whitespace. This measures the CLI on crops, without running the web editor.
- Text alignment measures foreground overlap and mean symmetric ink distance
  in source coordinates. Thresholding can include nearby artwork.
- Optional FontID inference returns five distinct family candidates from the
  source crops. Wavestead's VAG Rounded is the owner-supplied substitution
  reference. The other cases lack verified original font identities.
- The curved Lantern heading uses the existing hand-annotated polar transform.
  This run does not measure automatic curve detection or interactive text fit.

The Wavestead source and private index are optional local inputs. Their
generated outputs can contain private artwork and font metadata.

## Browser lettering benchmark

After building the site, run from `web/`

```bash
PLATE_TEXT_BENCH_OUTPUT=/tmp/plate-text-results.json node smoke/real-text-benchmark.mjs
```

Set `PLATE_DEMO_BUILD` to use a separate local build and
`PLATE_WAVESTEAD` to point to the optional Wavestead image. Chromium and the
PLATE wheel in the selected build are required. The script records detected
lines, missing annotated lines, chosen families and estimated fit overlap.
It also reports the estimated percentage-point gain from automatic spacing
refinement for the chosen font.
It exercises the actual browser workflow, including local OCR. Font availability
and network access to Google Fonts can affect results. The overlap is a fitting
estimate, and does not establish original font identity or Illustrator fidelity.
Set `PLATE_TEXT_BENCH_CASE=research-force` to run a single case.

Run `node smoke/wordmark-detection.mjs` for the transparent wordmark and
small tracked tagline regressions. Run
`node --import tsx --test smoke/glyph-refine.test.ts` for bounded glyph
refinement tests.

To evaluate a font you already have locally, run

```bash
node smoke/local-font-fit.mjs image.png font.otf "Transcribed text"
```

The font is loaded into the local browser for the test. The script does not
publish or embed it. It evaluates the supplied text against each detected
straight line, so use a single-line image for unambiguous results.

The earlier local private-index browser run found all five annotated lines
after normalizing punctuation. Its estimated overlaps were 83% for Research
Force's heading, 24% for its tagline, 79% and 85% for Lantern, and 94% for
Wavestead. Lantern's estimated spacing gains were 3.4 and 8.6 percentage points.
The Wavestead substitution was VAG Rounded. The separate supplied-font test
scored 94.9% after excluding the adjacent icon. These are local fitting
estimates and may vary with available fonts.

After the tagline follow-up, the complete punctuation was recovered and the
tagline estimate reached 76%. The line remains flagged for review. The final
browser run also found all five lines.

## SVG raster check

For a straight candidate, compare the source with an isolated SVG text render
using a locally installed font. The final argument selects the detected
candidate by index.

```bash
node smoke/render-text-fit.mjs ../samples/fixtures/research_force_logo.jpeg \
  "Helvetica Neue" "INDEPENDENT RESEARCH. ON THE RECORD." 0
```

Set `PLATE_FIT_WEIGHT` to test another weight. This diagnostic uses a
uniform background sampled from the crop corner and is most useful for
flat-colour lettering. SVG image rendering may differ from an installed editor.
The Research Force check measured 67.8% overlap without per-character offsets
and 72.6% with them. The browser fit estimate was 76.7%.

## First baseline

The smooth preset produced the following results on the three local logos.
Anchors are counted from the exported SVG. The source and rendered crops
matched all five annotated transcripts in the Tesseract CLI check.

| Logo | PLATE SSIM | VTracer SSIM | PLATE anchors | VTracer anchors | Text ink IoU |
|---|---:|---:|---:|---:|---:|
| Research Force | .9758 | .9664 | 595 | 2,098 | .921 / .835 |
| Lantern | .9529 | .9572 | 639 | 1,729 | .903 / .936 |
| Wavestead | .9902 | .9646 | 191 | 2,073 | .985 |

The private FontID index ranked VAG Rounded second for the Wavestead crop.
The first candidate was Atyp Kido Variable. This single substitution reference
cannot establish overall font identification accuracy. PLATE's traced SVGs
contained zero live text elements in all three cases.

## Blind review of real font substitutes

The local review tool fits three supplied fonts to an annotated straight line
using PLATE's browser fitter. It creates an offline HTML packet with the source,
fitted original wording and proposed changed wording. Candidate names and
scores appear only in a separate private key. The source and rendered lettering
are included in the packet, so share it only with authorized reviewers.

Create a JSON manifest with paths relative to the manifest or absolute paths.

```json
{
  "cases": [{
    "image": "logo.png",
    "region": [10, 20, 500, 90],
    "text": "Example",
    "rewrite": "Example Studio",
    "candidates": [
      {"name": "Font A", "path": "a.ttf"},
      {"name": "Font B", "path": "b.otf", "weight": "700"},
      {"name": "Font C", "path": "c.ttf", "style": "italic"}
    ]
  }]
}
```

From `web/`, with Chromium installed, run

```sh
node smoke/real-substitution-review.mjs /path/to/manifest.json /tmp/review.html
```

Open the HTML, assign each reviewer an anonymous code and export their votes.
Keep `review.html.private-key.json` away from reviewers until voting ends.
From the repository root, summarize the exports with

```sh
python scripts/score_real_substitution_review.py /tmp/review.html.private-key.json votes-1.jsonl votes-2.jsonl
```

The report compares votes with PLATE's estimated fit and reports pairwise
agreement on the same cases. These are exploratory preferences for the supplied
candidates. Changed text has no verified reference. The tool does not establish
font identity, curved-line quality or Illustrator fidelity. Use independently
chosen real cases and reviewers to evaluate generalization.
