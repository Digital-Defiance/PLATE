# Text-conditioned FontID reranking

This experiment compares FontID retrieval with a second pass that renders the
known word in locally available font faces. It ranks candidates by normalized
ink correlation, allowing small shifts and penalizing aspect-ratio differences.
The test uses native rasterization at 8, 12 and 18 pixels of ink height, with
PNG and JPEG variants. Template rendering uses supersampling and different
JPEG quality.

## Results

The query families came from the 48 verified OFL families in the
[independent evaluation](FONTID-INDEPENDENT-EVALUATION.md). They were reused
for this exploratory experiment. Twenty-four families formed the test split,
with 288 queries. The true family was added to the gallery using clean
original-encoder prototypes. Query words and gallery words differ.

| Gallery | FontID top-one | Reranked top-one | Top-20 recall |
|---|---:|---:|---:|
| 168 local families | 47.9% | 63.9% | 79.5% |
| 2,164 families, shipped index plus test families | 20.8% | 45.5% | 58.7% |

The full-gallery change was +24.7 percentage points, with a 95% family
bootstrap interval of +12.5 to +36.8. By ink height, top-one changed from
2.1% to 8.3% at 8 pixels, 13.5% to 50.0% at 12 pixels, and 46.9% to 78.1%
at 18 pixels. The 8-pixel interval includes zero.

The full-gallery experiment reranks only slots with a local regular face.
Other slots retain their original position. It averaged 19.0 covered slots
per top-20 shortlist. These results assume the exact transcription and true
font file are available. They do not measure OCR, real logos, commercial-font
coverage or browser performance. The source families include related variants,
and a single regular face represents each local family. The true font may be
absent from the shortlist. No original logo font identities have been verified
for Research Force or Lantern. Wavestead's VAG Rounded is a supplied
substitution reference.

## Editor

The optional **Compare more available fonts** action loads up to 12 available
faces and performs a quick word-specific fit before fully fitting the best
four. It may request additional Google Fonts from Google. This browser fitter
uses ink overlap and layout optimization, which differs from the Python
correlation experiment. The normal search remains unchanged. Review the
overlay before accepting a result.

## Reproduce

Use the separate FontID environment with ONNX Runtime, NumPy, Pillow, OpenCV
and fontTools. Generate the independent manifest as described in
[the independent evaluation](FONTID-INDEPENDENT-EVALUATION.md).

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.bench_fontid_text_rerank \\
  --index web/fonts/fontid --font-root "$GOOGLE_FONTS/ofl" \\
  --manifest out/fontid-independent-v1/manifest.json --output out/text-rerank.json
OPENBLAS_NUM_THREADS=1 python -m scripts.bench_fontid_text_rerank_full \\
  --index web/fonts/fontid --font-root "$GOOGLE_FONTS/ofl" \\
  --manifest out/fontid-independent-v1/manifest.json --output out/text-rerank-full.json
```

The next evaluation should use independently labeled real wordmarks and
font styles, including OCR mistakes and missing-font cases. Measure browser
latency and network requests before making expanded comparison automatic.
