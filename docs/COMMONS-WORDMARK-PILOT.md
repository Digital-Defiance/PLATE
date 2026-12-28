# Commons wordmark pilot

The local pilot in `out/commons-wordmark-curated-v1/` contains 51 grayscale
wordmark crops, a manifest and three contact sheets. A broader collection of
82 thumbnails remains in `out/commons-wordmark-thumbnails-v1/`.

The curated set favors single-line Latin lettering. Selection and text labels
were reviewed at contact-sheet scale. Transcriptions remain marked unverified
and may need correction, especially for stylized marks. Some marks contain
custom lettering. They are valid visual substitution targets and do not supply
original font identities.

## Provenance and limitations

The [pinned source manifest](commons-wordmark-pilot-sources.json) records
Commons file pages, thumbnail URLs and hashes, license labels, attribution,
and any reported restrictions. Commons labels on the selected files are
Public domain or CC0. Those labels are not an independent legal determination.
Trademark restrictions may apply, and the collection is intended for local
evaluation. Review individual source pages and applicable rights before
redistribution. The images are standard 960-pixel thumbnails, composited onto
white, converted to grayscale and tightly cropped. Some color contrast or
layout information may be lost.

Original SVG downloads were rate-limited. Standard thumbnails were used in
accordance with the service's suggested alternative. Avoid bulk retries when
Commons rate-limits requests.

## Rebuild

From the repository root, using the project Python environment

```sh
python -m scripts.build_commons_wordmark_pilot \
  docs/commons-wordmark-pilot-sources.json /tmp/plate-wordmarks-rebuilt \
  --source-dir out/commons-wordmark-curated-v1
```

If the local PNGs are unavailable, `--download` retrieves pinned thumbnails
instead. It checks their hashes and pauses between requests. A changed file
or rate limit stops the build. Use a new output directory for each attempt.

The manifest's image paths are relative to the output directory. It includes
proposed text, image dimensions, pixel hashes and source metadata. These can
feed a wordmark-fit benchmark after reviewing the transcriptions. No original
font labels are implied.

## Substitution comparison

The [local summary](../out/commons-wordmark-curated-v1/summary.json) compares
the combined glyph/width shortlist with equal-cost glyph-only retrieval.
The atlas benchmark evaluated 49 of 51 wordmarks. BACARDÍ and Café Du Monde
were omitted because the atlas lacks accented glyphs. Of the 49, 29 used
component widths, 17 used projection alignment and 3 fell back to glyphs.

Chromium ran the editor's standalone text fitter on the three best atlas
candidates per method. Combined won on 11, tied on 30 and lost on 8. Mean
browser-estimated IoU was 0.6922 versus 0.6815, a difference of 0.0106.
This is a small positive signal on this collection, not evidence of original
font identity or a validated improvement in human preference. The atlas
score strips punctuation, and candidates outside the shortlist were not
browser-tested. Transcriptions remain unverified.

The [comparison previews](../out/commons-wordmark-curated-v1/comparisons/)
show source, combined winner and glyph-only winner. They render the selected
font instances with Pillow at independently normalized sizes. They do not
reproduce the browser's per-character spacing or exact fitted placement.
Custom scripts and decorative lettering often remain poor matches.

## Reproduce the comparison

Run from the repository root with the local Google atlas and font checkout.
Use new output paths. The export and preview scripts require fontTools.

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.bench_crop_width_rhythm \
  out/commons-wordmark-curated-v1/fit-input.json "$GOOGLE_ATLAS" \
  out/compact-glyph-space-v1 /tmp/wordmark-fit.json \
  --glyph-top 30 --width-top 60 --align
python -m scripts.export_width_browser_cases /tmp/wordmark-fit.json \
  "$GOOGLE_ATLAS" "$GOOGLE_FONTS" /tmp/wordmark-browser-input
(cd web && node smoke/width-browser-fit.mjs \
  /tmp/wordmark-browser-input/manifest.json /tmp/wordmark-browser.json)
python -m scripts.render_commons_wordmark_comparison \
  /tmp/wordmark-browser-input/manifest.json /tmp/wordmark-browser.json \
  /tmp/wordmark-previews
