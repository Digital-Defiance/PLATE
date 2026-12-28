# Unicode FontID pilot

The local pilot tested shaped Google Fonts specimens and script-specific references. No web model or shipped index was replaced.

## Corpus and evaluation

The corpus at `out/unicode-training-corpus-v1/` contains 5,356 synthetic images across 17 groups. It records the source font hash, transcription, size, family and split. HarfBuzz and FreeType render the specimens. The two sizes of a word are correlated.

The original checkpoint's 53 held-out families were divided into 27 validation and 26 test families. Both models retrieve against the same shipped 9,122-style index. Results below are query-weighted family accuracy on 588 test queries.

| Encoder | Top 1 | Top 5 |
| --- | ---: | ---: |
| Shipped | 78.1% | 93.7% |
| Unicode pilot v1 | 71.8% | 94.6% |
| Unicode pilot v2 | 78.6% | 94.6% |
| Unicode pilot v3 | 78.4% | 94.4% |

V1 reduced top-one accuracy. V2 and v3 use stronger teacher preservation and a lower learning rate. These runs are exploratory because the original holdout results informed later choices.

V3 also reserved 82 families from its own training data. On 632 new-word queries from those families, fixed-index top-one accuracy was 38.9% for the shipped encoder and 39.7% for v3. Top-five accuracy was 52.5% and 53.6%. The shipped encoder may have seen those families during its original training. Arabic, Chinese, Japanese and Korean remained weak.

The separate `out/unicode-eval-extra-v1/` set contains 552 queries from 75 families excluded from all pilot training. V2 and v3 both scored 43.7% top one versus 42.0% for the shipped encoder. Top-five accuracy was 54.7% for v2 and 54.9% for v3 versus 53.8% for the shipped encoder. This set has no Arabic or Korean families.

## Script-specific references

The stronger result came from matching against reference words rendered in the same script. The test used the 82 reserved families and different query words. Within each group, all methods used the same candidate families. The fixed index included all styles for those families. Each reference index used two words from one face per family and its own encoder.

| Method | Top 1 | Top 5 |
| --- | ---: | ---: |
| Shipped encoder and fixed index | 51.1% | 71.0% |
| Shipped encoder and script references | 73.6% | 95.7% |
| V3 encoder and script references | 73.9% | 96.5% |

The candidate set is restricted to families with references for the known group. This is a synthetic, script-aware retrieval experiment with clean reference images. It does not establish performance across the full catalog or on real logos. The 95% family-cluster bootstrap interval for v3's top-five gain over the shipped encoder with references was 0.16 to 1.60 percentage points. The top-one interval included zero.

The most useful next experiment is to build script references for a larger catalog, measure coverage and ranking on real images, and test unknown or mixed-script queries. Rebuild reference embeddings with the encoder that will serve them. The current browser model and index remain unchanged.

## Reproduction

Use the separate FontID training environment with PyTorch, timm, ONNX Runtime, fontTools, NumPy, Pillow, OpenCV, uharfbuzz and freetype-py. The example paths refer to the local FontID checkout. Run from the PLATE root. Output directories must be new.

```bash
python -c 'import torch,json; c=torch.load("/Volumes/Code/plate-fontid/runs/google1/best.pt",map_location="cpu",weights_only=True); json.dump(c["holdout_families"],open("/tmp/plate-fontid-holdouts.json","w"))'
python -m scripts.build_unicode_font_corpus /Volumes/Code/plate-fontid/google-fonts out/unicode-training-corpus-v1 --index web/fonts/fontid/index.json --holdouts /tmp/plate-fontid-holdouts.json --families-per-group 64
python -m scripts.build_unicode_reserved_eval /Volumes/Code/plate-fontid/google-fonts out/unicode-training-corpus-v1/manifest.jsonl out/unicode-reserved-eval-v1
python -m scripts.train_fontid_unicode_pilot --checkpoint /Volumes/Code/plate-fontid/runs/google1/best.pt --index web/fonts/fontid --manifest out/unicode-training-corpus-v1/manifest.jsonl --out out/fontid-unicode-pilot-v3 --reserved-families out/unicode-reserved-eval-v1/reserved-families.json --device mps --lr 0.00001 --distill-weight 10 --classification-weight 0.25 --replay-weight 8
OPENBLAS_NUM_THREADS=1 python -m scripts.evaluate_fontid_script_references --checkpoint /Volumes/Code/plate-fontid/runs/google1/best.pt --pilot out/fontid-unicode-pilot-v3/pilot.pt --index web/fonts/fontid --references out/unicode-training-corpus-v1/manifest.jsonl --queries out/unicode-reserved-eval-v1/manifest.jsonl --out out/fontid-script-reference-pilot --device mps
```

The additional evaluation uses `--exclude-manifest` when building the corpus and `scripts.evaluate_fontid_unicode_extra` for scoring. Individual ranks and summaries are saved under each output directory. Model files and generated images remain local.
