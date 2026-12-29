# ROADMAP / TODO

## Current follow-up

- [x] Export the Research Force heading and tagline together as live text and
  check that sequential downloads retain previous runs.
- [x] Open the combined SVG in VectorCraft, edit both runs, save with SVG text
  enabled, and reopen. Both remain type layers with the expected local fonts.
- [x] Compare a portable open-font tagline fit against the local Helvetica Neue
  result. The portable fit scored 0.651 rendered ink IoU versus 0.729 locally.
- [ ] Collect independent visual preferences on the blinded review. Check
  portable fonts in VectorCraft with the matching fonts installed.

## Next 4 moves (2026-12-28 repo review at `84c97da`)

Baseline verified at `84c97da`: `350/350` web unit tests, `1,112` collected `pytest` cases
(`44` passed / `7` expected `xfail` in `test_challenges.py`, `209/209` across the 58 research
test files), `web/dist/` privacy audit `243/243` clean (`0` leaks), and `0` syntax /
undefined-name `ruff` bugs.

### Move 1 — Release & packaging hardening
- [x] **Fix PyPI `sdist` size blocker (`111 MB` → `149 KB`):** added `[tool.hatch.build.targets.sdist]`
  (`only-include` `src/plate`, `pyproject.toml`, `README.md`, `LICENSE`) + PyPI classifiers/keywords
  and `test_sdist_excludes_heavy_web_weights` in `tests/test_packaging.py`.
- [x] **Align CI and Pages deploy workflows:** copied the byte-level `web/dist/` privacy audit into
  `.github/workflows/deploy-web.yml` before `upload-pages-artifact`; enabled `pytest -q -n auto` in
  `.github/workflows/ci.yml` and removed `--exclude src/plate/stages/order.py`.
- [x] **Zero out remaining `ruff` debt:** cleaned all 22 `F401` unused imports and 4 `F841` unused
  variables across `src/plate/`, `tests/`, and `scripts/` (`ruff check` exits `0`).
- [x] **Remove hardcoded `/Volumes/Code/PLATE` paths:** updated `plate.sh`, `README.md`,
  `web/fonts/README.md`, `HANDOFF.md`, and 9 `docs/*.md` files to relative paths.

### Move 2 — Cut browser FontID download size in half (`86.16 MB` → `43.09 MB` FP16 ONNX)
- [x] Added reproducible weight-only FP16 converter `scripts/quantize_fontid_onnx_fp16.py`
  (keeps float32 I/O & compute kernels for universal `onnxruntime-web` WASM SIMD compatibility;
  16-sample cosine parity `mean = 0.99993893`, `min = 0.99983811`).
- [x] Replaced `web/fonts/fontid/embedder.onnx` (`43.09 MB`, `50.0%` smaller; `web/dist/` dropped
  `184.88 MB` → **`141.82 MB`**) and refreshed SHA-256 pins in `web/fonts/fontid-confidence.json`
  and `web/fonts/fontid/references/manifest.json`.
- [x] Verified in Chromium: `found-lines.mjs` produces identical matches (`DM Sans 84%`,
  `Calistoga 80%`, loose box `DM Sans 85%`).

### Move 3 — Web ↔ CLI outlined-lettering grouping parity & curved seal connector words
- [x] Extended `src/plate/stages/text_group.py` to bundle **tilted straight (`±45°`) and circular-arc**
  outlined glyph runs (PCA minor-axis + Kåsa least-squares circle fit) without changing path
  geometry or paint order.
- [x] Exposed `groupText` (`"Group letter outlines"`, default `false`) across `src/plate/web.py`,
  `web/src/protocol.ts`, and `web/src/settings.ts` (+ `tests/test_web_config.py`, `spike/settings.test.ts`).
- [x] Upgraded `mergeArcWordChains()` in `web/src/text-fit.ts` to absorb 1–2 letter bridge words
  (`"OF"`, `"&"`, `"CO"`) lying on the fitted circle between longer seal words.

### Move 4 — Attack closest authored structural targets (`EMBER` & `ORBIT`)
- [x] **Audited `logo_ember_crest` via `challenge_diff` (`expected=51, actual=51, matched=45, split=0, merged=3`):**
  all 3 merges are same-colour touching components (`shield + name-ribbon` Navy, `cheeks + muzzle` Cream,
  `nose + mouth` Navy) — confirmed as the documented `R3` classical colour-only ceiling rather than a
  geometry bug.
- [~] **`ORBIT`** (`expected=34, actual=36, matched=34, missing=0, extra=2, split=0, merged=0`, down from `actual=38, extra=4`):
  `_absorb_radial_gradient_children()` in `src/plate/stages/gradient.py` absorbed `Pink_shape` (`489 px`, `er3 resid=0.30`, `max_diff=0.7`) and `Tan_ellipse` (`244 px`, `er3 resid=0.34`, `max_diff=0.7`) into `Tan_circle_2` (`IoU 0.9983`); only `Navy_shape_3` and the 16 px `Pink_shape` sliver remain as extras.

Updated: 2026-12-19. Latest owner direction: optional local recognition and **editable
SVG text with font matching, curved baselines and fitted spacing**; see the renewed
milestone below. Editable SVG is the delivery target. VectorCraft is available
for editor checks; Illustrator is unavailable in the current environment.

## Next milestone — editable SVG lettering on existing PLATE artwork

Start with the checked-in artwork and the four annotated text regions already
in [`web/smoke/real-logo-workflow.mjs`](web/smoke/real-logo-workflow.mjs).

| Fixture | First release check |
| --- | --- |
| [Research Force](samples/fixtures/research_force_logo.jpeg) | Recover the straight heading and small tagline, including both periods, on the source JPEG. |
| [Lantern Voting](samples/fixtures/lantern_voting/source.jpeg) | Preserve the curved `LANTERN` and straight `VOTING LIBRARY` as editable text while retaining the rays, stars and ballot. |
| [Edge-crossing type](samples/challenges/edge_crossing_type.png) and [authored target](samples/challenges/edge_crossing_type.target.svg) | Check that replacing letters preserves the overlapping disc, its full silhouette and paint order. |
| [PLATE identity](samples/challenges/logo_plate.png) and [ORBIT](samples/challenges/logo_orbit_wordmark.png) | Exercise the outline fallback on custom lettering and check that adjacent strokes, gradients and transparency survive. |