```

Next, review a blinded sample of wins, losses and ties before integrating
the retrieval change. Include custom lettering and ambiguous transcriptions in
the review so that low-quality matches remain visible.

## Blinded review packet

Open `out/commons-wordmark-curated-v1/wordmark-review.html` locally. Reviewers
choose A, B, tie, neither or skip for each wordmark. They can export votes as
JSONL. Keep `wordmark-review.html.private-key.json` away from reviewers.
The packet contains 49 cases, including identical-candidate controls. Use a
separate browser profile for each reviewer because votes are stored locally.

Summarize exported votes with

```sh
python -m scripts.score_commons_wordmark_review \
  out/commons-wordmark-curated-v1/wordmark-review.html.private-key.json \
  /path/to/plate-wordmark-votes.jsonl
```

The summary separates identical-candidate controls and reports agreement when
multiple reviewers vote on the same cases. Use distinct reviewer identifiers.
No human votes have been collected yet.

To generate a fresh packet from the existing browser results, run from `web/`
with a new output path

```sh
node smoke/commons-wordmark-review.mjs \
  ../out/commons-wordmark-curated-v1/browser-input/manifest.json \
  ../out/commons-wordmark-curated-v1/browser-results.json \
  /tmp/plate-wordmark-review-new.html
```

## Follow-up diagnostics

The two accented cases were retrieved with accent-stripped text while keeping
the original image, then evaluated in Chromium using the original text and
checking font character coverage. [Results](../out/commons-wordmark-curated-v1/accent-browser-results.json)
show a combined score of 0.7627 for BACARDÍ and 0.5353 for Café Du Monde.
This is a workaround for retrieval, not native accented-atlas support.
The [preview](../out/commons-wordmark-curated-v1/accent-comparisons/contact-1.png)
shows the remaining visual differences.

On the ten lowest-scoring combined cases from the original 49, increasing
retrieval limits from 30/60 to 200/400 improved four browser scores, tied five
and lowered one. Mean change was +0.0148. The top three atlas candidates can
change when the pool expands, so the original browser winner should be retained
when testing an expansion. [Expanded results](../out/commons-wordmark-curated-v1/low-fit-expanded-summary.json)

A separate diagnostic restricted nine of those cases to manually chosen Google
Fonts categories. Four improved, four tied and one declined against the
original shortlist, with mean change +0.0146. These categories were assigned
after viewing the marks. This is an optimistic diagnostic, and category
restrictions can exclude useful candidates. [Category results](../out/commons-wordmark-curated-v1/category-summary.json)

The next experiment can retain the baseline and add candidates from a broader
or category-diverse search, then compare browser fit and blinded preference.
Do not infer an automatic style classifier from these manual categories.

## Adaptive fallback experiment

The fallback retains the original browser winner and adds the browser-tested
winners from a 200/400 atlas search when the original score falls below a
threshold. The original search uses 30/60 limits. The score is an estimated
overlap, not a measure of human preference.

| Threshold | Triggered | Improved | Mean gain across 49 | Additional browser faces |
|---|---:|---:|---:|---:|
| 0.40 | 4 | 2 | 0.00027 | 7 |
| 0.50 | 4 | 2 | 0.00027 | 7 |
| 0.55 | 9 | 3 | 0.00208 | 10 |
| 0.60 | 12 | 6 | 0.00364 | 14 |
| 0.65 | 17 | 7 | 0.00378 | 19 |

[Per-case results](../out/commons-wordmark-curated-v1/adaptive-fallback-summary.json)
include the selected key and score. The 0.60 threshold captured most of the
measured gain with fewer expansions than 0.65. It was chosen on this same
pilot and needs validation on new wordmarks. Face counts exclude the much
larger atlas retrieval and raster scoring cost. They do not measure latency.
The best-score selection guarantees nonnegative estimated gains by construction.

Recompute from the saved browser reports with

```sh
python -m scripts.evaluate_adaptive_wordmark_fallback \
  out/commons-wordmark-curated-v1/browser-results.json \
  out/commons-wordmark-curated-v1/low-fit-expanded-browser-results.json \
  out/commons-wordmark-curated-v1/fallback-additional-browser-results.json \
  --output /tmp/plate-adaptive-fallback.json
