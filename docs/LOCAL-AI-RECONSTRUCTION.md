# Optional local recognition and editable text

Owner direction, 2026-12-19: Jessica wants one-shot recognition of the Lantern
logo's objects and editable type strings. Her clarified primary target is **SVG
with the matching font, fitted kerning and text-on-curves**, even without `.ai`.
Native Illustrator delivery is a later export option, not a prerequisite.
This explicitly renews the previously parked AI work. Existing classical-engine
audit evidence and its seven open structural contracts remain unchanged.

## What exists

`vlm.py` names/groups traced shapes through LM Studio. It does not recognize
replacement geometry, recover text or match fonts. `pipeline.run` uses classical
segmentation; the `segmenter` configuration comment is not an implemented SAM
backend. `scene.Node` and `stages.emit` have no text node support.

Native `.ai` saving already occurs in `_illustrator_check.jsx` through Illustrator's
`saveAs` and `IllustratorSaveOptions`. This is test tooling, not a public exporter;
the current interoperability suite does not test editable text. A production
exporter would need to own only its temporary document, preserve the user's open
documents, and verify the saved text objects. Renaming an SVG to `.ai` does not
implement this feature.

The earlier Wavestead artifact demonstrates the supplied-font workflow: one live
SVG text string using VAG Rounded, plus two traced icon paths. That was a per-image
edit, not a feature in PLATE; Cairo ignored the embedded font on this machine.
Consequently Cairo alone cannot certify a future font/text export.

The current virtualenv's Pillow reports RAQM, HarfBuzz and FriBidi unavailable;
`fontTools` is also absent. Do not build a "proper kerning" claim on its basic
text layout. The fitting backend needs explicit shaping support (for example an
optional HarfBuzz/font-inspection stack, CoreText on macOS, or the actual browser
font renderer). This environment check is not a dependency installation.

## First milestone: recover editable text

1. Detect text regions and recognize strings locally. Return source-coordinate
   regions, reading order and measured confidence separately from model claims.
   Start with straight text; detect/finally recover curved baselines for headings.
   Keep the original outlined fallback for each region.
2. Match supplied or installed fonts by rendering candidates against the source.
   This is the local "what-the-font" stage: rank font candidates using the recovered
   string rather than asking a vision model to guess a family name. Begin with
   supplied and installed faces; a broader searchable font catalogue is a separate
   dependency/coverage decision, not an automatic cloud upload.
   Fit size, tracking, kerning, baseline, rotation/curve and colour. Exact original fonts
   may be absent or the lettering may be custom; expose alternatives for review.
   Never silently treat a guessed family as a verified match.
3. Add explicit text/style/baseline scene data and SVG `<text>`/`<textPath>` emission.
   Reconstruct one editable string per line/run, not one text object per glyph.
   Preserve normal font kerning/shaping, then fit measured spacing residuals.
   Use tracking and, where appropriate, per-character `dx` adjustments within the
   same string. Avoid forcing a wrong font to fit by stretching all the glyphs.
   Character offsets need to respect shaped clusters/ligatures and writing
   direction; independently positioned glyph outlines do not satisfy the goal.
   Handle XML escaping, non-Latin shaping, missing fonts and render discrepancies.
   Remove the corresponding traced ink only after region ownership is validated;
   retain overlapped objects and their existing paint order.
4. Provide a confidence/review result: accepted strings, font used, replacements,
   unresolved regions and an outlined fallback. Model confidence alone is not an
   acceptance criterion. Renderer-based geometry checks cannot prove the spelling;
   use independent recognition/review for ambiguous strings.
5. Add optional native Illustrator export. Open the SVG in installed Illustrator,
   verify actual text-frame contents/font/layout, save `.ai`, reopen and verify
   again. Test straight and curved text, named layers, missing-font handling and
   preservation of an already-open unsaved document. Direct native text-on-path
   creation may be needed if SVG import does not preserve editability.

Proposed acceptance case: `LANTERN` as one curved text run and `VOTING LIBRARY`
as one straight run, with source-supported appearance and actual editable text
in SVG. Then verify retention after `.ai` reopening. A correct OCR string alone
does not pass this contract. Measure baseline deviation, line bounds, inter-letter
gaps and rendered glyph silhouettes separately; aggregate image similarity alone
can hide a wrong glyph or uneven spacing. Add known-font straight/rotated/curved
synthetics, tight kerning pairs, missing-font fallbacks and non-Latin shaping
before claiming the automatic workflow works broadly.
Future CLI flags/UI are undecided; none are implemented or advertised now.

