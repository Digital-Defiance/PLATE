# Script-specific FontID references

The web build includes optional, on-demand reference shards for Greek, Cyrillic, Arabic, Hebrew, Devanagari, Japanese, Korean and Chinese. Corrected text selects the script. Mixed scripts and unsupported text use the general index. Han-only text uses the selected Japanese or Korean reading language when available and otherwise selects Chinese.

The shards use the shipped encoder and two shaped reference strings per upright face. The build verifies the encoder and index hashes. Each shard loads only when its script is requested. General-index alternatives remain available after reference matches. The existing confidence calibration is withheld for reference results.

## Coverage

The shipped index has 2,116 families. The local Google Fonts source matched 1,968 families. The reference groups cover only faces that contain every character in both reference strings.

| Group | Families |
| --- | ---: |
| Greek | 140 |
| Cyrillic | 261 |
| Arabic | 61 |
| Hebrew | 70 |
| Devanagari | 66 |
| Japanese | 72 |
| Korean | 54 |
| Chinese | 74 |

The eight vector files total 1.63 MB. The source paths, font hashes and embedded license metadata are in [sources.json](../web/fonts/fontid/references/sources.json). No source font files are included in these shards. The source fonts retain their respective licenses.

## Measurements

The synthetic evaluation uses new query words and the same family candidates for both methods within each script. It compares the fixed index restricted to those families with the script references. The original holdout families and the additional reserved families are reported separately.

| Reserved queries | Fixed top 1 | Reference top 1 | Fixed top 5 | Reference top 5 |
| --- | ---: | ---: | ---: | ---: |
| Clean, 164 | 28.7% | 62.2% | 51.8% | 98.2% |
| JPEG, 164 | 25.0% | 35.4% | 45.1% | 83.5% |
| Tiny, 164 | 6.7% | 4.9% | 17.7% | 23.8% |

On 46 original-holdout queries, 44 had references. Clean top-five accuracy on those 44 was 95.5% with the fixed index and 97.7% with references. Across all 46, the full fixed-index top-five accuracy was 73.9%.

These results use clean reference images, known script groups and one face per family. The extra reserved families may have appeared in the original encoder's training. The small samples and synthetic distortions do not establish real-logo accuracy. Tiny lettering remains unreliable. The web OCR menu includes Greek, Russian, Ukrainian, Arabic, Hebrew, Hindi, Japanese, Korean and simplified and traditional Chinese. Select the reading language and correct the text when needed. Browser locale provides the automatic default.

## Rebuild and verify

Use the separate FontID environment with PyTorch, timm, ONNX Runtime, fontTools, Pillow, NumPy, OpenCV, uharfbuzz and freetype-py. The output directory must be new.

```bash
python -m scripts.build_fontid_script_index \
  --fonts /Volumes/Code/plate-fontid/google-fonts \
  --index web/fonts/fontid \
  --checkpoint /Volumes/Code/plate-fontid/runs/google1/best.pt \
  --out out/fontid-script-index-new --device mps

cd web
npm run typecheck
npm run build
node smoke/fontid-script-references.mjs
```

The build automatically copies `web/fonts/fontid/references` when present. Set `PLATE_FONTID_REFERENCES` to use a different matching directory. A custom model can omit references. The browser falls back to the general index if a shard cannot load.

Run `scripts.evaluate_fontid_script_index` with the original and reserved manifests described in [the Unicode pilot](FONTID-UNICODE-TRAINING.md) to reproduce the evaluation. Per-query results and bootstrap intervals are stored in the local evaluation output.
