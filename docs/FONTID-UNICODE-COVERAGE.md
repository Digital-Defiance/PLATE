# Latin and punctuation coverage

The Adobe labels currently contain 11,817 styles and one distinct sample string,
`ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz 0123456789`.
None of those strings contains punctuation or non-ASCII characters. These
specimens cannot establish a style's accented-letter or punctuation coverage.

PLATE now preserves punctuation and composes OCR text to NFC. The straight-line
spacing pass also accepts precomposed uppercase Latin letters and common
punctuation. Combining sequences and complex scripts remain with the browser's
text shaper.

## Google family coverage

`web/fonts/google-coverage.json` records character-map membership from the
Google Fonts checkout at commit `21477af73f5630f63d1ce50105e71ae32227394e`.
The index contains 1,743 of 1,749 catalog families. Six catalog names did not
match checkout directory names. The index includes the union of a family's
faces, so a particular weight or italic may have narrower coverage. Unknown
families remain eligible for review. The index also records the full Unicode
character map of each family in compressed ranges.
No glyph outlines or font files are exported by the index builder.

When suggesting fonts, PLATE skips indexed Google families that lack a
requested character. Installed fonts remain eligible because their versions
may differ. The index covers all code points present in the source character
maps. Default ignorable characters and possible decompositions remain
uncertain. It does not establish shaping quality or font identity.

## Coverage audit

These counts measure family-level character-map coverage of each full sample.
They do not measure OCR or font recognition accuracy.

| Sample | Families covering sample / 1,743 |
| --- | ---: |
| ASCII | 1,733 |
| Punctuation and currency | 1,632 |
| French | 1,617 |
| Spanish | 1,633 |
| German | 1,631 |
| Polish | 1,227 |
| Vietnamese | 615 |
| Turkish | 1,206 |

To regenerate with Python and fontTools:

```sh
python scripts/build_google_latin_coverage.py /path/to/google-fonts web/fonts/google-catalog.json web/fonts/google-coverage.json
python -m scripts.bench_google_latin_coverage web/fonts/google-coverage.json
```

## Next steps

See [the multilingual evaluation](FONTID-MULTILINGUAL.md) and
[the broader character audit](FONTID-CHARACTER-AUDIT.md). The existing Adobe
ASCII specimens cannot supply ground truth for missing characters.

## English OCR pilot

The bundled English Tesseract worker read 192 clean synthetic crops from 12
Google families covering every sample. Each sample was rendered at 24px and
48px. The table reports case-sensitive character error rate after NFC and
whitespace normalization, including punctuation. It is a small, selected
sample and does not measure real-logo accuracy.

| Sample | 24px CER | 48px CER |
| --- | ---: | ---: |
| ASCII | 1.0% | 2.0% |
| Punctuation | 5.4% | 6.0% |
| French | 28.1% | 26.3% |
| Spanish | 26.8% | 31.3% |
| German | 46.4% | 34.9% |
| Polish | 58.3% | 63.2% |
| Vietnamese | 32.7% | 34.0% |
| Turkish | 47.9% | 48.8% |

The English model frequently drops or substitutes accents. Language-specific
OCR models and a multilingual benchmark are the next steps. This pilot did
not evaluate font identification on accented text.

To reproduce, use new output paths from the repository root:

```sh
python -m scripts.bench_fontid_unicode_ocr prepare /path/to/google-fonts /tmp/latin-input.jsonl --families 12
(cd web && node smoke/font-ocr-preprocessing.mjs /tmp/latin-input.jsonl /tmp/latin-readings.jsonl)
python -m scripts.bench_fontid_unicode_ocr summarize /tmp/latin-readings.jsonl
```

Preparation requires Pillow and fontTools. The reading step uses the same
English language data shipped by the web editor.