## Interactive font discovery and substitution

Jessica's further clarification: help acquire or identify the font, suggest
visually similar alternatives, and fit whichever substitute the user supplies.
This is an interactive matching tool as well as a one-shot reconstruction goal.

Proposed review flow:

1. Select a detected text region (or draw one); correct the recognized string.
   Show the original crop and the reconstructed live text in an adjustable overlay.
2. Rank likely original fonts and similar alternatives with previews of the actual
   recovered words. Keep identity confidence, visual similarity and local font
   availability separate. Search supplied/installed fonts first; an optional font
   catalogue can add source links and clearly identified licence metadata. Do not
   invent an exact original-font identification or a licence for a look-alike.
3. Let the user drop a font file or select a suggestion. **Fit to original**
   optimizes that font's size, weight/available variation axes, baseline/curve,
   tracking and supported kerning adjustments. A deliberately chosen substitute
   is a valid final result, not an error awaiting the inaccessible original font.
4. Expose fine controls after the fit: global spacing and baseline/curve handles,
   then pair/character spacing where needed. Preserve natural glyph proportions;
   a close overall width must not conceal badly stretched letterforms. Keep the
   complete string editable, with spacing data, rather than emitting glyph objects.
5. Offer overlay/flicker and side-by-side comparisons, reset/undo, and explicit
   acceptance. Editing the words or choosing another font triggers a fresh fit.
   Show letterform error separately from placement/spacing error so users can
   judge an imperfect but useful substitute fairly.
6. Export live SVG text with explicit font family/style and fitted layout. Make
   its font dependency clear; distinguish referencing a face from embedding a
   supplied font. Keep an outlined visual fallback available separately. Verify
   the chosen renderer uses the intended font before treating any fit as valid.

No catalogue, font search integration or production matching UI is implemented
yet. Source font names are unknown for the Lantern JPEG. Start evaluation with
known-font synthetic text, then this real logo with user-selected substitutions.

## Second milestone: source-validated object recognition

Ask a local vision model for bounded hypotheses: repeated straight rays, stars,
circles/arcs, lantern, paper, box and text. Use these to propose segmentation,
grouping and geometric constraints **before tracing**. Classical fitting must
measure colour, coverage, holes, supported symmetry and alignment against the
source. Accept better supported fits, retain the classical result on rejection,
and report each decision. A model must not invent hidden rays/letters or smooth
away intentional details solely because it recognizes a familiar symbol.

Keep model runtimes outside core dependencies, inference local and explicitly
enabled, and the current classical defaults byte-stable. Preserve VTracer and
independent test targets. Measure actual inference latency, memory, object/text
accuracy and post-fit errors; naming accuracy is a separate measurement.

## Local experiment, 2026-12-19

- LM Studio had no loaded models and its API server was stopped. Started it on
  `127.0.0.1:1234` only. The already-downloaded `qwen/qwen3.8-27b` failed to load
  at 4096 context (generic runtime error; cause not established). No download,
  successful VLM recognition or inference result is claimed.
- Used the installed macOS Vision OCR through the opt-in
  `scripts/probe_local_text_macos.swift`. On the untouched JPEG it returned
  **ANTERN** and **VOTING LIBRARY**, each with reported confidence 1. This is a
  concrete false-confidence case: the heading lost its first character.
- An **annotated**, source-pixel polar crop (centre 512,512; radius 408→272;
  angles −146°→−34°) makes the curved heading straight. The same OCR then returned
  **LANTERN**, confidence 1. No expected words were supplied to either request.
  This proves the value of layout rectification on this case; automatic arc
  detection, font matching, region replacement, live text and `.ai` export remain
  unimplemented. Mac-only OCR is a diagnostic backend, not a cross-platform claim.

Reproduce with the render environment configured:

```sh
python scripts/bench_lantern_voting.py
swift scripts/probe_local_text_macos.swift samples/fixtures/lantern_voting/source.jpeg
swift scripts/probe_local_text_macos.swift out/lantern-benchmark/heading-unrolled.png
```

Saved local evidence is under `out/lantern-voting/` and `out/lantern-benchmark/`.
The new benchmark measures interior colour/ink coverage and alpha probes, not the
full text/object contracts above. Do not present manual cleanup as recognition.