- [x] Add a nested-artwork regression for replacement. Check the exact string,
  font instance, tracking, word spacing and glyph offsets in both manual and
  bulk serialization. Verify neighboring artwork and its relative paint order.
- [x] Check straight and curved text editing in VectorCraft. The straight heading
  was edited, saved and reopened as Inter text. The curved copy reopened as a
  type object and retained its SVG text path. Editing the baseline to
  `LANTERNS` survived save and reopen. See the milestone guide for the workflow.
- [x] Recover the Research Force and Lantern headings as live SVG text. Handle
  canvas-colored counters and small curved-glyph overhangs. The browser run
  also recovered ROMA and PETROM. Exact transformed ellipse bounds and paint
  order for trailing canvas shapes resolved the PETROM refusal.
  Review selections and rendered exports before accepting replacements.
- [ ] Collect independent votes from the existing blinded wordmark review.
  Keep mixed-style breaks user-controlled until independently validated.

The expected strings and the authored geometry support these checks even when
the original fonts are unknown. Reuse the same fixtures to measure fixes.

Historical checkpoint, 2026-11-02: **the classical engine was closed under the
engine-completion spec / R8.**
Every in-scope engine-quality gap (R1–R7, R9) is in a terminal state — **9 FIXED, 11 DOCUMENTED
LIMIT** — with its moving number or pin test named in `STATUS.md`'s per-requirement ledger. The
P1 engine items below (bake-off-driven JPEG/completion/same-colour, and "further robustness"
thin-colour/ring-naming/thin-rect/palette/alpha/scale) are each now marked closed `[x]` or pinned
as a measured limit; what remains open here is out-of-scope by design (OOS-1..5: desktop
Illustrator, live VLM quality, external-tool bake-off entries, the ambiguous PLATE-identity target,
and product/infra). Engine development stops at that boundary.

Final verification (Task 15): **699 passed, 7 expected structural gaps / 0 xpassed**;
full robustness sweep **70/78**, core **36/36**; 24 shipped SVGs preserved; VTracer baseline
present. `STATUS.md` records measurements and all seven remaining challenge failures;
`docs/challenges.md` links each PNG to its independent desired SVG.

Legend: [x] verified done · [ ] remaining · P0 validation · P1 next quality work · P2 product/AI · P3 research.

2026-11-01 logo checkpoint: opt-in JPEG chroma-edge repair (Kiro 13.8) implemented under
`smooth`; SSIM 0.975168 → 0.976148, topology 0 extra/1 missing → 0/0. Default 24 PLATE +
24 VTracer SVGs unchanged. Next: gap-tip ownership before tracing (13.6), then a smoothness
metric (13.5). Some high-zoom bends/joins still need work. Full current validation: `STATUS.md`.

Follow-up: Task 1's floor re-audited at **0.416667 ≥ 0.4** (0.6 stretch still open). Checkpoint
committed as `c036114` on `codex/logo-quality`. Pre-trace gap-tip ownership now removes the
spine overlay knobs (35 → 0 overlay pixels); **13.6 remains open** for the under-bar small-anchor /
donor-connectivity cases and 1–2px-short vertical tips. Full tests **615/7 xfail**, sweep **70/78**,
core **36/36**, all 48 default/control SVGs unchanged. New artifact: `out/research-force/`.

Small-gap follow-up: unique source cores can anchor small regions, and tiny prospective donor
splits can recover a safe subset while retaining every donor connection. Under-bar overlays
141 → 50, logo SSIM .976205 → .977287, anchors 624 → 600, topology 0/0. Tests **622/7 xfail**,
same sweep/default outputs. **13.6 still open** for the remaining 50 overlay pixels and 1–2px-short
tips; two broad cleanup experiments created specks and were rejected. See latest STATUS.

Sharp-corner follow-up: clean-mode reference refinement restores the left vertical tip to the
source position; right tip remains 1px short, under-bar overlays remain 50. Logo SSIM .977287 →
.977355, anchors/topology unchanged. Tests **651/7 xfail**, sweep **70/78**, core **36/36**, all
48 default/control SVGs unchanged. **Task 2's clean-render residual pin is now done**: 14 tests
show scene15/23's three hidden-object misses persist without JPEG damage at all tested denoise
levels. These belong to R2/Task 4, not a proven information limit; Task 1's .6 stretch remains
unmet. **13.6 and 13.5 remain open**. Smooth bake-off effectively flat (.849341 → .849337).

Owner steering: Jessica explicitly allows scope expansion as useful, provided
every addition and remaining item is recorded here and in HANDOFF. At the current
usage limit, finish a verified checkpoint before starting further expansion.

## Renewed owner direction — local recognition and editable text (2026-12-19)

Jessica explicitly reopened local AI object recognition and editable text/Illustrator
delivery. This supersedes the earlier parked-AI/export-declined statements for this
new opt-in work; it does not change the historical classical-engine audit results.

- [x] Add the owner-authorized Lantern voting JPEG, cleaned vector reference and
  source-measured ray annotations to the diagnostic suite. Native JPEG/smooth,
  native prepared-alpha/source-palette and plain VTracer stay separate from the
  manual cleanup. Six regressions cover fixture integrity, matte/paper handling,
  missing/wrong-colour ink, vectors, heading crop and the restored R foot.
- [x] Test a genuinely local OCR path: straight `VOTING LIBRARY` recognized;
  raw curved heading incorrectly `ANTERN` at confidence 1. An annotated polar
  rectification recovers `LANTERN`. This is a prototype, not automatic arc detection.
- [x] Add the interactive website workflow with a selected region, English OCR
  or typed text, system font comparisons, supplied fonts, fit and source
  overlay, manually positioned text on a curve, and live SVG export. Local
  Chromium verified flat and curved runs. Automatic discovery and precise
  original-font identification remain separate milestones below.
- [ ] Recover straight editable SVG text runs with local OCR, source ownership,
  supplied/installed-font matching, layout fitting, kerning/tracking and outlined
  fallbacks. This is the primary product goal, independent of `.ai` export.
