# Real wordmark comparison

The local benchmark compares FontID retrieval with word-specific template
matching on five annotated lines from Research Force, Lantern and Wavestead.
It uses the original raster crops, with a hand-annotated polar unroll for the
Lantern heading and a colour mask to remove the adjacent Wavestead icon.
The known transcripts are supplied by the annotation. OCR is not evaluated.

Wavestead's supplied VAG Rounded Black file is a **substitution reference**.
Its original font identity is unverified. The reference was added to the
catalog for that case, ranked third by embedding and first after template
comparison. The other four lines have no verified original-font labels.

The optional multi-style pass compares up to four locally available weights
per family and searches a small tracking grid. It uses regular, bold and other
local files or variable-font weight axes. Families without local files retain
their catalog slots. The score is a correlation with an aspect penalty and
is not a probability or proof of identity. In particular, the best available
candidate for a curved or custom wordmark can differ from the source.

## Local review

The generated comparison sheet is in
`out/fontid-real-wordmarks-v1/multi-style/comparison.png`. The report records
which candidates could be scored. Review packets include cropped artwork and
rendered lettering and should remain local unless sharing is authorized.

Use the separate FontID environment to run the benchmark, passing the local
Google Fonts checkout and the owner-supplied Wavestead reference when available.
The output directory must be new.

```sh
OPENBLAS_NUM_THREADS=1 python -m scripts.bench_fontid_real_wordmarks \\
  --index web/fonts/fontid --font-root "$GOOGLE_FONTS" \\
  --wavestead "$WAVESTEAD_PNG" --reference-font "$REFERENCE_FONT" \\
  --multi-style --out out/real-wordmarks-new
python -m scripts.build_real_wordmark_review \\
  --report out/real-wordmarks-new/results.json --font-root "$GOOGLE_FONTS" \\
  --wavestead "$WAVESTEAD_PNG" --reference-font "$REFERENCE_FONT" \\
  --output out/real-wordmark-review-input
```

From `web/`, run the existing blinded browser fitter against the generated
manifest, using a new HTML path.

```sh
node smoke/real-substitution-review.mjs ../out/real-wordmark-review-input/manifest.json /tmp/plate-real-review.html
```

The HTML contains three locally renderable candidates per line in shuffled
order. Keep its `.private-key.json` separate. Reviewers can export votes and
the existing `scripts/score_real_substitution_review.py` summarizes agreement.
Votes express visual preference among the offered candidates. They cannot
establish the original font identity. The changed wording is illustrative.

## Prepared packet

The local packet is `out/fontid-real-wordmarks-v1/real-review.html`.
Its private key is adjacent and should stay away from reviewers. The packet
covers all five lines and uses the three highest-scoring locally renderable
candidates per line, including candidates below unrenderable catalog slots.
The browser independently fits each candidate with PLATE's fitter. Chromium
verified the images, selection and navigation with a disposable test vote.
No human reviews have been collected.

The multi-style pass selected Inter Tight for the Research Force heading,
Cantarell for its tagline, Markazi Text for the unrolled Lantern heading,
Maven Pro for the Lantern straight line, and the supplied VAG Rounded reference
for Wavestead among scored candidates. Unavailable catalog entries can retain
higher positions in the full ranking. These selections are visual suggestions.