```

The expanded reports cover every pilot case below 0.65. Higher thresholds
require additional expanded results. Human review remains pending.

## Fresh validation set

The threshold was fixed at 0.60 before collecting the
[validation sources](commons-wordmark-validation-sources.json). From 52 new
Commons thumbnails, 41 mostly single-line Latin wordmarks were selected.
Transcriptions were inspected at contact-sheet scale and remain unverified.
All 41 had browser candidates with character coverage. The same 30/60 baseline
and 200/400 fallback limits were used.

Fifteen of 41 triggered expansion. Five improved, with 24 additional distinct
browser faces. Mean estimated IoU rose from 0.6852 to 0.6958, or +0.0106.
The paired wordmark bootstrap interval was approximately +0.0011 to +0.0257.
LUISS accounted for 62% of the total gain. Excluding it, the mean gain was
+0.0042. The maximum-score rule prevents negative estimated gains by design.

[Validation results](../out/commons-wordmark-validation-v1/adaptive-fallback-summary.json)
and [uncertainty summary](../out/commons-wordmark-validation-v1/uncertainty.json)
are local. The interval describes resampling this small, curated collection.
It does not establish human preference, performance on arbitrary logos, or
latency. The new set was not used to retune the threshold.

To recompute the fixed-threshold summary

```sh
python -m scripts.evaluate_adaptive_wordmark_fallback \
  out/commons-wordmark-validation-v1/browser-results.json \
  out/commons-wordmark-validation-v1/fallback-browser-results.json \
  --thresholds 0.60 --output /tmp/plate-validation-fallback.json
```

The baseline and fallback previews are in
`out/commons-wordmark-validation-v1/baseline-previews/` and
`out/commons-wordmark-validation-v1/fallback-previews/`. They use normalized
Pillow previews and do not reproduce exact browser placement.

## Latency and preference follow-up

[Browser timings](../out/commons-wordmark-validation-v1/browser-latency.json)
measure the editor's `fitFonts` in local Chromium, with three warm runs per
group. Across 41 wordmarks, baseline warm fit p50/p95 was 111.8/295.4 ms.
For 15 triggered cases, incremental warm fit was 45.2/182.7 ms. Extra font
loading p50/p95 was 7.1/72.3 ms. These timings exclude image decoding, Node
file reads, atlas retrieval and editor UI. Each group was timed separately.

The [atlas benchmark timings](../out/commons-wordmark-validation-v1/atlas-latency.json)
were 87.58 seconds for 41 baseline cases and 81.18 seconds for 15 expanded
cases. These are single runs of the research comparator, which also computes
glyph-only results and reads atlas files. They are not production latency.
The search needs profiling or a faster implementation before editor rollout.

Open the [blinded fallback review](../out/commons-wordmark-validation-v1/fallback-review.html)
to compare the baseline and fallback winners on the 15 triggered cases.
The packet includes ten identical-candidate controls. Keep its adjacent private
key away from reviewers and export votes as described above. No human
preferences have been collected. Use the same score script with the new key.

## Quality-first native search

The quality-first experiment searched all 8,655 indexed styles across six
difficult validation wordmarks using HarfBuzz and FreeType. It tried five
tracking settings and bounded width scaling at each indexed axis position.
All font files were located. Forty instance/query combinations failed to
render. The top 30 candidates per wordmark allowed at most two styles per
family. Chromium then fitted those candidates and the previous winners.

| Wordmark | Native finalist | Browser score | Previous best |
|---|---|---:|---:|
| Campagnolo | Sniglet | 0.422 | 0.409 |
| PRAXIS | Sofia | 0.353 | 0.275 |
| SIDI | Genos | 0.374 | 0.369 |
| betaworks | Hepta Slab | 0.420 | 0.361 |
| LUISS | Inria Serif | 0.811 | 0.811 |
| GARNIER | Readex Pro | 0.687 | 0.611 |

The mean browser-score difference was +0.0384 across these six selected cases.
The wider search improved five scores and tied one. This is an in-sample,
selected-case comparison. The source lettering may be custom, and a higher
score can still look less appropriate. The [blinded visual comparison](../out/commons-wordmark-validation-v1/native-review.html)
contains the six pairs. In a preliminary visual inspection, Campagnolo's prior
script looked more plausible despite its lower score. No independent human
votes have been collected.

[Native search](../out/commons-wordmark-validation-v1/native-tracked-results.json)
and [browser results](../out/commons-wordmark-validation-v1/native-browser-results.json)
record the candidates. Continuous axis tuning of selected finalists yielded
one browser-score win, four ties and one loss versus indexed axes. Retain
indexed instances when tuning lowers the score.
[Axis comparison](../out/commons-wordmark-validation-v1/axis-browser-summary.json)

Reproduce the native search and fit its finalists with small browser batches

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.search_native_wordmark_catalog \
  out/commons-wordmark-validation-v1/exhaustive-input.json "$GOOGLE_ATLAS" \
  out/compact-glyph-space-v1 "$GOOGLE_FONTS" /tmp/plate-native-search.json
python -m scripts.run_wordmark_browser_batches \
  out/commons-wordmark-validation-v1/native-browser-input.json \
  /tmp/plate-native-browser.json
```