- [x] Interactive font discovery/substitution (web OFL + local private verifier):
  likely originals (FontID + 6.9 MB descriptor fusion + atlas verifier,
  **32.6% / 53.0% / 78.0%** unconfounded 264-query OOS vs Adobe-only), offline
  `35,055`-style Adobe→OFL SQLite table (`out/adobe-to-ofl-table/`, **97.9%**
  category match), standalone `variable-finder.html` (**584** OFL variable fonts,
  **105** Serif), in-editor `Match free variable fonts here` (`crop-descriptors.ts`
  with exact `ageRMOSno` moments), `Show overlay` (straight + curved), `word-spacing`,
  `font-variation-settings`, and `Copy Google Fonts <link> (OFL)`.
  *(See `docs/ATLAS-VERIFIER.md`; Adobe-derived caches stay local under `out/`.)*
- [ ] Detect and reconstruct curved baselines; validate editable text-on-path in
  SVG first and then Illustrator. Fit per-character spacing where supported while
  retaining a whole string; correct spelling and a close font are separate checks.
- [ ] Build a document-preserving native Illustrator `.ai` exporter and verify
  actual text strings/fonts after save/reopen. Existing save/reopen test machinery
  is a starting point, not a released exporter or live-text certification.
- [ ] Add bounded local object/primitive proposals before tracing; validate each
  against pixels, holes, colour and ordering. Lantern rays/stars/arcs and pencil
  chain geometry are the first real-artwork cases. Do not promote manual redraws
  as native improvements. LM Studio's existing model failed to load in this run;
  vision-model inference remains unverified here.

Design, source pointers, measured OCR outcome and acceptance criteria:
[`docs/LOCAL-AI-RECONSTRUCTION.md`](docs/LOCAL-AI-RECONSTRUCTION.md).


## New owner-provided diagnostic — 2026-11-19

- [x] Add glossy pencil/chain/cloud JPEG as an immutable benchmark, with the
  separately supplied Gemini redesign as a structural hint. Four native recipes,
  VTracer control, source-measured gradient/edge diagnostics and an independent
  clean vector reconstruction; see `docs/GEMINI-PENCIL-BENCHMARK.md`.
- [ ] Automatic quality remains unresolved on this new case: default recipes lose
  cyan/gold; an explicit palette retains colour but produces 99 flat objects and
  wavy links. Recover coherent smooth fills and source-supported chain geometry.
  Keep the source, clean redraw and Gemini redesign distinct; no exact object
  oracle can be inferred from the simplified redesign. Do not claim the redraw
  is a pipeline improvement or reopen/alter the previous engine audit's evidence.

## Website product follow-up — 2026-11-03

- [x] Local first-use pass: clear PNG/JPG → layered SVG welcome, object/stroke explanation,
  primary picker, real badge example, optional SVG help, mobile layout and collapsed fine tuning.
- [x] Local live preview: retain selected image; re-convert on settings/preset/reset after 350ms,
  serialize work, ignore stale results/errors, preserve transferred source bytes, disable stale
  downloads. Expose smooth/max plus a smooth+2× small-text recipe. Full 838/7 xfail, web 270.
- [x] Published signed feature commit `7378dd0` to main on 2026-11-03 with owner approval.
  GitHub Pages run 41702484129 succeeded; public welcome, presets and example-to-SVG verified.
- [x] Investigate measured browser/native Research Force discrepancy: closed by pre-decoding JPEGs in the browser worker with native `libjpeg-turbo` (`createImageBitmap` + `OffscreenCanvas`, `colorSpaceConversion: "none"`) and passing `source_is_jpeg=True` to `plate.web.convert_bytes`. Browser and native CLI now produce byte-identical SVG (`37` shapes, `343` anchors, `SSIM .977210`, `0` extra / `0` missing; pinned in `web/smoke/jpeg-parity.mjs` + `tests/test_cache_and_watch.py`).
- [x] Local expandable layer/object tree: all 10 demo drawables exposed under their actual
  groups, per-group object counts, keyboard controls, small-tree automatic expansion and
  larger-tree nesting/scrolling. Fixed same-version engine caching using source-keyed wheel
  URLs. Full 841/7 xfail, web 278; owner approved publication (see STATUS for deployment).
- [x] Object/layer selection and highlighting (including direct canvas-click selection), synchronized zoom/comparison (`1× / 2× / 4×`), live recolor / hide-show / delete+restore persisted cleanly into SVG & PNG downloads (`web/smoke/preview-controls.mjs`), and compact welcome header after conversion / for returning users (`data-compact="true"`).
- [x] One-click synthetic example gallery (`badge.png`, `shaded.png`, `overlap.png`, `noisy_badge.png` in `web/index.html` + `web/build.ts`, verified in Chromium). Remaining optional: Research Force case study write-up, SEO pages, factual dated competitor comparison and community demos. No posting is authorized by this backlog alone.
- [ ] Privacy-preserving activation/timing/error measurement, if chosen; no image/filename/SVG/
  layer names/local endpoint URLs or persistent identifiers by default. None added now.

Exact recipes, priorities, rationale and checked sources: `docs/WEB-EXPERIENCE.md`.
This does not reopen the closed classical-engine scope below. PDF/AI exports were declined.


## Immediate handoff priority — conversion quality (2026-10-30)

Jessica asked for the gaps to be made actionable for the next agent, beyond the
Homebrew executable. Packaging is a separate delivery track; resolve any concrete
installation bug already underway, then work this queue. This latest direction
supersedes older statements deferring all engine work to the hosted service.

1. [x] Fixed the sigma-2 opaque-noise cases (seeds 17/204): the auto-denoise blind
   spot was a global `noise_fraction` estimator confounded by edge density. Added an
   `interior_noise_fraction` estimator (median residual among pixels ≥3px from any
   edge) OR'd into the denoise trigger, plus `Config.interior_noise=0.002`. Both
   cases pass; clean art and other noise levels protected by regression.
2. [x] Worked all 15 stress misses: **7 fixed** (sigma-2 noise ×2, half-size markers
   ×4, blur 0.7px ×1) and **8 remaining default-config limitations** (quarter-size
   route/marker ×4, blur 1.2px ×1, low contrast 1/16 ×1, hairline routes 1/2px ×2),
   each pinned by a test. Sweep **63/78 → 70/78**, core **36/36**, 24 shipped SVGs
   byte-identical in that campaign, no gate weakened. These are algorithm/default
   limits, not proven information-theoretic impossibilities; see the Oct-31 audit.
