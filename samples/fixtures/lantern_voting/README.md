# Lantern voting logo

Jessica supplied the package artwork and explicitly authorized its inclusion in
the PLATE benchmark on 2026-12-19. No MIT/CC0 licence is asserted for the artwork;
permission is for PLATE's fixture/benchmark use. The source is preserved verbatim.

- `source.jpeg`: 1024×1024 original from the package assets. SHA-256
  `a09dc87abf31cfeac6fa5049ac95c21308824115509f6bf749802a72c55db890`.
- `source-rays.json`: 16 ray components measured from that JPEG, before vector
  cleanup. Endpoints/bounds include JPEG antialiasing; they are not exact original
  authoring geometry. Recorded component widths are threshold widths, not the
  final coverage-fitted stroke width (6.65px).
- `clean.reference.svg`: delivered image-specific cleanup: 16 straight rays,
  six clean border stars, repaired circle endpoint, navy lettering, restored R
  foot and transparent exterior/counters with opaque white ballot. **Not native
  PLATE output and not an exact hidden-geometry oracle.** The lettering is still
  outlined. Jessica liked the overall cleanup and requested the final R-foot
  correction; that last correction awaits her visual review.

Run `python scripts/bench_lantern_voting.py`. It keeps native smooth/JPEG, native
source-palette/prepared-alpha, plain VTracer control and manual reference separate.
Interior ink/colour support and alpha probes expose specific failures; they do
not certify complete silhouettes, background removal or editable objects.

Expected text is `LANTERN` (curved) and `VOTING LIBRARY` (straight). These strings
are human annotations for future OCR tests, never injected into the OCR probe.
See [the feature plan](../../../docs/LOCAL-AI-RECONSTRUCTION.md) for the measured
local OCR experiment and the unfinished editable-text/export work.
