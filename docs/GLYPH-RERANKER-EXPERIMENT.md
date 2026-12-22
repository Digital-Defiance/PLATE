# Glyph-aware font reranking experiment

The existing FontID index retrieves similar font styles. A useful next
experiment would rerank those candidates using the actual recognized text and
its individual glyphs. This is a proposed experiment. No new model has been
trained or deployed.

## Dataset

Use font specimens cleared for the intended training and deployment. Keep
provenance and usage permissions with each source. Where actual font files are
available and permitted, render matching words in each style with known
positions and spacing. Scraped specimen images can provide additional visual
examples where their labels and permitted uses are verified.

Generate paired clean and degraded images with changes in scale, compression,
blur, colour, tracking and curvature. Include similar-looking fonts as hard
negatives. Split by font family and source before generating variations to keep
near-duplicates out of evaluation.

## Experiment

Train a small model to compare an observed glyph or word with a candidate
rendering of the same characters. Rank candidates by their agreement and
predict uncertainty. Start with known transcriptions and keep OCR errors in a
separate evaluation set. Compare against the current FontID ranking and the
existing pixel-overlap fitter.

Measure top-one and top-five accuracy on held-out families, rank of the best
usable substitute, rendered overlap, false acceptance of poor matches and
browser latency. Include the Research Force, Lantern and Wavestead examples as
qualitative checks, with their known limitations.

## Related work

- [DeepFont](https://arxiv.org/abs/1507.03196) studies font recognition and
  synthetic-to-real differences.
- [A Deep Factorization of Style and Structure in Fonts](https://aclanthology.org/D19-1225/)
  separates character content from font style for reconstruction.
- [Differentiable Variable Fonts](https://onlinelibrary.wiley.com/doi/10.1111/cgf.70415)
  explores fitting variable-font axes to images.

The experiment would test whether character-conditioned reranking improves
PLATE's practical reconstruction results. Research novelty remains unverified.

## Pilot results

A small character-conditioned encoder is implemented in
`scripts/train_glyph_reranker.py`. The pilot used 160 local Google Fonts OFL
families, split into 120 training and 40 held-out families, with 400 training
steps and seed 42. It did not use Adobe specimens. Model weights and reports
are local under `out/glyph-reranker-pilot/` and are not committed.

On 1,360 synthetic held-out glyph queries, the encoder achieved 85.81% top-one
and 99.71% top-five, compared with 53.75% and 80.96% for pixel cosine.
On a separate 320-query subset, the existing FontID encoder scored 83.75% and
96.56%, while the pilot scored 86.88% and 99.38%. FontID was designed for word
images, so this comparison does not establish superiority on its intended
input or on the full font catalog. Each query was ranked against the same
character from 40 held-out families.

The real-logo checks produced plausible candidates on some examples and
ambiguous rankings on others. They lack verified font labels and are not an
accuracy measurement. The ONNX export was checked against PyTorch on CPU.
No browser integration or public deployment was made. The next gate is a
labeled real-word benchmark against the full index, including unknown fonts,
OCR errors and measured browser latency.

Reproduce the pilot with the separate training environment and local font
directory, substituting paths as needed.

```sh
python scripts/train_glyph_reranker.py --fonts ${PLATE_FONTID_ROOT}/google-fonts/ofl --out out/glyph-reranker-pilot
python scripts/export_glyph_reranker.py --pilot out/glyph-reranker-pilot
```

## Full-index word bake-off

The full-index diagnostic in `scripts/bench_glyph_full_index.py` retrieves
the top 30 styles from all 17,230 local index entries. It compares FontID,
glyph-only ordering and equal-rank fusion. Only slots with a matching local
atlas can be reordered. There were 9,707 mapped styles. The pilot was not
trained on the 200 queried Google families. These words were rendered and
JPEG-degraded from local font files, so they are synthetic queries.

| Method | Family top-1 | Family top-5 |
| --- | ---: | ---: |
| FontID | 138/200 | 165/200 |
| Glyph only | 133/200 | 165/200 |
| Combined | 138/200 | 167/200 |

Glyph splitting succeeded for 145/200 queries. The combined method had two
top-one wins and two losses against FontID, and three top-five wins and one
loss. Bounding-box fitted word ink IoU on 196 paired queries was 0.660 for
FontID and 0.663 for combined. The atlas renderer uses approximate spacing;
the fit can stretch to the source bounds and does not measure editor kerning.

Research Force, Lantern and Wavestead were also checked. The original font
identities are unverified. The heading and Lantern straight line split, but
the Research Force tagline and Wavestead did not. Only seven and two shortlist
styles respectively had usable glyphs for the two split lines. Their first
suggestions did not change. Wavestead's FontID list included the supplied
VAG Rounded substitution at rank two. These cases do not establish a real-logo
accuracy gain.

The result does not support shipping the glyph reranker. Keep FontID as the
default. Next collect independently labeled real wordmarks and improve handling
of touching glyphs and atlas coverage before testing fusion again. The complete
local report is in `out/glyph-full-bakeoff/results.json`.

Run in the separate FontID environment with local paths as appropriate.

```sh
python -B scripts/bench_glyph_full_index.py \
  --index out/fontid-cloud-merge-1/candidate-index \
  --atlas-dir ${PLATE_FONTID_ROOT}/fontid_data \
  --atlas-dir out/fontid-cloud-merge-1/atlases \
  --fontid-root ${PLATE_FONTID_ROOT}/font_id \
  --pilot out/glyph-reranker-pilot \
  --fonts ${PLATE_FONTID_ROOT}/google-fonts/ofl \
  --wavestead ${PLATE_WAVESTEAD_ROOT}/assets/wavestead.png \
  --limit 200 --output out/glyph-full-bakeoff
```