3. [~] Per-object challenge diagnostics DONE (`tests/challenge_diff.py` +
   `tests/challenge_report.py`; surfaces missing/extra/split/merged, silhouette IoU,
   topology, primitive/fill, paint order past the first count mismatch). STILL OPEN:
   incrementally close the seven complex targets using it — patch, storefront, poster,
   EMBER, ORBIT, ROOT and PLATE identity. ORBIT/EMBER are closest to their targets;
   the common blocker is same-colour organic separation and complex-scene gradient
   bands. PLATE identity's exact hidden geometry is ambiguous (document the limit,
   do not invent it). See HANDOFF's gap table and the detailed P1 backlog below.
   Partial progress Oct-31: EMBER **4/7 strokes**, all whiskers independently pass,
   **455→447 anchors**; complete target still xfail.
   - [x] **R7g·1 false split/merge on legitimate overlaps — FIXED (a), verified.** `5692fa9`
     (at HEAD) derives split/merge from the Hungarian assignment; `diff_target(svg,svg)` on identical
     overlapping rects (IoU 0.25) reports 0 false splits. Pinned in `tests/test_challenge_diff.py`.
   - [x] **R7g·2 short curved butt cap — DOCUMENTED LIMIT (b).** The butt cap's flat front span
     (~2.0–2.75px) falls below the 0.75·width = 3.03px gate, so it reads as round; all 24 shipped
     targets use round caps only. Pinned in `tests/test_exposed_curve_refit.py`.
4. [~] Add the 10–20-image redistributable real corpus and broader independent
   alpha/gradient/occlusion/aspect-ratio/stroke/lettering contracts. Add per-case
   exception recording before fuzzing.
   DONE (generated portion): a redistributable, deliberately messy 14-image
   generated-realistic corpus now ships in `samples/real/` via
   `scripts/make_real_corpus.py`; run it as a diagnostic with
   `plate bench samples/real`, per-image numbers in `docs/REAL-CORPUS.md`. It is
   diagnostic only (no structural oracle, no gate). REMAINING: genuine CC0/PD
   drop-ins (slot + manifest ready in `samples/real/CREDITS.md`) and the broader
   independent structural contracts.
5. [ ] Close ICC/gamma colour-management, pre-decode resource limits and expanded
   native Illustrator editing/hidden-object/hole/4× seam/live-shape validation.

Each implementation must add bug regressions, pass full tests before/after, retain
independent targets/VTracer, and show before/after robustness and rendered bench
results. Current baseline: **36/36 core, 70/78 full sweep, 9/16 structural targets**;
the full suite (latest count in STATUS) does not hide the remaining sweep misses (all
pinned) or the 7 structural gaps. The separate hosted-service milestone below remains
unimplemented, not a reason to skip this authorized quality work. The next front is
item 3 (structural targets). Update this queue and HANDOFF as work lands.

## P1 — bake-off driven (do these first; re-run `plate bakeoff` after each and update `docs/BAKEOFF.md`)

An objective bake-off harness now scores PLATE against other tools on a synthetic corpus with
exact ground truth (`plate corpus` + `plate bakeoff`; method and results in `docs/BAKEOFF.md`).
PLATE ranks first under all five weightings, but the bake-off surfaced concrete weaknesses that
are the highest-value next fixes. Re-run `plate bakeoff bo/corpus/images --truth bo/corpus/truth`
after each change; do NOT tune the composite weights to flatter PLATE — fix the weakness.

- [x] **JPEG robustness (R1 — FIXED (a) at the floor + LIMIT (b) for the residual).** JPEG-keyed
  denoise landed (engine-completion Task 1): JPEG-variant scenes 3/10 → 4/10 occluded objects
  recovered (`hidden_completion` 0.33 → 0.42, floor 0.4 pinned in `tests/test_bakeoff.py`). The
  ≥0.6 stretch is unmet because the residual misses are a rect/polygon completion limit, not a JPEG
  bug — pinned as the clean-render floor (Task 2, 14 pins). Engine-complete; no further JPEG work.
- [x] **Outline smoothness metric (Kiro 13.5, done 2026-11-01).** SSIM and edge F1 cannot see
  wobble; the Research Force logo looked fine on both while Illustrator showed lumpy lines.
  `score.smoothness` reports render-vs-reference excess turning per unit outline length (wobble),
  report-only (weight 0). Opt-in `plate-smooth` bake-off adapter. Measured both corpora: synthetic
  plate 0.9942 / smooth 0.9958; real plate 0.9854 / smooth 0.9843 (isolates `real_jpeg_artifacts`
  0.80 from clean 1.000). Six pins in `tests/test_smoothness_metric.py`. Composites unchanged.
- [x] **Narrow gaps near a junction (Kiro 13.6, closed 2026-11-01 as a DOCUMENTED LIMIT).** The
  ownership sub-fix cleared the floating spine knobs (topology 0/0; smoothness 0.9736). The
  residual (~50 under-bar overlay px, right tip ~1 px short) is sub-piece wobble; three broad
  fixes were tried and rejected. Pinned in `tests/test_research_force_logo.py`. R9/Task 13 complete.
- [x] **Same-colour touching objects merge (R3 — DOCUMENTED LIMIT (b), the hard classical ceiling).**
  Investigated (engine-completion Task 7, `.agents/tasks/same-colour-split-investigation.md`): no
  classical concavity/convexity-defect cue splits an abutting same-colour component without inventing
  a boundary absent from the raster. Recovering this needs an ML segmenter (SAM, OOS-5). Pinned by
  raster-contiguity tests on EMBER/ROOT/storefront. This is the engine's hard ceiling, by design.
- [x] **Rect/polygon amodal completion (R2 — FIXED (a) + LIMIT (b) residual).** Free-edge
  line-intersection reconstruction landed (engine-completion Task 4): polygon 2 → 3/10, overall
  32 → 33/57, `hidden_completion` 0.549 → 0.562, composite 0.852 → 0.857; pinned in
  `tests/test_free_edge_completion.py` + `tests/test_bakeoff.py`. Residual rrect near-misses (sharp
  reconstructed quad loses corner rounding, IoU 0.85–0.90) pinned as a measured limit.
- [x] **Browser JPEG decoder parity (web page / Pyodide).** Closed in `web/src/worker.ts` + `src/plate/web.py`: the Web Worker now pre-decodes JPEG inputs via the browser's native `libjpeg-turbo` (`createImageBitmap` with `colorSpaceConversion: "none"`, `premultiplyAlpha: "none"`, `imageOrientation: "from-image"` → lossless PNG + `source_is_jpeg=True`), matching CPython `libjpeg-turbo` pixels `100.0000%` (`max channel diff = 0`) and producing byte-for-byte identical SVG output to the CLI.
- [ ] **Add external tools to the bake-off** (`--external DIR` with `IMAGE.TOOL.svg` exports):
  Illustrator Image Trace, Vectorizer.AI, Inkscape trace. Needs a Mac with those apps; record in
  `docs/BAKEOFF.md`.
