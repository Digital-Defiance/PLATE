# Adaptive retrieval experiment

The policy scores 50 glyph neighbors first. It expands to 200, then 500,
then the full catalog if the best text fit is weak or the gap to the
next distinct family is small. The search scores each style once.

## Synthetic atlas results

Thresholds were selected on 24 development families to minimize the mean
number of styles scored while retaining at least 95% of exhaustive top
matches. The selected thresholds were a text IoU of 0.4 and a family
margin of 0.03. Development and test source families were disjoint.
All styles belonging to those families were excluded from candidates.

The held out set contains 32 families and 8,399 eligible styles.

| Search | Best style retained | Top three family recall | Mean styles scored | Rewrite IoU |
| --- | ---: | ---: | ---: | ---: |
| 50 | 65.6% | 52.1% | 50 | 0.6045 |
| 200 | 87.5% | 68.8% | 200 | 0.6122 |
| 500 | 90.6% | 81.2% | 500 | 0.6113 |
| Adaptive | 90.6% | 79.2% | 4,746 | 0.6047 |
| Exhaustive | 100% | 100% | 8,399 | 0.6063 |

The adaptive policy used much more work than the fixed shortlist of 500
and retained the same number of top matches. Its rewrite difference from
exhaustive scoring was −0.0016 with a paired interval of
[−0.0128, 0.0105]. The sample is small and uses approximate atlas spacing.
Top one recall drove calibration, so the policy may miss other useful
families. Fixed 500 is the stronger starting point for further evaluation.

## Reproduction

```sh
python -m scripts.bench_adaptive_retrieval /Volumes/Code/plate-fontid/fontid_data/atlas out/compact-glyph-space-v1 out/adaptive-new
python -m scripts.adaptive_retrieval out/fontid-full-styles-1/atlases/atlas "Skippy Sharp" out/compact-glyph-space-v1 /Volumes/Code/plate-fontid/fontid_data/atlas "Skippy Sharp" out/adaptive-retrieval-v1/policy.json
```

The local report and policy are in `out/adaptive-retrieval-v1`.
The policy uses original text scores and family margins. Rewritten text is
used only to measure the outcome. The editor retains its existing ranking.

## Real wordmark pilot

Four annotated crops could be evaluated. The fifth contains punctuation absent
from the current glyph index. The pilot uses text-conditioned glyph retrieval,
then scores atlas compositions with bounded width scaling and a tracking grid.
The synthetic policy was applied unchanged. This is a search comparison against
exhaustive atlas scoring, with no ground truth for the original font or rewrite.

| Search | Exhaustive top style retained | Styles scored per crop |
| --- | ---: | --- |
| 50 / 200 / 500 | 2/4 each | 50 / 200 / 500 |
| Adaptive | 3/4 | 500, 8,645, 8,645, 8,653 |

The adaptive policy missed the exhaustive winner for RESEARCH FORCE and
expanded to nearly the full catalog for the other three crops. Four examples
cannot establish a production advantage. The comparison sheet shows the source
and three distinct candidate families per crop. The resolved report includes
local font paths and axis coordinates where available. License files were not
present alongside the sampled local font files, so verify licensing before
redistribution. Continuous axis fitting was not evaluated in this pilot.

Local outputs are [the resolved report](../out/adaptive-real-wordmarks-resolved-v1.json)
and [the comparison sheet](../out/adaptive-real-comparison-v1.png).

## Crop-specific width-rhythm follow-up

The fixed glyph shortlist missed the best Research Force crop fit. Its best
style, DM Mono Medium, ranked 4,216th by coarse glyph composition. A
source-font label is not needed to evaluate this: the target is the raster
crop, and candidates are compared with its measured visual fit.

For three crops whose letters segmented cleanly, a second retrieval signal
compared each observed glyph ink width, normalized by the crop's median letter
height, with the candidate atlas's per-glyph ink widths. The two lists were
combined: the top 500 coarse glyph matches plus the top 2,500 width-rhythm
matches. Candidate atlases were then composed at three nearby tracking values
and scored against the crop with the existing fit metric.

