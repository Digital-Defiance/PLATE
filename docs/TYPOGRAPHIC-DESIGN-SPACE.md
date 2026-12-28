# Typographic design space experiment

The local prototype measures Latin atlas glyphs and ranks font candidates.
It exposes separate layout and style distances and can fit the supported
axes of a variable font. It is available through Python commands. The editor
continues to use its existing fitting workflow.

## Measurements

Each style has 126 values.

- Layout includes 62 ink widths and estimates of x height, ascender height,
  descender depth and round letter overshoot.
- Style includes estimates of stroke thickness, vertical and horizontal
  strokes, slant, terminal flare and density. Six shape moments are measured
  for each of nine diagnostic letters.

Widths and proportions use cap height as the unit. Missing measurements are
recorded as NaN and increase the distance for candidates with incomplete coverage.
Distances use the candidate catalog's median absolute deviations with a
minimum scale of 0.025. The layout weight ranges from zero to one.

Ink width differs from advance width. Atlas spacing is approximate, and
the measurements do not establish line breaks or exact kerning. The variable
font renderer uses Pillow and FreeType. Axis search uses bounded Powell
optimization with a small penalty for moving away from the default.

## Local commands

Run these from the PLATE root with the project Python environment.

```sh
python -m scripts.typographic_space index /Volumes/Code/plate-fontid/fontid_data out/space-new
python -m scripts.typographic_space match out/fontid-full-styles-1/atlases/atlas "Skippy Sharp" out/space-new --layout-weight 0.5
python -m scripts.search_variable_space index /Volumes/Code/plate-fontid/google-fonts/ofl out/variable-new --limit 128
python -m scripts.search_variable_space match out/fontid-full-styles-1/atlases/atlas "Skippy Sharp" out/variable-new --top 3 --shortlist 8
```

Use a new output directory for each index. Name lookup accepts an atlas key,
an exact style name or an unambiguous family name. Variable discovery looks
for filenames with bracketed axis names and requires complete Latin coverage.
The generated variable index stores local font paths. The supplied index
contains 128 families from a seeded sample of the local Google Fonts checkout.

## Evaluation

The local reports are in `out/typographic-space-benchmark-v2.json` and
`out/typographic-space-variable-v2.json`. Both record individual cases.
The [rendered comparison](../out/typographic-space-comparison-v2.png) shows
the source and three selections for each variable pilot case.
The first experiment uses 64 source families and 256 different candidate
families, with one style per family. It fits horizontal scale on the original
word and applies that scale to the rewrite.

| Method | Original IoU | Rewrite IoU |
| --- | ---: | ---: |
| Pixel ranking | 0.590 | 0.524 |
| Descriptor ranking | 0.509 | 0.460 |
| Layout alone | 0.493 | 0.453 |
| Style alone | 0.463 | 0.428 |
| Descriptor shortlist, then pixel ranking | 0.577 | 0.515 |

The descriptor minus pixel rewrite difference is −0.064, with a paired
family bootstrap interval of [−0.086, −0.041]. Atlas composition uses
estimated spacing and eight phrase templates. These results do not measure
real logo performance or actual font shaping.

The variable pilot uses eight source families and 24 separate candidate
families. It renders real font instances and tunes three candidates per
source. Rewrite IoU was 0.416 for pixel ranking, 0.372 for descriptor ranking
and 0.356 for variable fitting. The selected variable families at their
default axes scored 0.359. This sample is small and exploratory.

The experiments provide no evidence to replace the existing editor
ranking. Further work could measure shaped advances and evaluate visual
embeddings alongside descriptors on new families and real wordmarks.

## Practical takeaway

Keep the descriptor measurements available for inspection and as possible
layout constraints. Their ink widths are approximations of spacing, and
the pilot did not validate exact line breaks or kerning. Descriptor-only
ranking underperformed pixel ranking on rewrites. The descriptor shortlist
approached pixel ranking in that experiment, but its incremental value over
the later compact glyph index has not been established. Avoid making it the
default ranker on this evidence.

An exploratory check of 64 randomly ordered, locally renderable catalog styles
(seed 24) compared atlas glyph bounding widths with FreeType advances at the
indexed coordinates. Median within-style correlation was 0.948. With a shared
sidebearing correction estimated from the other glyphs in the same style,
mean absolute error was 0.048 cap heights, versus 0.129 for predicting the
mean advance of the other glyphs. This supports ink width as a rough spacing
proxy. It does not validate kerning, line breaks, or an improvement in
retrieval quality over the glyph index.

## Reproduce

```sh
python -m scripts.bench_typographic_space /Volumes/Code/plate-fontid/fontid_data/atlas out/typographic-space-google-v1 out/space-benchmark-new.json
python -m scripts.bench_variable_space /Volumes/Code/plate-fontid/google-fonts/ofl out/variable-benchmark-new.json
```

The Google catalog index is in `out/typographic-space-google-v1`. The
prototype can read local Adobe atlases for queries. Keep any resulting
Adobe derived data local pending rights review.
