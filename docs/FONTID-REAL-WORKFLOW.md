# Real-logo browser workflow

This benchmark drives the built PLATE site in Chromium with full raster logos.
It selects five annotated regions, reads the text, identifies a font, keeps the
line as live SVG text, and downloads the SVG. The script records the editor's
suggestions and fitted settings. The optional expanded search exercises
**Compare more available fonts**.

## Results and review

The local report is [real-browser-ranked/review.html](../out/real-browser-ranked/review.html).
The report includes source crops, selected traced outlines, isolated live text,
the full result, and an overlay. Blue indicates source ink, pink the replacement,
and purple overlap. The raw and scored JSON files contain the settings,
suggestions, pixel measurements, and SVG checks.
The report also renders and scores each of the four displayed font suggestions.

The initial browser run read all five lines exactly. Approximate live-text
intersection over union against the source was 0.890 for Research Force heading,
0.722 for its tagline, 0.789 for the curved Lantern heading, 0.696 for Voting
Library, and 0.943 for Wavestead. These are visual matches, not proof of font
identity. Wavestead uses the supplied VAG Rounded substitution reference.
The first suggestion had the highest measured overlap among the four displayed
choices on all five lines. This does not measure exact-font recognition or
rankings outside the displayed shortlist.
An additional manual Maven Pro 600 trial for Voting Library scored 0.619 in
the browser, below Gothic A1 at 0.696. The earlier template benchmark's preferred
substitute did not transfer to this browser fit.

The small Research Force tagline had only about 21% of its source ink covered
by the original selected traced outlines. The recovered text reconstructed the
whole line. This measures the available traced ink as well as selection and
cannot by itself distinguish tracing omissions from selection omissions.

Expanded search initially replaced Arial with DejaVu Sans on that tagline,
slightly reducing measured overlap. The editor now leaves the current fit
unchanged while showing the expanded suggestions. A user can choose a
suggestion to apply it. The current face also remains eligible for comparison.
The fitter's score and the independent pixel metric can still disagree.

## Touching glyph spacing

The previous fitter could only adjust glyphs when their rendered columns
separated cleanly. For supported uppercase text, the fitter now renders glyphs
individually at their kerned positions and tests bounded horizontal shifts.
It keeps the adjustment only when the estimated ink overlap improves.

On the Lantern Voting Library line, the browser-rendered source/text IoU rose
from 0.696 to 0.735 and mean edge distance fell from 1.60 to 1.37 source pixels.
The other four benchmark lines retained their previous IoU. This is a small
fixture set and the change does not establish general font identity.
The updated [visual report](../out/real-browser-spacing-all/review.html) includes
the resulting spacing and candidate comparisons.

## Method and limitations

The source masks use fixture-specific colour thresholds and, for the Lantern
heading, a fixed annular region. They are approximate pixel references.
The isolated text is rendered by Chromium from the actual SVG subtree at
source-pixel resolution. The full-result image also shows nearby artwork and
any remaining traced shapes. Edge distance is the mean symmetric distance
between mask boundaries in source pixels.

The font checkout serves Google Fonts CSS requests locally. Pyodide uses PLATE's
pinned CDN. Installed fonts, browser rasterization and the local font snapshot
can affect results. The source images never leave the browser or local files.
The five lines cover three logos and do not establish general accuracy.
Original font identities are unverified. Live SVG text can require the recipient
to install the chosen font.

## Reproduce

Build the web site and add the current PLATE wheel to `web/dist` as described
in the web build instructions. Use a new output directory. Set
`WAVESTEAD_PNG` to the local source if available, and `GOOGLE_FONTS` to a
Google Fonts repository checkout containing `ofl`, `apache`, and `ufl`.

```sh
cd web
PLATE_COMPARE_MORE=1 PLATE_COMPARE_CANDIDATES=1 GOOGLE_FONTS=/path/to/google-fonts \
  WAVESTEAD_PNG=/path/to/wavestead.png \
  node smoke/real-logo-workflow.mjs ../out/real-browser-new
cd ..
python -m scripts.score_real_logo_workflow out/real-browser-new
```

Use `--case lantern-heading` to run one line. Omit `PLATE_COMPARE_MORE` for
the default search. Omit `PLATE_COMPARE_CANDIDATES` to skip rendering each
suggestion. Keep the output local unless sharing the artwork and
font information is authorized.
