# Shaped font fitting on real wordmarks

This pilot tests the fixed-500 shortlist on four prepared wordmark crops.
It renders the candidate font files with HarfBuzz shaping and FreeType, then
compares three ways to fit the visible crop. The test covers 12 candidates
across four crops. Candidate axes stay at their indexed values.

| Crop | Pixel fitted | Shaped advance | Shaped tracking |
| --- | ---: | ---: | ---: |
| RESEARCH FORCE | 0.501 | 0.328 | 0.574 |
| LANTERN | 0.689 | 0.541 | 0.657 |
| VOTING LIBRARY | 0.773 | 0.511 | 0.702 |
| Wavestead | 0.736 | 0.467 | 0.710 |

Scores are ink IoU against each crop. Pixel fitting scales the candidate
horizontally, bounded to 0.8–1.25. Shaped advance estimates a scale from the
crop width-to-height ratio and the candidate's HarfBuzz advance per H cap
height. It performed poorly. The crop measures visible ink bounds, while the
advance includes side bearings and spacing.

Shaped tracking estimates a uniform letter spacing from the candidate's
rendered ink width and the crop width, then applies it across glyph gaps.
Tracking is bounded to ±0.08 em. This kept the letter shapes intact, though
it scored above pixel fitting on only one of the four crops. One estimate
reached the tracking bound, so the small pilot does not establish that
tracking is a reliable improvement.

There are no source-font identity labels. This compares visual fits to the
same crops used to estimate spacing, not generalization to unseen words.
The results support using shaped metrics as candidate features, with pixel
fit evaluating visible ink. They do not show that advances alone can infer
the correct width from a cropped wordmark.

## Reproduction

```sh
python -m scripts.bench_real_shaped_fit out/adaptive-real-wordmarks-resolved-v1.json out/real-wordmark-shaped-fit-v1.json
python -m scripts.render_real_shaped_fit out/real-wordmark-shaped-fit-v1.json out/real-wordmark-shaped-fit-new.png
```

[Local results](../out/real-wordmark-shaped-fit-v1.json) and
[rendered comparisons](../out/real-wordmark-shaped-fit-comparison-v1.png)
show the per-candidate scores and fitted candidates.
