# Editable text milestone

## Combined Research Force export

The [final SVG](../out/research-force-combined-v1/research-force-tagline.svg)
contains both `RESEARCH FORCE` and `INDEPENDENT RESEARCH. ON THE RECORD.` as
live text. The [browser results](../out/research-force-combined-v1/results.json)
record the fitted fonts and confirm that the second download retained the first
run. The tagline rendering was checked against the source. Inter and Helvetica
Neue are referenced by name and are not embedded. The local Helvetica Neue fit
needs a matching installed font for equivalent rendering.

From `web/`, run the combined check with

```sh
PLATE_REAL_CASES=research-force-heading,research-force-tagline \
PLATE_REQUIRE_COMBINED=1 node smoke/real-logo-workflow.mjs /tmp/plate-combined
```

Use the local Google Fonts checkout configured by `GOOGLE_FONTS` when available.
In VectorCraft, the heading was edited to `RESEARCH LAB` and the tagline to
`INDEPENDENT RESEARCH. ON THE RECORD TODAY.` The [saved copy](../out/research-force-combined-v1/vectorcraft-research-force-combined-edited.svg)
reopened with both objects as type layers. VectorCraft resolved Inter and
Helvetica Neue locally before saving. The edited copy is a test artifact, and
the original combined export retains the source wording.

The [portable combined export](../out/research-force-portable-v1/research-force-tagline.svg)
uses Inter and Sawarabi Gothic Regular. Install these fonts before opening
the SVG in an editor that does not load Google Fonts. The browser's rendered
tagline crop scored 0.651 ink IoU, compared with 0.729 for the local Helvetica
Neue version, using luminance above 120 as the ink mask. These scores measure
one crop and do not establish visual preference.

Set `PLATE_OPEN_FONTS_ONLY=1` alongside the combined smoke command to exercise
portable selection. The smoke checks that the chosen families are in the
Google catalog. The catalog includes multiple open licenses, so check each
font's license before redistributing font binaries.

## Replacement safety

The editor inserts text at an existing paint position inside the artwork's
group hierarchy. It checks intervening objects against the original outlines
and the fitted text bounds. It refuses overlapping artwork and groups with
inherited visual effects. Clipped and filtered outlines are refused. A selected
leaf's own transform is included in its measured bounds. The original outlines
remain available when a replacement is refused.
This conservative rule can require selecting a smaller run.

Automatic selection checks the detected ink colour and line geometry. On
white-cornered images it can include white counters sampled inside a selected
letter silhouette. Large white shapes reaching the canvas edge can be treated
as background when choosing the insertion position. These are geometric
heuristics, so inspect the preview for decorative lettering and artwork.
Bulk proposals that fail the safety check are left unselected.
The explicit **Select all shapes in box** action is intended for a wordmark
whose contents the user has inspected. It includes colour fringes and counters
that automatic selection can miss. Deselect artwork before applying.

The nested fixture and Chromium regression exercise paint order, unchanged
surrounding pixels with the lettering removed, font axes, word spacing and
per-character offsets. Run from `web/` with

```sh
node smoke/svg-text-replacement.mjs
```

To produce straight and curved SVG test copies, set
`PLATE_TEXT_FIXTURE_OUTPUT` to a new directory. SVG is the delivery target.
The browser checks live text and text-path serialization. An available SVG
editor can provide an additional manual edit/save/reopen check.

## Substitution evidence

The [reviewed lettering list](commons-lettering-reviewed-v1.json) records a
single visual transcription review of ten Commons wordmarks and their
pixel hashes. The images and source records are in the local validation
collection. These labels do not identify the original fonts.

The existing [blinded review](../out/commons-wordmark-validation-v1/native-all-review.html)
compares the native-search and previous substitutions. The contact sheet
shows substantial limitations on custom lettering. In particular, both
Campagnolo candidates miss the connected script and both SIDI candidates
lose the custom construction. The geometric Garnier alternatives differ
visibly in their letterforms. These observations are a single assistant
review and do not establish independent human preference. Keep mixed-style
breaks user-controlled.

The [shaped rewrite study](SHAPED-REWRITE-FIT.md) uses disjoint known open
font families and freezes choices before evaluating rewritten phrases.
The real-logo workflow and engine performance reports remain separate
because a good crop score cannot establish artwork preservation.

## Milestone results

The [full-artwork run](../out/final-logo-milestone-v10/review.html) produced
live text for the Research Force tagline and Lantern lower line. The heading
replacements were refused because of overlapping artwork. The [Commons run
with explicit whole-wordmark selection](../out/final-logo-milestone-v10/review.html)
produced live text for eight of ten reviewed marks. PETROM and ROMA were
refused. The source-mask scores are approximate and do not measure human
preference. The editor used local fonts and Google Fonts candidates.

All four full-artwork lines were read correctly. Eight of the ten Commons
transcriptions matched OCR exactly. A single reviewer supplied the reference
strings for that set, and the run corrected OCR where necessary. The manual
straight-text browser test passed with download and undo. The bulk test
applied and undid one safe Lantern line. The curved Lantern replacement
remained refused, while the standalone SVG regression verified text-path
serialization.

VectorCraft is available for manual SVG checks. Its Illustrator-like interface
does not establish identical SVG behavior: check text editing, font resolution,
paint order and placement after saving and reopening. Illustrator is unavailable
in the current environment. Native `.ai` delivery is outside this milestone.

## Overlapping lettering follow-up

The [latest local browser exports](../out/overlap-svg-check-v2/) recover the
Research Force and Lantern headings, ROMA and PETROM. The browser run uses
explicit whole-wordmark selection for the Commons cases. Earlier exports
refused PETROM because the bounds of its rotated ellipse were too large.

The editor recognizes opaque shapes matching a uniform canvas color as
possible painted counters and places replacement text above them. It also
allows a small overhang at the edge of a curved selection when the glyph
centre is inside the selection. These are heuristics. Inspect the rendered
artwork and retain outlines when the background or selection is ambiguous.
Rotated ellipses use their exact transformed bounds. When a canvas-colored
shape follows the last selected outline and overlaps the fitted text, the
editor places text above that shape and checks intervening artwork for overlap.

## VectorCraft round trip

The [straight copy](../out/overlap-svg-check-v1/vectorcraft-research-force-roundtrip.svg)
was edited to `RESEARCH LAB` in VectorCraft, saved with SVG text enabled and
reopened. VectorCraft reported an editable type object using Inter at 96.66 pt.
The [curved copy](../out/overlap-svg-check-v1/vectorcraft-lantern-roundtrip.svg)
reopened with a `LANTERN` type layer and retained one `textPath` in the file.
To edit the curved run, click its baseline with the Type tool. Clicking the
glyph face can create a new text object instead. The edited copy
[LANTERNS](../out/overlap-svg-check-v1/vectorcraft-lantern-edited.svg) was saved
with SVG text enabled and reopened as a `LANTERNS` type layer. The Research
Force tagline was still traced outlines in the heading-only export and renders
poorly in the full document.