| Crop | Glyph-only top-500 best fit | Combined shortlist best fit | Exhaustive best fit | Styles scored |
| --- | ---: | ---: | ---: | ---: |
| RESEARCH FORCE | 0.5339 | 0.5938 (DM Mono Medium) | 0.5938 | 2,825 |
| LANTERN | 0.7375 | 0.7449 (Markazi Text Bold) | 0.7449 | 2,638 |
| VOTING LIBRARY | 0.7473 | 0.7473 (Pridi SemiBold) | 0.7473 | 2,919 |

The combined shortlist retained the exhaustive top fit on all three crops,
scoring about 2,600–2,900 styles rather than 8,600. Exact atlas scoring took
about 13–16 seconds per crop on this local run. This is a small pilot on clean,
segmentable lettering; it does not cover punctuation, touching letters, script
lettering or browser latency. It supports testing width rhythm as a retrieval
feature, but does not establish a general speed or quality gain.

The reusable benchmark is `scripts/bench_crop_width_rhythm.py`. It reports
glyph-only and combined top-three fits. Crops with unreliable segmentation use
glyph retrieval alone. For punctuation, the candidate transcription drops
marks absent from the glyph index while the target retains their ink. The
resulting fit is approximate. Other unsupported characters are omitted.

The benchmark can apply JPEG compression, blur and reduced resolution to the
grayscale crop before extracting ink. Each selected style is also fitted to
the clean crop to measure how the selection changes under stress.

```sh
PYTHONPATH=/path/to/PLATE python -m scripts.bench_crop_width_rhythm \
  out/fontid-real-wordmarks-v1/review-input-v2/manifest.json \
  /path/to/fontid_data/atlas out/compact-glyph-space-v1 \
  out/crop-width-rhythm-stress.json --conditions clean jpeg35 half quarter blur
```

## Raster stress follow-up

The [stress report](../out/crop-width-rhythm-stress-v2.json) covers five crops
under five conditions. The width signal was available for three crops in each
condition. The tagline used glyph fallback because of punctuation, and
Wavestead used it because nine letters produced eight components.

The table shows the mean change in clean-crop fit for the selected style,
with tracking refitted to the clean crop. Each row includes the two fallback
crops, which have zero change by construction.

| Input condition | Mean fit change | Wins / ties / losses |
| --- | ---: | ---: |
| Clean | +0.0135 | 2 / 3 / 0 |
| JPEG quality 35 | +0.0240 | 2 / 3 / 0 |
| Half resolution | +0.0132 | 2 / 3 / 0 |
| Quarter resolution | +0.0132 | 2 / 3 / 0 |
| Blur | +0.0136 | 2 / 3 / 0 |

These stresses use grayscale crops before thresholding. The sample contains
only three usable width measurements per condition, and a matching component
count can still conceal segmentation errors. The punctuation fallback removes
marks from the candidate, which limits its fit. These results support a larger
evaluation of the retrieval feature. They do not establish editor performance.

## Projection alignment experiment

The optional `--align` flag attempts to align the crop's ink projection to the
transcription when connected components cannot be matched to letters. Dynamic
programming uses typical indexed letter widths, space and punctuation widths,
and a penalty for cutting through ink. The experiment rejects alignments whose
average cost exceeds 0.65. Punctuation participates in alignment but remains
absent from candidate rendering. The threshold and width priors are provisional.

The [aligned stress report](../out/crop-width-rhythm-aligned-v3.json) includes
25 crop and condition pairs. Alignment accepted the tagline and Wavestead in
all five conditions. Their selected styles had the same clean-crop fit as the
glyph fallback. Across all 25 pairs, the clean-reference fit was unchanged
from the previous combined benchmark. The experiment expands coverage but
shows no measured selection gain on these crops.

```sh
PYTHONPATH=/path/to/PLATE python -m scripts.bench_crop_width_rhythm \
  out/fontid-real-wordmarks-v1/review-input-v2/manifest.json \
  /path/to/fontid_data/atlas out/compact-glyph-space-v1 \
  out/crop-width-rhythm-aligned.json --align --conditions clean jpeg35 half quarter blur
```