The saved browser input includes the selected prior winners and native
finalists. Small batches avoid the browser crash seen when loading all
finalists together. The full search is exhaustive over indexed instances and
the tracking grid, not over continuous axes or all browser transforms.

## Full validation collection

The quality-first search was extended to all 41 validation wordmarks using
8,655 indexed styles and five tracking values. There were 232 failed
instance/query renders and no missing font paths. Chromium compared up to
30 diverse native finalists per wordmark with the prior baseline/fallback
winner.

| Metric | Result |
|---|---:|
| Native wins / ties / losses | 32 / 8 / 1 |
| Mean prior browser score | 0.6958 |
| Mean native browser score | 0.7410 |
| Mean gain retaining the prior winner | +0.0454 |
| Paired bootstrap interval for retained gain | +0.0319 to +0.0601 |

[Per-wordmark results](../out/commons-wordmark-validation-v1/native-all-summary.json)
and the [blinded review](../out/commons-wordmark-validation-v1/native-all-review.html)
are available locally. The review key must remain private.

The collection was previously used for fallback validation, so this is an
exploratory comparison. Scores are optimized on the observed word, and
retaining the better score guarantees nonnegative estimated gains. Visual
inspection showed poor matches for custom lettering and multitone marks.
For example, ecopetrol was transcribed in lowercase despite the mixed-case
source, and the fitter can overlap letters on that crop. Review transcriptions
and split multitone or mixed-style runs before treating scores as reliable.
No independent human preference data have been collected.

The full native results are in
`out/commons-wordmark-validation-v1/native-all-results.json` and the browser
finalists in `native-all-browser-results.json`. Rebuild with the commands
above, substituting `fit-input.json` for `exhaustive-input.json` and the
corresponding full browser manifest.

## Mixed-run pilot

Two manually annotated failure cases were tested with native search and the
browser fitter. The source was divided into `eco` / `PeTROL` and
`MOTOROLA` / `XOOM`. The Motorola trademark superscript was excluded from
the comparison. The mixed-case Ecopetrol transcription is a visual estimate.

The raw two-tone image caused the single-run fitter to miss lighter ink.
For a control, both whole and split searches were repeated on a common
grayscale mask with ink below 235. The corrected control results were

| Wordmark | Whole IoU | Split IoU |
|---|---:|---:|
| ecoPeTROL | 0.755 | 0.812 |
| MOTOROLA XOOM | 0.621 | 0.771 |

[Visual comparison](../out/commons-multirun-pilot-v1/final-comparison-sheet.png)
and [control scores](../out/commons-multirun-pilot-v1/normalized/final-comparison/summary.json)
use the corrected transcription. The rendered control previews are monochrome.
The original-color run and its earlier transcription remain in the pilot
directory for inspection.

This is a two-example, manually segmented experiment. Splitting adds independent
fonts and placement parameters, so improved in-sample overlap alone does not
prove that automatic splitting will help. Next evaluate detected boundaries
on fresh mixed-style and uniform wordmarks, including false splits.

The comparison renderer accepts the pilot annotations, browser input and
browser results. Input crop padding is 20 pixels and the full annotation box
starts at the origin.

```sh
cd web
node smoke/compare-wordmark-runs.mjs \
  ../out/commons-multirun-pilot-v1/corrected-annotations.json \
  ../out/commons-multirun-pilot-v1/normalized/final-browser-input.json \
  ../out/commons-multirun-pilot-v1/normalized/final-browser-results.json \
  /tmp/plate-multirun-comparison
```
