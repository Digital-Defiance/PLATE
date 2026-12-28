# Glyph retrieval follow-up

The 126 feature experiment showed that coarse measurements alone missed
distinctive letterforms. This follow-up tests compact glyph silhouettes for
retrieval, followed by the existing text comparison.

## Findings

On 96 held out source families against 256 candidate families, a shortlist of
50 based on full glyph silhouettes contained the best original word pixel
match 90.6% of the time. The descriptor shortlist contained it 69.8% of the
time. The glyph shortlist gave rewrite IoU 0.505 versus 0.501 for exhaustive
pixel ranking. The paired interval for the difference included zero.

The resolution experiment selected a 12 by 6 grid with four bits per cell
using 32 development families. On 96 fresh families, the shortlist retained
87.5% of the best original pixel matches and 84.4% of the best rewrite
matches. Rewrite IoU was 0.5164 versus 0.5171 for exhaustive pixel ranking.
The paired interval for the difference was [−0.0099, 0.0066].

These experiments use one style per candidate family and approximate atlas
spacing. They show a possible way to reduce text fitting work. They do not
establish equal quality on real wordmarks. The full catalog experiment below
also tests the effect of many styles competing for shortlist positions.

The full catalog pilot used 16 fresh source families and 8,591 eligible
styles after excluding the source families.

| Shortlist | Best pixel match retained | Rewrite IoU |
| --- | ---: | ---: |
| 50 | 13/16 | 0.6230 |
| 100 | 13/16 | 0.6169 |
| 200 | 13/16 | 0.6166 |
| 500 | 14/16 | 0.6307 |
| Exhaustive | 16/16 | 0.6167 |

The paired interval for the top 50 rewrite difference was [−0.0370, 0.0516].
This small sample leaves substantial uncertainty about fit quality.

Retrieval took about 0.58 seconds for the 16 queries after loading the index.
Exhaustive original text scoring took about 51 seconds, including atlas reads.
The timings cover different work and exclude final shortlist fitting.

The second catalog report records the rank of each exhaustive winner.
Three of 16 winners ranked 259, 628 and 3,487 by glyph distance.
Increasing the shortlist to 500 recovered one additional winner. The top
50 styles represented about 39 distinct families on average. These
observations show why a fixed shortlist can miss a good match.

The earlier variable pilot also compared tuned axes with the same selected
families at their defaults. Tuning improved original IoU by 0.020 on average
and changed rewrite IoU by −0.003. Eight cases are too few to establish
whether tuning helps. The descriptor objective can improve while the
rendered word fit stays unchanged or worsens.

The practical next experiment is to test a larger or adaptive shortlist
on fresh families and real wordmarks. Keep the original text fit as the
final selection score and measure missed matches. Evaluate axis fitting
against the same candidate's default instance using shaped text.

## Local matcher

The index in `out/compact-glyph-space-v1` covers 8,655 styles and stores
quantized masks plus ink widths. The compressed mask file is approximately
6.5 MB. The matcher can return glyph neighbors or rerank a shortlist using
the supplied original text.

```sh
python -m scripts.compact_glyph_space match out/fontid-full-styles-1/atlases/atlas "Skippy Sharp" out/compact-glyph-space-v1 --text "Skippy Sharp" --candidate-atlas /Volumes/Code/plate-fontid/fontid_data/atlas --shortlist 50 --top 3
```

The text score uses estimated atlas spacing and a bounded horizontal scale.
Punctuation requires a corresponding glyph in both atlases. Returned results
contain distinct family names.

## Reproduction

```sh
python -m scripts.diagnose_typographic_retrieval /Volumes/Code/plate-fontid/fontid_data/atlas out/typographic-space-google-v1 out/retrieval-diagnostic-new.json
python -m scripts.bench_compact_glyphs /Volumes/Code/plate-fontid/fontid_data/atlas out/font-shape-index-v1 out/compact-benchmark-new.json
python -m scripts.compact_glyph_space index out/font-shape-index-v1 out/compact-index-new --height 12 --width 6
python -m scripts.bench_compact_catalog /Volumes/Code/plate-fontid/fontid_data/atlas out/compact-glyph-space-v1 out/catalog-benchmark-new.json
```

Individual cases and results are recorded in the JSON reports under `out`.
The latest catalog report is `out/compact-glyph-catalog-v2.json`.
The experiments exclude families used in earlier experiments. Local Adobe
atlases can be queried privately.
