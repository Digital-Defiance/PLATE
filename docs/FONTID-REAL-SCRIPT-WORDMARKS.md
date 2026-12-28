# Real non-Latin wordmark substitution pilot

This pilot compares the shipped fixed index with script-specific references on nine real, outlined wordmarks across Arabic, Hebrew, Cyrillic, Japanese, Korean and Chinese. The question is whether the suggested Google font looks like the target when rendering the same text. Original font identities are unknown, and these results do not measure identification accuracy.

## Results

| Retrieval | Mean top-one visual score | Mean best score in top five |
| --- | ---: | ---: |
| Fixed index | 0.308 | 0.507 |
| Script references | 0.424 | 0.552 |

The best available rendered candidate averaged 0.630. Script references improved top-one fit on seven of nine wordmarks. Korean Wikipedia and Chinese Wikipedia declined. The largest gain was on Hebrew Wiktionary (0.051 to 0.633). Scores are normalized raster correlation with a logarithmic aspect-ratio penalty, allowing small shifts. Higher is better. The top-five figure picks the best of the five using the target and is therefore an optimistic measure of the choices offered.

Both methods search the same script-reference-backed families. The fixed index scores the best indexed style per family, while the visual comparison renders the representative face recorded for each reference. The script-specific method takes the best reference-word score per family. All candidates in this pilot were renderable for the corresponding transcription. The shipped encoder and checkpoint agreed within 0.000001 on the parity check.

## Limitations

The sample is small and includes several related Wikimedia wordmarks. These are clean outlined vectors rasterized on white, cropped and contrast-normalized. They do not represent photographs, curved lettering or general user uploads. Text was manually transcribed, so this does not test OCR. The comparison does not measure variable axes, kerning adjustments, final SVG quality or exact font recognition. The Chinese wordmark includes distinctive calligraphy and annotations that a plain text rendering cannot reproduce reliably. Review the actual candidates before accepting a substitution.

The local review is at `out/fontid-real-script-eval-v2/review.html` and the full scores are in `results.json` alongside it. The [source manifest](fontid-real-script-sources.json) records authors, source pages, licenses, restrictions and SHA-256 hashes. Copyright permissions and trademark rights can differ. Local source files and generated reviews are excluded from Git. Consult the linked source pages before redistributing artwork.

## Reproduce

From the repository root, with the PLATE render dependencies installed:

```sh
python -m scripts.fetch_fontid_real_wordmarks docs/fontid-real-script-sources.json out/real-script-wordmarks-v1
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib python -m scripts.prepare_fontid_real_script_wordmarks \
  out/real-script-wordmarks-v1 docs/fontid-real-script-sources.json out/real-script-crops-new
```

The fetcher verifies hashes and stops on rate limiting. Resume later if needed. For evaluation, use the FontID environment with PyTorch, ONNX Runtime, fontTools, OpenCV, HarfBuzz and FreeType bindings. The rendering subprocess uses the Python environment configured in `scripts/render_font_reference.py` and `scripts/build_fontid_script_index.py`.

```sh
PYTHONPATH=/tmp/plate-shaping-deps OPENBLAS_NUM_THREADS=1 python -m scripts.evaluate_fontid_real_script_wordmarks \
  --checkpoint /Volumes/Code/plate-fontid/runs/google1/best.pt \
  --index web/fonts/fontid --references web/fonts/fontid/references \
  --fonts /Volumes/Code/plate-fontid/google-fonts \
  --crops out/real-script-crops-new --out out/fontid-real-script-eval-new --device mps
```

Use `--device cpu` if MPS is unavailable. Output directories must be new. The font directory and shaping environment paths may need adjustment for another machine.
