# Multilingual lettering

Edit lettering offers English, French, Spanish, German, Polish, Turkish and
Vietnamese. Automatic uses the first supported browser language, falling back
to English. Diacritics and a small list of distinctive words can suggest
another language, including when OCR drops accents.
A language change rereads the selected line and offers the result for review.
The selected language is saved in browser storage when available.

Tesseract runs in a local worker. Each language model is fetched from the
PLATE site when needed. The build copies the pinned
`@tesseract.js-data/{eng,fra,spa,deu,pol,tur,vie}` packages from the
`4.0.0_best_int` directories. Images remain in the browser. Package versions
and integrity hashes are in `web/package-lock.json`.
The data comes from [naptha/tessdata](https://github.com/naptha/tessdata),
which includes its Apache 2.0 license. The site build includes a copy of the
license in the OCR assets.

The straight and curved fitting passes support precomposed Latin letters and
common punctuation. Combining sequences and common Latin ligatures remain
with the browser text shaper. SVG text stays editable.

## OCR comparison

The pilot used 12 Google font families with coverage of every sample, two
sizes (24 and 48px), and clean rendered text. Each language has 24 readings.
Character error rate includes case and punctuation after NFC and whitespace
normalization. The English and matching language workers read the same crops.

| Sample | English CER | Matching language CER |
| --- | ---: | ---: |
| French | 26.3–28.1% | 8.8–11.0% |
| Spanish | 26.8–31.3% | 8.9–15.2% |
| German | 34.9–46.4% | 8.9–19.3% |
| Polish | 58.3–63.2% | 12.7–17.6% |
| Turkish | 47.9–48.8% | 15.8–18.3% |
| Vietnamese | 32.7–34.0% | 12.5–13.8% |

The sample is small and synthetic. Real logos, mixed languages, curves and
damaged images can produce different results.

```sh
python -m scripts.bench_fontid_unicode_ocr prepare /path/to/google-fonts /tmp/latin-input.jsonl --families 12
(cd web && node smoke/font-ocr-languages.mjs /tmp/latin-input.jsonl /tmp/latin-readings.jsonl)
python -m scripts.bench_fontid_unicode_ocr summarize /tmp/latin-readings.jsonl
```

Use new output paths. Preparation requires Pillow and fontTools.

## Font ranking pilot

The shipped index contains 2,116 families and 9,122 styles. The pilot ranked
20 eligible Google families against the complete index using clean samples
and a transliterated ASCII control. Each row has 20 queries.

| Sample | Accented top 1 | Accented top 5 | ASCII top 1 |
| --- | ---: | ---: | ---: |
| French | 75% | 100% | 75% |
| Spanish | 70% | 100% | 75% |
| German | 55% | 80% | 75% |
| Polish | 70% | 90% | 75% |
| Turkish | 70% | 95% | 75% |
| Vietnamese | 70% | 100% | 75% |

The selected faces cover every sample and may overlap model training.
These results measure family ranking with known source text, not style
accuracy or an end to end OCR workflow. German samples merit a larger
independent evaluation. The deployed FontID model remains unchanged.

```sh
python -m scripts.bench_fontid_unicode_ranking /path/to/google-fonts web/fonts/fontid /tmp/latin-ranking.json --families 20
```

Ranking requires numpy, OpenCV, Pillow, fontTools and ONNX Runtime.
