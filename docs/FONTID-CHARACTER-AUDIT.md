# Character coverage beyond A–Z

## Adobe specimens

The local Adobe labels contain 11,817 styles across 1,582 families. Every
record requests the same 52 ASCII letters and 10 digits, with spaces between
the groups. None requests punctuation or non ASCII characters.

The scraper's `missing_chars` field is empty in every record. It records
exclusions from loaded CSS character ranges for the requested text. It cannot
establish coverage for characters that were never requested, and it does not
prove which glyph supplied every rendered pixel. The current specimens cannot
provide ground truth for accented letters, symbols or other scripts.

The atlas preparation code assumes the original three groups of letters and
digits. Additional specimen text requires a separate dataset and changes to
segmentation and training before it can be used reliably. Keep the original
records and identify each new specimen by style, axes, text and source.

## Google font character maps

The browser coverage index now includes the complete Unicode character maps
from the local Google catalog faces. It uses the union of faces in a family.
The browser checks this information before suggesting a Google font. A
particular style may have narrower coverage. Shaping, variation sequences and
font identity still require separate evaluation.

A broader audit read one face from each of 2,073 Google Fonts directories.
These counts describe coverage of the complete example string in that face.
The strings and the exact audit procedure are in
[scripts/audit_font_character_coverage.py](../scripts/audit_font_character_coverage.py).

| Example group | Directories covering sample |
| --- | ---: |
| ASCII letters | 2,029 |
| ASCII punctuation | 1,993 |
| Typographic punctuation | 1,883 |
| Latin accents | 1,881 |
| Polish | 1,482 |
| Turkish | 1,460 |
| Vietnamese | 659 |
| Greek | 142 |
| Cyrillic | 270 |
| Arabic | 67 |
| Hebrew | 73 |
| Devanagari | 70 |
| Japanese | 94 |
| Korean | 57 |
| Chinese | 94 |
| Currency and math | 349 |
| Symbols | 15 |

Coverage is specific to the sample. These numbers describe the checkout, not
the Adobe collection or the browser's smaller catalog. Character maps alone
cannot establish correct shaping.

## Local corpus pilot

The generated pilot is in `out/unicode-corpus-pilot/`. It contains 512
images from 65 families across 16 groups. Each group has eight families, two
texts and two sizes. The smaller size is a downsample of the larger image.
The manifest records text, source file hash, license directory, family and
split. The split is shared across groups for each family. One rendering
attempt failed and was replaced by another eligible face.

The renderer uses HarfBuzz and FreeType for a single directional run. It
rejects missing glyphs. Mixed direction text needs a bidi layout engine.
The pilot is local and the generated images are ignored by Git. Check the
source licenses before distributing a corpus.

```sh
python -m scripts.build_unicode_font_corpus /path/to/google-fonts out/unicode-corpus-new --families-per-group 8
python -m scripts.audit_font_character_coverage --adobe-labels /path/to/labels.jsonl --google-root /path/to/google-fonts
```

The corpus builder requires `uharfbuzz`, `freetype-py`, fontTools, numpy
and Pillow. A failed native render is isolated in a subprocess and recorded
in the summary.

## Recognition research

The current FontID model was evaluated with clean shaped samples from eight
families per group against the shipped catalog. The sample is small and
training overlap is possible.

| Sample | Top 1 | Top 5 |
| --- | ---: | ---: |
| Typographic punctuation | 0/8 | 0/8 |
| Greek | 3/8 | 3/8 |
| Cyrillic | 7/8 | 8/8 |
| Arabic | 0/8 | 1/8 |
| Hebrew | 2/8 | 4/8 |
| Devanagari | 1/8 | 2/8 |
| Japanese | 1/8 | 2/8 |
| Korean | 0/8 | 1/8 |
| Chinese | 0/8 | 1/8 |
| Currency and math | 0/8 | 3/8 |
| Symbols | 0/8 | 0/8 |

These samples contain little text. Results can change with the wording,
font styles and source resolution. The Latin language pilot is in
[the multilingual report](FONTID-MULTILINGUAL.md).

The corpus is a starting point for training and independent evaluation.
It has not been used to retrain the deployed model. The next experiment is to
train on a larger, family separated corpus and compare held out script
accuracy, including punctuation alongside letters. OCR support for additional
scripts needs its own language models and evaluation.

```sh
python -m scripts.bench_fontid_scripts /path/to/google-fonts web/fonts/fontid /tmp/script-ranking.json --families 8
```