```sh
python -m scripts.bench_real_adaptive out/fontid-real-wordmarks-v1/review-input-v2/manifest.json /Volumes/Code/plate-fontid/fontid_data/atlas out/compact-glyph-space-v1 out/adaptive-retrieval-v1/policy.json out/adaptive-real-new.json
python -m scripts.resolve_atlas_fonts out/adaptive-real-new.json /Volumes/Code/plate-fontid/fontid_data/atlas /Volumes/Code/plate-fontid/google-fonts out/adaptive-real-resolved-new.json
python -m scripts.render_adaptive_real out/adaptive-real-resolved-new.json /Volumes/Code/plate-fontid/fontid_data/atlas out/adaptive-real-new.png
```

## Held out family evaluation

The [multi-style report](../out/width-holdout-multistyle-v2.json) compares
retrieval against exhaustive atlas fitting for 32 source families. All styles
of the source families are excluded. The candidate pool contains 8,319 styles
from 1,900 other families. Each source contributes one phrase with adjusted
spacing. Half resolution is simulated by resizing the atlas mask.

| Condition | Glyph top 500 | Glyph at equal cost | Combined |
| --- | ---: | ---: | ---: |
| Clean | 14/32 | 21/32 | 31/32 |
| Half resolution | 14/32 | 21/32 | 32/32 |

The counts measure retention of the highest scoring candidate. The combined
list unions the glyph top 500 with the width top 2,500. It scored an average
of 2,664 styles for clean queries and 2,594 at half resolution. The equal cost
glyph list uses the same number of styles per query. The paired clean recall
gain was 31.3 percentage points with a 95% family bootstrap interval of
15.6 to 46.9 points. Mean clean fit improved by 0.0344 against equal cost.

The source and candidate images share the atlas renderer, and the source
families are excluded from a fixed candidate pool. These results support
further evaluation on real crops and the editor's renderer. They do not
measure browser latency or establish performance on arbitrary logos.

```sh
python -m scripts.bench_width_holdout /path/to/fontid_data/atlas \
  out/compact-glyph-space-v1 out/width-holdout-new.json \
  --queries 32 --candidates 1900 --all-styles --glyph-top 500 --width-top 2500
```

## Equal cost on real crops

The [real crop comparison](../out/crop-width-rhythm-equal-cost-v1.json) uses
the combined shortlist's style count as the budget for glyph-only retrieval.
Across five crops, the combined selection improved clean-reference fit on
Research Force and tied on the other four. The mean gain was 0.0051 for both
clean and half-resolution inputs. Research Force scored 0.5938 versus 0.5685
at equal cost.

This small sample gives a narrower result than the synthetic holdout. The
punctuation candidate rendering still omits punctuation, and the aligned
widths remain experimental. The result does not establish a general gain.

```sh
python -m scripts.bench_crop_width_rhythm \
  out/fontid-real-wordmarks-v1/review-input-v2/manifest.json \
  /path/to/fontid_data/atlas out/compact-glyph-space-v1 \
  out/crop-width-rhythm-equal-cost.json --align --conditions clean half
```

## Browser fitter comparison

The standalone Chromium harness runs the editor's `fitFonts` implementation on
the top three atlas candidates from each retrieval method. It loads local font
files, requests the recorded variation settings, and checks transcription
coverage. The target crops are grayscale, polarity-normalized and padded.

On five real crops the combined shortlist won once, lost once and tied three
times. Mean browser-estimated IoU changed by +0.0019. Research Force improved
by 0.0634 and Independent Research fell by 0.0541. This is insufficient evidence
to integrate the shortlist into the editor. The harness does not exercise the
full editor, and candidates outside the top three are not evaluated. Browser
estimated IoU is also a proxy for visual preference.

To repeat with local font files, install fontTools and Pillow in the Python
environment and the web dependencies including Playwright Chromium. Use a
fresh output directory for the export.

```sh
PYTHONPATH=. python -m scripts.export_width_browser_cases \
  out/crop-width-rhythm-equal-cost-v1.json /path/to/fontid_data/atlas \
  /path/to/google-fonts /tmp/plate-width-browser-new
cd web
node smoke/width-browser-fit.mjs /tmp/plate-width-browser-new/manifest.json \
  ../out/width-browser-fit-new.json
```

The next useful experiment is a larger, diverse real-crop set with more
candidates passed to the browser and independent visual review. Verified
original source fonts are not required for comparing substitution quality.