- [ ] **Real-image bake-off** (20–30 images, no ground truth): run `plate bakeoff` to check the
  synthetic result is not flattering; structure metrics skip and the composite renormalises.
- [ ] **Extend the corpus generator** (`bakeoff/corpus.py`) with gradients, strokes, text-like
  shapes and shadows so these weaknesses stay visible under scoring.

All of these are tracked by `tests/test_bakeoff.py` (which also asserts the ground-truth SVG scores
perfect structure and a cutout-only tool loses completion credit — the method's own safeguards).

## Browser web page (beta) — between v0.2 (robust-on-real-files) and v0.3 (beyond-flat-colour)

A free, static GitHub Pages site that runs the **unchanged** engine in the browser via Pyodide
(CPython→WASM) in a Web Worker: drop a PNG/JPG, pick a preset/levers, download a layered,
Illustrator-friendly SVG. The image never leaves the device. The CLI stays the source of truth;
batch work and LM Studio naming remain CLI jobs. This goal sits on the roadmap after the v0.2
robust-on-real-files quality queue above and before the v0.3 beyond-flat-colour work below. Spec:
`.kiro/specs/browser-web-page/`; spike measurements in `STATUS.md`.

- [x] Phase 1 spike MET (owner-amended done-definition, `STATUS.md`): engine imports and runs in
  Pyodide, `numpy`/`scipy`/`opencv-python`/`pillow`/`scikit-image` load, every 24-scene conversion
  is well under 60 s, PNG output is byte-identical to the CLI, and every JPEG difference is proven
  decoder-only (the engine run on the exact browser-decoded pixels reproduces the browser SVG).
- [ ] Ship the browser shell from `/web` via the GitHub Pages workflow (beta label, power-user links
  to the CLI and LM Studio naming). The deploy workflow exists; no deploy has been triggered yet.
- [ ] Resolve the JPEG decoder difference — see **Browser JPEG decoder parity** in the P1 bake-off
  list above (Pyodide's Pillow uses IJG libjpeg 9 vs the CPython wheels' libjpeg-turbo). Accepted as
  a documented decoder-only difference for the beta.

## Coverage boundary and quality gates

PLATE is not complete across every meaningful PNG. Its intended launch scope is
logos/icons/diagrams/graphic illustrations, not photographic or painterly image
reconstruction. A successful decode, high render SSIM and correct editable
structure are separate claims. **9/16 authored structural targets pass**; seven
remain strict expected gaps. **24/24 Illustrator workflows and 636 native checks
pass** for the SVGs currently produced; that is interchange validation, not proof
of complete PNG reconstruction. README's coverage table is the public scope.

- [x] Correct actual Illustrator layer import with Adobe namespace markers and
  explicit containers for standalone top-level shapes. Preserve original IDs,
  geometry, stacking, gradients, nested groups and existing-document state.
- [~] Add a representative, redistributable 10–20-image real-artwork corpus,
  tagged by artwork family and difficulty; report per-image failures, not just
  aggregate scores. Independent authored fixtures remain the structural oracle.
  DONE (generated portion): a 14-image generated-realistic corpus ships in
  `samples/real/` (`scripts/make_real_corpus.py`) with a committed per-image
  diagnostic table in `docs/REAL-CORPUS.md`; it is diagnostic only, so the
  independent authored fixtures in `samples/challenges/` remain the structural
  oracle. REMAINING: genuine CC0/PD drop-ins per `samples/real/CREDITS.md`.
- [x] Explicit static PNG decode matrix: all 15 legal colour/depth combinations,
  ordinary/Adam7 rows, tRNS/palette alpha, packing/filter/IDAT cases, exact 16-bit
  transparency, equivalent-encoding traces, hidden RGB, EXIF and selected malformed
  streams. Fix dropped 2/4/16-bit gray and 16-bit RGB keys; normalize all 16-bit
  channels consistently. See `docs/PNG-COVERAGE.md` (111 new cases).
- [x] Document and test current sample/metadata policy: nearest 8-bit reduction,
  EXIF once, ICC/gamma metadata without colour transformation, APNG default/first
  image only. This is not a colour-managed appearance guarantee.
- [ ] Broader PNG colour/robustness work: colour-managed sRGB normalization with
  wide-gamut/grayscale ICC and gamma fixtures; more malformed/chunk/fuzzing cases
  and explicit pre-decode resource limits. Animation reconstruction is outside
  the static-SVG scope. Distinguish decoding from intended display appearance.
- [x] Initial independent scale/rotation/noise/blur/contrast sweep: 78 cases across
  two authored scenes, 36 core + 42 stress, normalized per-object silhouettes,
  topology, detail recall, colour, primitives/anchors and editable strokes, plus
  both-background SSIM. Reproducible input seeds and JSON/HTML evidence. Fix small
  isolated novel-colour loss: core **24→36/36**, full **48→63/78**. See `docs/ROBUSTNESS.md`.
- [x] Worked the 15 measured stress misses: sweep 63/78 → 70/78. 7 fixed (sigma-2
  noise, half-size markers, blur 0.7px); 8 remain default-config failures (quarter-
  size route/marker, blur 1.2px, 1/16 contrast, 1/2px routes), each with measured
  evidence and a pin test, without a proof of impossibility. The .90 per-object coverage gate and all other gates were
  preserved; no shipped SVG changed. Mild-noise denoise detection was the sigma-2 fix.
- [ ] Expand sweeps to real artwork, aspect-ratio extremes, gradients/occlusion
  interactions and more independent geometry. Add per-case exception recording before
  fuzzing. The current two disjoint scenes are not a universal scale/noise guarantee.
- [ ] Broaden meaningful graphic-feature coverage: soft/varying alpha and shadows;
  clamped/nonlinear/elliptical gradients; branching/same-colour decomposition;
  other stroke caps/joins/dashes/widths; lettering and complex completion. Existing
  seven independent gap contracts remain active; inherently unobservable hidden
  geometry must be documented rather than promised as recoverable.
- [ ] Extend native checks to direct gradient-stop edits, isolated hidden shapes
  and compound holes, 4× seam checks and live-shape controls. Linear and radial
  gradient import are covered by the current 24-case suite; live widgets are not.
- [ ] Before broad beta quality claims, publish results by supported artwork
  family, explicit limitations and representative real inputs. Require the
  applicable structural/topology/detail gates and both-background fidelity floors
  to pass for each claimed family. No finite fixture set certifies every PNG.

These validation gates refine the intended product claims. The immediate quality
queue above reflects Jessica's latest direction; the earlier service-first plan
is retained below as a separate product milestone. Photos/textures, exact original
fonts/live text and arbitrary hidden authoring geometry are not launch guarantees.

## Separate product milestone — hosted service (unimplemented)

The product design is a classical hosted service; it is separate from the immediate
quality queue above. [docs/AUDIT.md](docs/AUDIT.md) records the earlier audit and
[docs/SERVICE.md](docs/SERVICE.md) records the product design. Service code is not built.

- [x] Fix low-valued 16-bit PNG normalization; cover zero/dark/full range, both byte orders and legacy Pillow integer-PNG decoding.
- [x] Return a nonzero batch exit status on any failure; retain valid outputs, summarize totals, and cover successful/mixed/all-failed/empty batches.
- [x] Review the existing output-error handler; its permission regression passes. It is included in concurrent release commit `dceaae2`.
- [ ] Build upload → queued, isolated worker → preview/download with explicit byte,
  dimension, time and memory limits; working-size resize is not a decode limit.
- [ ] Add accounts, race-safe daily quotas, anonymous abuse controls, ownership and expiry.
- [ ] Add verified/idempotent Stripe webhooks and supporter entitlement lifecycle.
- [ ] Choose deployment/auth, add container/CI/monitoring and measure worker capacity.
- [ ] Complete Illustrator validation and a representative real-image corpus before beta claims.

Audited baseline full suite: **541 passed/7 xfailed**, including the output-permission and
packaging regressions, 19 audit-bug cases, 26 headless Illustrator/layer cases and
111 PNG-matrix cases and the expanded robustness regressions. See STATUS for the
latest post-change count. Nine of 16 authored structural targets pass;
all 16 meet light/dark fidelity floors. Do not lower contracts to clear the hard tail.

## Done

- [x] Classical pipeline, primitives, containment/completion, named layers, CLI, metrics, bench/report and VTracer comparison.
- [x] Real LM Studio naming/grouping run, beyond mocks; earlier hardware run used `qwen/qwen3.8-27b`. Naming quality and latency remain open below.
- [x] Linear/radial gradient detection and live SVG gradient fills. `shaded`: 5 objects, 1 radial gradient, SSIM 0.9557. Complex occluded gradients remain open.
- [x] Fixture infrastructure: 15 current-behaviour controls and 16 PNG/desired-SVG challenges, including four compositions with 44–64 objects, three original complex logos with 34–56 objects, and the actual 11-object PLATE identity. Generators: `scripts/make_controls.py`, `scripts/make_challenges.py`, `scripts/make_complex_scenes.py`, `scripts/make_logo_challenges.py`, `scripts/make_plate_brand.py`.
- [x] Interior-text control (`t5_text_on_shape`) and edge-crossing lettering challenge (`edge_crossing_type`). Both pass; semantic text grouping/OCR remain open.
- [x] Geometry safety: score the full primitive footprint and validate completion containment before restoring observed pixels. Six regression cases in `tests/test_geometry_validation.py`; poster footer and storefront pavement stay rectangular. All eight original sample SVGs unchanged.
- [x] Thin details and continuous branches: all 18 gauge ticks survive, both panel signal routes are continuous, and 3/5/7px curves remain attached to seeded heads. Repeated stable colours can seed a narrow line even when edge dilation removed every flat pixel; gradient ramps and explicit palettes are protected.
- [x] First editable-stroke implementation: unbranched near-constant-width curves emit open paths with source-scaled width and round caps/joins. Endpoint continuation is restricted to supported later-painted circles. `stroked_route` now passes its independent target (15.5px fit within 16±1px, 4 objects, 25 total anchors). Disable with `--set strokes=false`.
- [x] Straight round-cap recovery from paths and primitive approximations, using antialias/alpha coverage and competing rectangle/ellipse fits. Panel: all 18 ticks and four screw slots pass independent stroke contracts, **24/27 strokes**, anchors **303→259**, SSIM **0.9854→0.9862**. Patch solar cells, storefront paving joints and ROOT name rules also recover as strokes. Square ends, taper and genuine ellipses remain protected.
- [x] Full instrument-panel target: **59 objects / 27 strokes / 249 anchors / SSIM 0.9864**. Recover the three hidden needle terminals using contact, relative T-junctions, free-cap fitting and visible-source validation. Apply paint constraints only for accepted fits; merge the redundant chassis island with safeguards for earlier overpainting. All other benchmark SVGs remain byte-identical to the preceding run.
- [x] Complete thin closed circles/ellipses become native editable strokes. ROOT outer seal independently matches its target: **2→3 strokes, 610→559 anchors, SSIM 0.9806→0.9830**. Full-disc silhouettes, cutouts and thick/nonuniform rings are protected; interrupted loops remain open work.
- [x] Preserve unresolved alpha-contour pixels: a 5px circle improves from four objects/26 anchors to one editable circle/four anchors, SSIM **.9929→.9996**. Restore ORBIT motion curves after polygon snapping; preserve square-ended U and opaque primitives. Seven new regressions; donut SSIM **.9864→.9939**, ORBIT **.9787→.9811**. ROOT now has 51 objects/522 anchors; same-colour decomposition remains unmet.
- [x] Preserve holes containing mostly opaque artwork when a clear transparent core remains. ORBIT's front path now has one hole instead of four false holes; isolated geometry IoU **.1503→.8630**, anchors **603→600**, white/dark SSIM **.9812/.9882**. Fully opaque covers and thin fringes stay protected. Editable ellipse fitting still needs cleaner gradient-crossing segmentation.
- [x] Pool supported interrupted ellipse fragments. ORBIT's mint back orbit now passes its independent target alongside the front orbit, including paint order: **60→57 objects, 4→5 strokes, 539→500 anchors**, SSIM **.9816/.9889**. Both-terminal T-junctions, source coverage and hidden-pixel checks protect narrow/background gaps; visible ownership stays disjoint and reindexed. Twelve new regressions.
- [x] Pool a long visible curve and its small exposed cap under a proven later closed stroke. ORBIT's upper highlight now passes alongside its other six strokes and radial core: **45→44 objects, 352→345 anchors, SSIM 0.9846/0.9925**. Source core/gap checks and explicit occluder paint constraints protect earlier artwork; 22 new cases. Two long fragments, arbitrary covers and unknown ordering remain open.
- [x] Recover a short stable-width curve clipped by a known later native closed stroke. Bounded free-boundary cubic fitting restores ORBIT's lower cream highlight: **5→6 strokes, 357→352 anchors, SSIM .9844/.9923**. Exposed caps, flat-cap source evidence and unsupported gaps are protected; eleven regression cases. Disconnected/two-hidden-cap curves and unknown ordering remain open.
- [x] Recover disconnected affine radial bands around an existing seed with a shared source-colour model, supported full circular geometry and hidden-pixel coverage. ORBIT: **57→45 objects, 500→357 anchors, SSIM .9843/.9922**. Preserve flat/noisy craters and gradient-backed foreground holes; nine new regression cases. Nonlinear/clamped/elliptical ramps remain open.
- [x] Shared gradients behind supported occluders when fragments independently complete to matching primitives. The badge passes its target: 5 objects, 1 full radial disc, 20 anchors, current SSIM 0.9924. Shared linear/radial fits, incompatible colours/geometries, unsupported gaps and source scaling have regressions.
- [x] Pool disconnected free-boundary arcs and occluder components without joining their tangents. Same-colour siblings merge only after a supported shared primitive fit. `edge_crossing_type` now passes unchanged: 7 → 5 objects, 55 → 36 anchors, SSIM 0.9914 → 0.9931. Original samples and all VTracer outputs remain byte-identical.

## P1 — quality work, in implementation order

Each change needs a focused regression, before/after tests, and rendered `plate bench`
results. Retain VTracer as the control and keep target SVGs independent of PLATE output.

1. [x] **Preserve isolated thin details during segmentation.** `stages/segment.py` now restores near-palette cores only in components without flat seeds, vetoing explained antialias blends. All 18 gauge ticks survive, with ≥80% coverage both in segmentation and emitted SVG. `tests/test_segment.py` protects several widths/orientations, speckles, transparency and false outlines. Existing circle-stack regression remains green.
2. [ ] **Complete stroke coverage.** Round-capped straight marks, open curves, aligned hidden straight terminals, closed loops across crossings and supported interrupted ellipses are implemented. Both ORBIT orbital ellipses pass independently: **7/7 strokes**, 44 objects/345 anchors. The panel passes **59 objects/27 strokes**; ROOT outer seal passes (**9/32** total strokes). Both ORBIT highlights now pass beneath the gold loop. Next: EMBER's missing strokes, ROOT's inner ring joined to same-colour leaves (requires decomposition), non-leaf/non-sibling fragments, opaque counters, branched networks and other caps/joins. Preserve full discs, cutouts and real openings; verify Illustrator stroke editability.
3. [ ] **Extend shared gradients to harder occlusions.** `gradient_badge` and ORBIT's affine radial-circle band recovery are fixed. Nonlinear/clamped and general elliptical ramps remain open. The patch's detector omits outer/clamped bands and already absorbs its third crater into a gradient region; joining only the two gradient fragments leaves internal band edges in the fit. Recover coherent bands while retaining hard-edged craters, then use pooled free boundaries for the planet and recover the hull's linear gradient. Keep `twin_gradients` separate and `discrete_palette` at zero gradients. Conic/mesh gradients and focal-point fitting remain later work.
4. [ ] **Extend completion to complex letters, bars and ribbons.** Disconnected contour pooling and flat-sibling merging are implemented; `edge_crossing_type` passes with a full disc and 5 objects. Patch/poster completion remains open, including candidate selection when unrelated objects share a palette colour. Preserve relative T-junctions and containment/hidden-area safeguards. Geometric completion can improve independently of OCR.
5. [x] **Reduce chained-completion drift.** `occlusion_chain` passes: the back disc recovers to (145.1,160.1) r94.6 vs target (145,160) r95 (drift 3.5px→0.1px). Fix: `complete.evaluate` relaxes the occluder-coverage floors only for a primitive fit with RMS ≤ 0.5·tol, so the correct circle is no longer beaten by a boundary-hugging Bézier bridge. `overlap` <1px and `stack3` retained. Commit `ca92bbd`.
6. [x] **Preserve compound-path topology.** `perforated_plate` passes: the blue path is one component with three holes and the gold island is separate. Fix in `order._silhouettes` — re-open a hole-filled region that is predominantly transparent (a real perforation) instead of keeping a floating island's footprint as the shape colour; mostly-opaque fills (shape behind another) are untouched. Commit `ccd6188`. Still open for this theme: overlapping rings and soft alpha edges.
7. [ ] **Improve primitive/curve decisions and corners.** Full-footprint validation is fixed; rounded corners, sharp stars, outlined letters and polygon cleanup remain. Evaluate candidate ranking/corner constraints; merge bevel vertices <3px apart and investigate optional angle/symmetry cleanup. Validate `complex_storefront` and `complex_event_poster`. Poster SSIM is now 0.9715, but object structure still fails its target.
8. [ ] **Expose partial structural progress.** Extend challenge diagnostics beyond the first count mismatch: report missing/extra/split objects, per-object silhouette error, holes, primitive/fill types and paint order. Keep integrity/fidelity checks active for expected gaps. Promote a strict expected failure only when its independent target is met; do not refresh targets from output or loosen contracts to conceal failures.

Complex logo targets are now available, with fidelity checks active on both backgrounds:
EMBER **51 target / 51 actual**, but shield full-silhouette IoU is only 0.8383
(4/7 strokes now recovered; all four whiskers pass independently);
ORBIT **34 / 44**, with compound-emblem/ambiguous-patch fragmentation despite the recovered radial core and all seven strokes; ROOT **56 / 51**, with
**9 of 32** intended editable strokes recovered. Use these alongside the existing
scenes for completion, compound paths, gradient separation and stroke work.

The instrument panel is the first passing large composition (**59 / 59**, 27 strokes).
Three complex scene targets remain unmet: patch **45 target / 72 actual**,
storefront **64 / 73**, poster **44 / 83**. Restoring details can
expose additional visible fragments; their completion/merging remains open. Better SSIM alone does
not complete these tasks. See the current-gap table in `STATUS.md`.

## P0 — hardware and real-artwork validation (alongside P1)

- [x] **Automated Illustrator import/edit/AI roundtrip.** Opt-in `python -m plate.illustrator --output NEW_DIRECTORY`; the full 24-image corpus passes 636 checks in Illustrator 30.8.2. Native names, layers/groups, geometry/order, strokes, linear/radial fills and independently checked edits survive. All render SSIMs ≥.9928. Details: `docs/illustrator-checklist.md`.
- [x] **Actual Illustrator layers.** `i:layer="yes"` in Adobe's 10.0 namespace imports real named layers directly. Standalone roots use layer containers; nested semantic groups remain groups. All 24 render identically before/after; layer names/order and object membership are checked explicitly. Raw imports and AI reopening pass without native postprocessing.
- [x] **Existing-document preservation.** A separate-call native probe verified that the normal runner preserves an already-open copied AI with unsaved changes, marker geometry/colour, active document and interaction setting. Only owned test documents close. Evidence: `/tmp/plate-illustrator-preservation/preservation.json`. An earlier nested wrapper timed out without a visible dialog; cause remains unidentified.
- [ ] **Remaining Illustrator validation.** Live-shape widgets, direct gradient edits, wider opacity/blend inputs, native hidden-shape/hole isolation and high-zoom seams. Inspect app state after any timeout before retrying. The full 24-case run and post-fix preservation test completed normally.
- [~] **Real-world corpus.** Gather 10–20 logos, clipart and scans in `samples/real/`; run `plate bench samples/real` and record failures. Current benchmark results are synthetic. DONE (generated portion): a redistributable, deliberately messy 14-image generated-realistic corpus now ships in `samples/real/` (`scripts/make_real_corpus.py`); run `plate bench samples/real`, per-image results in `docs/REAL-CORPUS.md`. Diagnostic only, no gate. REMAINING: genuine CC0/PD drop-ins (slot + manifest ready in `samples/real/CREDITS.md`).
- [x] **Real VLM quality/performance.** Connection/naming/grouping work; batched numbered contact-sheet naming (`BATCH_SIZE = 16` in `src/plate/vlm.py`) replaces 1-request-per-shape calls (~10× fewer local LM Studio requests, verified in `tests/test_vlm.py`). Live latency re-benchmark on LM Studio hardware remains optional.

## P1 — further robustness (all terminal — engine-completion R7, Tasks 9/10/11)

- [x] **R7a thin-colour / hairline discovery — DOCUMENTED LIMIT (b).** A 2px fully-antialiased mark
  has no stable colour core (admitted at ≥3px); forcing it needs lowering the admission gate, which
  the route pins prove regresses shipped art. Pinned in `tests/test_segment.py` + the hairline-route
  floors in `tests/test_robustness.py`. (Panel routes / seeded-head branches already regression-covered.)
- [x] **R7f ring / compound-path semantic naming — FIXED (a).** Classical `name.shape_word` names an
  even-odd two-subpath annulus "ring"; `t3_ring` → "Red ring" with byte-identical even-odd topology.
  Pinned in `tests/test_controls.py`.
- [x] **R7b thin occluded rectangles — FIXED (a).** Corrected the pixel-boundary (interior-coverage)
  evaluation in hidden-area validation (not the `_occludes` threshold); an 8–16px occluded bar now
  completes to one `<rect>`. Pinned in `tests/test_free_edge_completion.py`.
- [x] **R7c palette pressure >64 colours / k-means — FIXED (a).** Added `scripts/make_mosaic.py`; the
  k-means path recovers a 130-colour mosaic when the budget is raised (73/130 at `max_colors=96`,
  113/130 at 130). Pinned in `tests/test_segment.py`.
- [x] **R7d nonuniform / soft alpha + shadows — DOCUMENTED LIMIT (b).** One flat opacity cannot match
  two backgrounds (feathered disc SSIM 0.856 white / 0.721 black); extending the silhouette below the
  alpha≥128 contract breaks the 24 SVGs. Added `scripts/make_soft_alpha.py`; pinned in `tests/test_inputs.py`.
- [x] **R7e scale consistency — DOCUMENTED LIMIT (b).** Measured work_size gradient floor: `gradient_badge`
  loses the ramp at work_size=200 (per-step dE 17–60 vs `grad_step_de` 14), consistent at ≥250; the
  1×/2× source rescales are scale-consistent. Pinned in `tests/test_gradient_bands.py`.

## P2 — optional naming/grouping and text

Current architecture: classical CPU geometry, no GPU/heavy ML; VLM naming/grouping
is optional and off by default. Jessica explicitly renewed recognition and
editable-text work on 2026-12-19; see the new milestone above. Older parked items
remain historical scope decisions, not a prohibition on this authorized work.

- [x] Improve optional VLM naming/grouping latency via batched contact-sheet requests (`src/plate/vlm.py`, `tests/test_vlm.py`) without changing geometry.
- [x] Text detection/grouping: opt-in `--group-text` (`src/plate/stages/text_group.py`) bundles collinear same-colour outlined letters into named `Text group` layers without altering geometry or default contracts. Browser shell adds `mergeArcWordChains()` (`web/src/text-fit.ts`) for multi-word circular seal auto-discovery.

## P2 — product

- [x] `plate trace --open` for Illustrator on macOS (`src/plate/cli.py`); `plate watch DIR` landed.
- [ ] PDF/AI export via an appropriate exporter (`--format pdf`); verify imported editability. (Declined for web scope.)
- [x] Segmentation disk cache `.plate-cache/` keyed by image hash and configuration (`src/plate/cache.py`, `--cache`).
- [ ] Package/release `plate-svg` (`GitHub Actions CI` running web + Linux pytest + Cairo rendering + `web/dist` privacy checks landed in `.github/workflows/ci.yml`).
- [x] Pre-commit/ruff configuration and type checking (`[tool.ruff]` in `pyproject.toml`, `.pre-commit-config.yaml`, CI `ruff check` + `tsc --noEmit`).

## P3 — research / docs

- [ ] Compare with Illustrator Image Trace and Vectorizer.AI using `docs/METRICS.md`; publish a README table.
- [ ] Document prior art and measured results in a write-up.

## Commit policy

The Git repository already exists. Never commit or push unless Jessica asks.
Preserve existing staged and unstaged work; inspect `git status` before editing.
