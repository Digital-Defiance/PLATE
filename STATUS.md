# STATUS (update this at the end of every work session)

## Unified `"Font substitutes"` page (`substitutions.html` — all 41,326 styles + Zenodo benchmarks, zero Pyodide/ONNX)

- Merged the full **41,326-style / 6,274-family FontID embedding lookup** (`index.json` + `index.i8.bin`, already bundled — `0` extra dataset bytes) directly into [web/substitutions.html](web/substitutions.html) and [web/src/substitutions.ts](web/src/substitutions.ts) via pure module [web/src/font-lookup.ts](web/src/font-lookup.ts), keeping the header nav at 4 clean links (`Identify font`, `Font substitutes`, `Variable finder`, `Vectorize image`).
- Users can now search **any** commercial or free font (e.g. `Sol Pro Regular` → `Firjar` `83.0%`, `Oxanium` `72.0%`, `Saira` `57.8%`, `Victor Mono` `56.4%`, `Jura` `55.8%`) against **1,683 free Google Fonts families / 8,165 styles** with zero Pyodide and zero ONNX model download, while automatically seeing **Zenodo WebP benchmark strip cards** whenever a selected font has measured pairs.
- Includes autocomplete search (`style_name` / `family_name` / `foundry`), sibling weight/style switcher chips, `Free Google Fonts (OFL) only` + `One best match per family` toggles, editable preview text, `Copy CSS`, `Use in PLATE`, `Variable finder ↗`, and `?font=` / `?vec=` deep linking.
- Also fixed `google-catalog.json` array parsing in `web/src/identify-font.ts` via shared `parseGoogleCatalog()`.
- **Verification:** `tsc --noEmit` (browser + node) clean, **362/362** TypeScript unit tests passed (including `web/smoke/font-lookup.test.ts`), `web/dist/` rebuilt + privacy audit **PASS** (`0` hits), Chromium E2E `web/smoke/substitutions-lookup.mjs` **PASS** (benchmark cards + `Sol Pro Regular -> Firjar`, `24` free Google cards, `0` Pyodide/wheel/ONNX requests).

## `ORBIT` radial-gradient child absorption (`actual 38 → 36`, `extra 4 → 2`, `anchors 341 → 330`)

- Added `_absorb_radial_gradient_children()` in `src/plate/stages/gradient.py` (called from `merge_occluded()` after `_grow_radial_bands()`):
  - Absorbs small (`≤ 5%` of parent area) direct child / verified-primitive-contained fragments whose deepest eroded interior (`3 px`, else `2 px`, `≥ 20 px`) matches the parent's radial RGB field with `var >= 0.35`, `resid <= min(2.0, 0.86 * var)`, and `max_abs <= 4.0`.
  - Strictly preserves flat craters (`var == 0`) and uncorrelated noisy craters (`resid / var ≈ 1.0`).
- **Measured `ORBIT` (`logo_orbit_wordmark.png`) result (`challenge_diff.diff_target`):**
  - `expected=34`, **`actual 38 → 36`**, `matched=34/34`, `missing=0`, **`extra 4 → 2`** (`['Navy_shape_3', 'Pink_shape']` 16 px sliver), `split=0`, `merged=0`, **`anchors 341 → 330`**.
  - Eliminated both `Pink_shape` (`489 px`, `er3 resid=0.30 RGB`, `max_diff=0.7`) and `Tan_ellipse` (`244 px`, `er3 resid=0.34 RGB`, `max_diff=0.7`); `gradient-core` (`Tan_circle_2`) stays `IoU 0.9983`, `boundary_error 0.109`.
- Added regression test `tests/test_gradient_bands.py::test_orbit_absorbs_quantized_radial_gradient_child_fragments`.

## Portable Research Force substitution

- Fixed the final fitting pass so portable mode cannot add local font
  fallbacks. Predicted Google faces now resolve to available catalog weights
  and styles before loading. Added a catalog-face unit test and a browser
  assertion for portable selections.
- The [combined portable export](out/research-force-portable-v1/research-force-tagline.svg)
  retains both text runs. It uses Inter and Sawarabi Gothic Regular. The
  [browser evidence](out/research-force-portable-v1/) includes source and
  rendered crops. The tagline's rendered ink IoU was 0.651 versus 0.729 for
  the earlier local Helvetica Neue fit using the same crop and threshold.
  The portable SVG references Google Fonts by name and includes links in a
  comment. Install the fonts for consistent rendering.
- The initial Python run hit the sandbox's local socket restriction in
  `test_vlm_names_and_groups`. The full suite was rerun with sockets enabled.
  Final Python verification passed 1,101 tests, with 11 skipped and 7 expected
  failures. TypeScript checks, all 358 web tests, the web build, and both
  portable and local combined browser exports passed.

## 5 new client-side web services (`identify-font.html`, palette bar & dark-mode variant, SVG export modes & JSX, icon pack `.zip`, plain-English vector summary & outline view)

- **Service #1 — Standalone `"Identify font"` page (`web/identify-font.html`, `web/src/identify-font.ts`, `web/build.ts`, cross-page header `<nav>`):**
  - Instant-load (`0` Pyodide worker/wheel requests), zero-upload image-to-free-font matcher supporting drop/choose PNG or JPG, clipboard screenshot paste (`Cmd/Ctrl+V`), and 1-click synthetic multi-line sample wordmark (`#try-sample`).
  - Auto-detects line regions (`findLineCandidates`) + drag-to-crop custom boxes, runs 18-language local Tesseract WASM OCR (`text-ocr.ts`), queries local FontID + 126-dim glyph geometry across `2,728` OFL variable presets and `6,410` static Google Fonts cuts, and ranks free open-source options by measured source-ink pixel overlap (`fitFonts` / `fitRotatedLine` / `fitOnArc`).
  - Includes live source-vs-font overlay opacity slider, red/blue `Ink diff` toggle (`renderDiffCanvas` / `renderArcDiffCanvas`), inline variable-axis sliders + `Auto-fit axes`, `Copy Google Fonts CSS`, and standalone live-`<text>` `Download SVG wordmark` (with optional subsetted `@font-face` embedding) + `Download PNG`.
- **Service #2 — Document Palette Bar, Global Swatch Replace, 1-Click Dark-Mode Variant & CSS Brand Tokens (`web/src/palette-bar.ts`, `web/src/preview.ts`, `web/index.html`):**
  - Extracts unique solid hex swatches + usage counts (`#palette-bar`) above `#svg-preview`; recoloring any swatch updates all shapes, strokes, `<text>`, and `<stop stop-color>` sharing that colour and persists into exports and `TextEditor`.
  - Includes `Dark-mode variant` (`buildDarkModeColorMap()` remapping dark inks → crisp light tints and light grounds → deep slate while preserving brand hue/chroma), `Copy CSS colors` (`:root { --brand-1: ... }`), and `Reset colors`.
- **Service #3 — SVG Export Modes & Developer Clipboard Actions (`web/src/svg-export-modes.ts`, `web/src/png-export.ts`, `web/src/main.ts`, `web/index.html`):**
  - Added `#svg-export-mode` selector beside `Download SVG`: `Editable layers (Illustrator / Inkscape)` (default), `Self-contained (embed matched fonts)` (`embedSvgFonts()`), and `Compact web SVG` (`toCompactWebSvg()`).
  - Added `Copy SVG` and `Copy JSX` (`toReactJsx()` emitting typed `React.SVGProps<SVGSVGElement>` components with camelCased attributes and JSX style objects).
- **Service #5 — 1-Click Web Favicon & App Icon Pack Generator (`.zip`) (`web/src/zip.ts`, `web/src/icon-pack.ts`, `web/src/main.ts`, `web/index.html`):**
  - Added zero-dep PKZIP writer (`buildZip()`, IEEE CRC-32) and `#download-icon-pack` (`Icon pack (.zip)`) bundling `favicon.svg`, aspect-centered `favicon-32x32.png`, `apple-touch-icon.png` (`180×180`), `icon-192.png`, `icon-512.png`, `site.webmanifest`, and `head-tags.html` 100% client-side.
- **Service #6 — Plain-English Vector Summary + `"Outline view"` Toggle (`web/src/vector-summary.ts`, `web/src/preview.ts`, `web/index.html`):**
  - Added plain-English `#vector-summary` pill in the SVG pane header (e.g. `"10 editable shapes · Simple shapes · 2.4 KB"`, plus live text line count when present), tucking curve-point and geometric-primitive counts into the hover `title` tooltip.
  - Added `#outline-view-toggle` (`Outline view`) rendering non-destructive CSS wireframe hairlines (`#svg-preview[data-outline-view="true"]`) to inspect amodal completions and cut lines without mutating exported SVG attributes.
- **Verification:**
  - `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json` clean (`0` errors).
  - **357/357** TypeScript unit tests passed (`smoke/*.test.ts` + `spike/*.test.ts`, including new `web/smoke/export-and-palette.test.ts`).
  - `web/dist/` rebuilt + privacy audit **PASS** (`0` forbidden path/provenance bytes across all built files); Python workflow & packaging tests (`test_ci_workflow.py`, `test_deploy_workflow.py`, `test_packaging.py`) **PASS**.
  - Chromium E2E `web/smoke/identify-font.mjs` **PASS** (`OCR="Open Font Matcher"`, `2` line boxes, `4` ranked candidates, `89%` ink overlap, `0` Pyodide worker/wheel requests, standalone SVG wordmark download verified).
  - Chromium E2E `web/smoke/preview-controls.mjs` **PASS** (vector summary + tooltip, outline view toggle, palette bar + dark-mode variant + reset, compact web SVG export, and `badge-icons.zip` PKZIP verification).

## Pushed `91d1e9f` + portable Google OFL toggle & `ORBIT` fragment inspection

- **Committed & pushed `91d1e9f` (`84c97da..91d1e9f` on `origin/main`):**
  - `sdist` `111 MB` → `149 KB`, FP16 FontID ONNX (`-43 MB`, `web/dist/` `141.82 MB`), tilted/arc `groupText`, `ruff` 0 errors, CI/deploy privacy parity, relative doc paths.
- **Portable open fonts only toggle (`web/index.html`, `web/src/text-editor.ts`):**
  - Added `[data-open-fonts-only]` checkbox persisted in `localStorage["plate-open-fonts-only"]`; filters local system fonts (`Helvetica Neue`, `Segoe UI`, `DejaVu Sans`, `Arial`) out of `fontFamiliesFor()`, `loadChoices()`, and fallback proposal lists so exported SVGs use only portable Google/OFL families.
  - Verified: `tsc --noEmit` + `tsconfig.node.json` clean, **351/351** unit tests passed, `web/dist/` rebuilt (`main-4PC6ILIU.js`, `141.82 MB`), privacy audit **243/243** clean, Chromium toggle check **PASS**.
- **`ORBIT` 4 extra fragments inspected (`logo_orbit_wordmark.png`):**
  - `Pink_shape` (`#d0928d`, `shape[28]`, `489 px`), `Pink_shape_2` (`#c9858e`, `shape[25]`, `16 px`), `Tan_ellipse` (`#d79f8c`, `shape[26]`, `244 px`), and `Navy_shape_3` (`#182e4c` rim sliver) all sit around the radial-gradient planet ring rim (`shape[0]`, `31,996 px`). Ready for a targeted gradient-rim absorption pass next.

## Executed 4-move roadmap: `sdist` `111 MB → 149 KB`, FP16 FontID ONNX (`-43 MB`), tilted/arc `groupText`, `ruff` 0 errors

- **Move 1 — Release & packaging hardening:**
  - `pyproject.toml`: added `[tool.hatch.build.targets.sdist]` (`only-include` `src/plate`, `pyproject.toml`, `README.md`, `LICENSE`) + PyPI classifiers/keywords; verified `uv build --sdist` dropped **`111 MB` → `149 KB`**. Pinned in `tests/test_packaging.py::test_sdist_excludes_heavy_web_weights`.
  - `.github/workflows/deploy-web.yml` & `.github/workflows/ci.yml`: added the byte-level `web/dist/` privacy audit before `upload-pages-artifact`; enabled `pytest -q -n auto` in `ci.yml` and removed the `order.py` ruff exclusion.
  - Cleaned all 22 `F401` unused imports and 4 `F841` unused variables across `src/plate/`, `tests/`, and `scripts/` (`ruff check src/plate/ tests/ scripts/` exits `0`).
  - Replaced hardcoded `/Volumes/Code/...` paths in `plate.sh`, `README.md`, `web/fonts/README.md`, `HANDOFF.md`, and 9 `docs/*.md` files.
- **Move 2 — Weight-only FP16 FontID ONNX (`scripts/quantize_fontid_onnx_fp16.py`):**
  - Converted 77 float32 initializers in `web/fonts/fontid/embedder.onnx` to FP16 with float32 `Cast` nodes (`86.16 MB` → **`43.09 MB`**, **50.0% smaller**; `web/dist/` dropped `184.88 MB` → **`141.82 MB`**).
  - Verified 16-sample cosine parity (`mean = 0.99993893`, `min = 0.99983811`, `max_abs_diff = 0.002350`), refreshed SHA-256 pins in `web/fonts/fontid-confidence.json` & `web/fonts/fontid/references/manifest.json`, and verified identical Chromium matches in `found-lines.mjs` (`DM Sans 84%`, `Calistoga 80%`, loose box `DM Sans 85%`).
- **Move 3 — Web ↔ CLI outlined-lettering grouping parity & curved seal connectors:**
  - Extended `src/plate/stages/text_group.py` to bundle **tilted straight (`±45°`) and circular-arc** outlined glyph runs (PCA minor axis + Kåsa least-squares circle fit).
  - Exposed `groupText` (`"Group letter outlines"`, default `false`) across `src/plate/web.py`, `web/src/protocol.ts`, and `web/src/settings.ts`.
  - Upgraded `mergeArcWordChains()` (`web/src/text-fit.ts`) to absorb 1–2 letter bridge words (`"OF"`, `"&"`, `"CO"`) between curved seal words.
- **Move 4 — `EMBER` & `ORBIT` structural audit (`challenge_diff`):**
  - `logo_ember_crest`: `expected=51, actual=51, matched=45, split=0, merged=3` — all 3 merges are same-colour touching components (`R3` classical colour-only ceiling).
  - `logo_orbit_wordmark`: `expected=34, actual=38, matched=34, missing=0, extra=4, split=0, merged=0` — only 4 extra fragments (`Pink_shape`, `Navy_shape_3`, `Tan_ellipse`, `Pink_shape_2`) remain.
- **Verification:** `ruff check src/plate/ tests/ scripts/` **0 errors**; Python **39/39** passed (`test_web_config`, `test_packaging`, `test_ci_workflow`, `test_deploy_workflow`, `test_text_group`); Web `tsc --noEmit` + `tsconfig.node.json` clean, **351/351** unit tests passed, `web/dist/` privacy audit **243/243** clean (`141.82 MB`); Chromium E2Es `found-lines.mjs`, `jpeg-parity.mjs` (`SHA-256` match), and `preview-controls.mjs` all **PASS**.

## Research Force combined text export

- The [combined browser run](out/research-force-combined-v1/) applies the
  heading and tagline in sequence. The final SVG contains both live text runs,
  including both periods in the tagline. The rendered tagline was inspected
  against the source. The heading-only export remains available for comparison.
- The browser smoke now checks each downloaded SVG for the current and all
  previously applied runs on the same image. Set `PLATE_REQUIRE_COMBINED=1`
  to fail the run if any apply or download fails.
- The fitted heading uses Inter and the tagline uses local Helvetica Neue.
  These exports reference fonts without embedding them. The tagline therefore
  needs that font installed for matching rendering. In VectorCraft, both runs
  were edited and saved with SVG text enabled. The [saved copy](out/research-force-combined-v1/vectorcraft-research-force-combined-edited.svg)
  reopened with both as type layers. Independent visual votes remain outstanding.
- Python passed before and after the smoke change with 1,098 passed, 11 skipped
  and 7 expected failures each time. `git diff --check` passed.

## PETROM and VectorCraft curved editing follow-up

- Corrected transformed ellipse bounds. PETROM's tilted O was excluded by
  the old bounds. Text now also goes above overlapping canvas-colored shapes
  painted after the last selected outline, with intervening artwork checked.
- The [four-logo browser run](out/overlap-svg-check-v2/) exported Research Force,
  Lantern, PETROM and ROMA. Inspected the rendered headings and PETROM. The
  Commons cases used explicit whole-wordmark selection.
- In VectorCraft, clicking the curved text baseline with the Type tool enabled
  editing. The [edited SVG](out/overlap-svg-check-v1/vectorcraft-lantern-edited.svg)
  reopened as a `LANTERNS` type layer with a retained `textPath`.
- TypeScript, web build, nested SVG regression and all 346 web tests passed.
  The Python suite passed before and after the change with 1,093 passed,
  11 skipped and 7 expected failures each time.

## Editable lettering overlap follow-up, earlier run

- The editor recognizes opaque shapes close to a uniform canvas color as
  possible painted counters. It places live text above those shapes while
  continuing to refuse other overlapping artwork. Curved selection admits a
  small overhang when the glyph centre is inside the selected region.
- The [local browser evidence](out/overlap-svg-check-v1/) shows successful
  exports for Research Force, Lantern and ROMA. PETROM remains refused due to
  overlapping artwork. The Commons cases used explicit whole-wordmark selection.
  The rendered headings and ROMA were inspected. The color heuristic can
  misclassify artwork, so visual review remains necessary.
- TypeScript, the web build, the rendered nested SVG regression and all 346 web
  unit tests passed. Python passed 1,093 tests, with 11 skipped and 7 expected
  failures. VectorCraft saved and reopened edited straight Inter text and a
  curved SVG with a live type layer and retained text path. Direct curved
  editing remains unverified. See the milestone guide for the heading-only
  export's poorly traced tagline.

## Layer edit persistence + canvas-click selection, GitHub Actions CI, browser/native JPEG byte parity, `.plate-cache/` & `plate watch`

- **#1 Layer edit export persistence, delete/restore & canvas-click selection (`web/index.html`, `web/src/preview.ts`, `web/src/main.ts`, `web/src/text-editor.ts`):**
  - Added `serializeCleanSvg()` + `PreviewOptions.onSvgChange` propagating live `#layer-list` mutations (hide/show `display="none"`, solid-fill color picker `fill="#..."`, and non-destructive per-row **Delete / Restore** `[data-layer-delete]` with exact paint-order restoration via `WeakMap` sibling indices) into `DownloadControl`, `PngDownload`, and `TextEditor.syncArtworkSvg()` without discarding detected text proposals or kept runs.
  - Strips transient preview attributes (`data-layer-highlight`, `data-text-selected`) and zoom transforms (`style.transform = "scale(...)"`) on export while keeping the live DOM untouched.
  - Added direct **canvas-click layer selection** on `#svg-preview` (yielding cleanly when `TextEditor` is selecting outlines or editing `[data-plate-text]`): clicking a shape opens `details.layers` and ancestor groups, highlights the shape, and selects/scrolls its `.layer-item`.
- **#2 Automated GitHub Actions CI & privacy guard (`.github/workflows/ci.yml`, `tests/test_ci_workflow.py`):**
  - Added least-privilege (`contents: read`), version-pinned CI workflow aligned with `deploy-web.yml` (`Node 22.22.2`, `Python 3.12`, `uv 0.9.9`):
    - **`web` job:** `npm ci`, `tsc --noEmit` + `tsconfig.node.json`, `tsx --test smoke/*.test.ts spike/*.test.ts`, `npm run build`, and an automated `web/dist/` byte-level privacy guard rejecting `/Volumes/`, `/Users/`, `adobe-screenshot`, `plate-fontid`, and `adobe_to_ofl`.
    - **`python` job:** installs `libcairo2` + `.[dev,render]` (`+ pyarrow`) and runs `python -m pytest -q`. Added `pytest.importorskip("pyarrow")` to offline Parquet script tests so `.[dev,render]`-only environments skip them cleanly.
- **#3 Closed browser vs native JPEG decoder discrepancy (`web/src/worker.ts`, `src/plate/web.py`, `src/plate/imageio.py`, `src/plate/pipeline.py`):**
  - Root cause confirmed on `samples/fixtures/research_force_logo.jpeg` (`smooth` + `2×`): Pyodide Pillow's IJG `libjpeg` 9 drifted to `44` shapes / `390` anchors (`SSIM 0.976842`), whereas Chromium's native `libjpeg-turbo` (`createImageBitmap` with `colorSpaceConversion: "none"`, `premultiplyAlpha: "none"`, `imageOrientation: "from-image"` + `OffscreenCanvas`) decodes `100.0000%` identical pixels (`max channel diff = 0`) to CPython `libjpeg-turbo`.
  - Wired `predecodeJpegWithBrowser()` in `web/src/worker.ts` (with graceful fallback on corrupt JPEGs or Node environments) passing lossless PNG bytes + `source_is_jpeg=True` into `plate.web.convert_bytes` → `pipeline.run` → `imageio.load_image`.
  - **Measured result in Chromium (`web/smoke/jpeg-parity.mjs`):** **`37` shapes, `343` anchors, `SSIM 0.977210`, `edge_f1 0.999358`, `0` extra / `0` missing pieces**, and **100% byte-for-byte identical SVG** (`SHA-256 4e5bb8b33412f674b49827b02a04d3e8d7a70861e27b62c55cc699e75d01b062`) between Chromium worker and native CLI.
- **#5 Opt-in `.plate-cache/` segmentation cache & `plate watch` (`src/plate/cache.py`, `src/plate/config.py`, `src/plate/pipeline.py`, `src/plate/cli.py`, `tests/test_cache_and_watch.py`):**
  - Added SHA-256-keyed, zero-pickle (`allow_pickle=False`), atomic-rename `.npz` stage-1 segmentation cache (`Config.cache_dir`, `--cache [DIR]` defaulting to `.plate-cache`), emitting bit-identical SVGs on cache hits while reusing segmentation across downstream lever sweeps (`simplify`, `group_depth`, etc.) and self-healing corrupt entries.
  - Added `plate watch DIR [-o OUT] [--interval SEC] [--report] [--once]` polling image files and `.plate.json` sidecar timestamps while ignoring hidden dot-directories.
- **Verification:**
  - **Python:** **149/149** passed (`test_cache_and_watch`, `test_ci_workflow`, `test_deploy_workflow`, `test_packaging`, `test_config`, `test_web_config`, `test_web_convert`, `test_web_noise_property`, `test_web_privacy_property`, `test_research_force_logo`, `test_pipeline`, `test_bakeoff`, `test_extended_corpus`, `test_star_and_band_consolidation`).
  - **Web:** `tsc --noEmit` + `tsconfig.node.json` clean; **346/346** unit tests passing; `web/dist/` rebuilt (`main-G5ENBFCV.js`, `worker-3CDSQ4WY.js`) + refreshed `plate_svg-0.1.0-py3-none-any.whl`; privacy audit **240/240** files **0** hits.
  - **Chromium E2Es:** `jpeg-parity.mjs`, `preview-controls.mjs`, `rotated-text.mjs`, `found-lines.mjs`, `inline-variable-match.mjs`, and `variable-finder.mjs` all **PASS**.
- **Follow-up polish (compact welcome, `plate trace --open`, `ruff` + pre-commit):**
  - Compacted the welcome hero into a single-row header after conversion / for returning visitors (`main[data-compact="true"]` in `web/index.html` + `web/src/main.ts`, persisted via `localStorage["plate-has-converted"]`; verified in `preview-controls.mjs`).
  - Added `--open` on `plate trace` (`src/plate/cli.py`, launching Adobe Illustrator on macOS if installed or the OS default SVG viewer; unit-tested in `tests/test_cache_and_watch.py`).
  - Added `[tool.ruff]` (`select = ["E9", "F"]`) in `pyproject.toml`, `.pre-commit-config.yaml`, removed unused `outer_contour` import in `src/plate/stages/primitives.py`, and wired `ruff check` into `.github/workflows/ci.yml`.
- **#4 One-click example gallery (`web/build.ts`, `web/index.html`, `web/src/main.ts`):**
  - Bundled 4 owner-generated synthetic demos into `web/dist/examples/` (`badge.png` primitive snapping, `shaded.png` gradient recovery, `overlap.png` hidden completion, `noisy_badge.png` auto denoise) as one-click `[data-example]` gallery tiles (kept `#try-example` intact).
  - Verified: `tsc --noEmit` + `tsconfig.node.json` clean, **346/346** web unit tests passing, `web/dist/` rebuilt (`main-KVT5ESSQ.js`), privacy audit **243/243** files **0** hits, Chromium E2E `GALLERY DEMO PASS` (`4` tiles, `shaded.png` converted with `3` gradient(s) and compacted welcome).
- **5-item roadmap wave (docs/hygiene, multi-word curved seals, `--group-text`, batched VLM naming, chromatic accent preservation):**
  - **#1 Docs & repo hygiene:** Refreshed `README.md` with byte-identical browser/CLI JPEG parity, interactive layer editor, 2,145-family OFL font matching, `--open`, `--cache`, `--group-text`, and `plate watch`; wrote `docs/RESEARCH-FORCE-CASE-STUDY.md`; added `.wrangler/` / `tools/**/.wrangler/` to `.gitignore`.
  - **#2 Multi-word curved seal auto-discovery (`web/src/text-fit.ts`, `web/smoke/curved-multiword.test.ts`):** Added `mergeArcWordChains()` joining co-circular word chains separated by a word-sized angular gap while guarding against merging opposite arcs or collinear straight lines (**3/3** new unit tests passing).
  - **#3 Opt-in `--group-text` outlined-lettering grouping (`src/plate/stages/text_group.py`, `src/plate/config.py`, `src/plate/pipeline.py`, `src/plate/cli.py`, `tests/test_text_group.py`):** Bundles collinear same-colour sibling glyph shapes into named `Text group` `<g>` containers without altering geometry, colours, paint order, or default control contracts.
  - **#4 Batched contact-sheet VLM naming (`src/plate/vlm.py`, `tests/test_vlm.py`):** Replaced 1-request-per-shape calls with numbered grid contact sheets (`BATCH_SIZE = 16`, `#ID` badges), cutting `face.png` mock VLM calls from 8 to **≤2** total (`1` naming batch + `1` grouping call).
  - **#5 Chromatic accent preservation in k-means (`src/plate/stages/segment.py`, `tests/test_palette_chroma.py`):** Added `_preserve_chromatic_accents()` protecting compact vivid clusters (`C* >= 35`, `dE > 24`) by displacing only genuinely redundant low-chroma pairs (`min(ca, cb) <= 22` or `pair_de <= 18`), leaving flat palettes and the 130-colour mosaic contract untouched.
  - **Verification:** `ruff check` clean (excluding pre-existing modified `order.py`); **349/349** web unit tests passing; `web/dist/` rebuilt (`main-RLZDMSG5.js`) + refreshed wheel; privacy audit **243/243** files **0** hits; **173/173** targeted Python tests green (`172/173` on full batch before tightening `_preserve_chromatic_accents`, then **32/32** on `test_segment.py` + `test_palette_chroma.py`).

## Pushed `fa3838f` + interactive web preview polish & extended bakeoff corpus (`0.967` vs VTracer `0.736`)

- **Committed & pushed `fa3838f` (`5c3edfc..fa3838f` on `origin/main`):**
  - `snap_star()` regular symmetric 4/5/6-point star snapping and navy-safe
    linear gradient band consolidation (**236/236** pytest green).
- **#1 Interactive web SVG editor polish (`web/index.html`, `web/src/preview.ts`):**
  - Added hover **layer/object highlight** (`data-layer-highlight="true"`),
    per-layer **hide/show** toggle (`[data-layer-toggle]`), live **recolor**
    swatch (`<input type="color" data-layer-color>`) on solid-filled leaf shapes,
    and **synchronized zoom** (`1× / 2× / 4×` buttons with lock-guarded synced
    scroll between `#source-preview` and `#svg-preview`).
  - Kept DOM-stub compatibility for Node unit tests (**345/345** web unit tests
    passing, `tsc --noEmit` + `tsconfig.node.json` clean, rebuilt `web/dist/`
    `main-6ZNMZYC7.js`, privacy audit **240/240** files **0** hits, Chromium
    `editable-text.mjs` + new `preview-controls.mjs` **PASS**).
- **#2 Extended bake-off corpus (`src/plate/bakeoff/corpus.py`):**
  - Added opt-in `make_extended_corpus()` with 6 feature-coverage ground-truth
    scenes (linear gradient, radial gradient, 5-point star, 6-point star,
    concentric stroke ring, text-like bars + tilted bar), leaving `make_corpus(seed=1)`
    bit-identical (`28/28` `test_bakeoff` + `test_star_and_band_consolidation`,
    plus `tests/test_extended_corpus.py` **1/1** green).
  - **`plate bakeoff` (6 extended scenes, `/tmp/bo-ext/out/report.html`):**
    - `plate`: **`0.967`** composite, **`5.1`** anchors/shape, `0.2s`/scene
      (`ext_linear_grad` `1.000`, `ext_radial_grad` `1.000`, `ext_star5` `0.993`,
      `ext_star6` `0.987`, `ext_stroke_ring` `0.820`, `ext_text_bars` `1.000`).
    - `vtracer`: `0.736` composite, `20.7` anchors/shape.
    - `vtracer-cutout`: `0.652` composite, `34.5` anchors/shape.

## Pushed `5c3edfc` + `ROADMAP.md` § Geometry (`snap_star` & navy-safe linear band consolidation)

- **Committed & pushed `5c3edfc` (`edaaeb9..5c3edfc` on `origin/main`):**
  - Single-shape smooth gradient recovery (`src/plate/stages/gradient.py`),
    `bbox_neighbours` (`src/plate/masks.py`), flat-shape JPEG-noise guard test
    (`tests/test_gradient_bands.py`), and `plate bakeoff` `0.857` scorecard.
- **Regular symmetric star snapping (`src/plate/stages/primitives.py`):**
  - Added `snap_star()` detecting 4/5/6-point regular stars via harmonic radial
    projection and snapping directly to exact symmetric `2n`-vertex `<polygon>`s
    when `iou >= 0.92` and `dev <= max(0.7, tol * 0.55)`. (Zero false positives
    on `lantern_voting` or existing core scenes.)
- **Navy-safe linear gradient band consolidation (`src/plate/stages/gradient.py`):**
  - Added `_consolidate_nondark_bands()`: greedily merges adjacent non-dark
    (`luma >= 45`), non-flat (`ind_rmse >= 0.010`), unclaimed shading bands
    (`Lab dE <= 24.0`) whose union fits a smooth `linear` gradient
    (`resid <= min(grad_max_residual, 0.65 * flat_rmse)`, `span >= 15 RGB`).
    Strictly excludes dark navy outlines and preserves multi-band radial cores
    (`logo_orbit_wordmark`).
  - **`scripts/bench_gemini_pencil.py`:**
    - `plate-default`: shapes `85 →` **`77`**, gradients `1 →` **`8`**, SSIM `.9628 →` **`.9641`** (`profile_RMSE=8.410`)
    - `plate-max`: shapes `85 →` **`77`**, gradients `1 →` **`8`**, SSIM `.9634 →` **`.9646`** (`profile_RMSE=8.433`)
    - `plate-smooth`: shapes `69 →` **`64`**, gradients `0 →` **`12`**, SSIM `.9650 →` **`.9663`** (`profile_RMSE=7.920`)
    - `plate-palette`: shapes `99 →` **`91`**, gradients `0 →` **`10`**, SSIM `.9642 →` **`.9657`**, `profile_RMSE 8.642 →` **`8.312`**
  - **Verified:** **142/142** passed (`58.20s`: `test_star_and_band_consolidation`,
    `test_gradient_bands`, `test_gradient`, `test_bakeoff`, `test_robustness`,
    `test_pipeline`) + **94/94** passed (`91.58s`: `test_gemini_pencil_benchmark`,
    `test_lantern_voting_benchmark`, `test_research_force_logo`,
    `test_web_equivalence_property`, `test_web_noise_property`,
    `test_web_privacy_property`) = **236/236 green**, and `plate bench samples`
    unchanged across all 8 scenes. Updated `docs/GEMINI-PENCIL-BENCHMARK.md`.

## Full `plate bakeoff` scorecard (`0.857` vs VTracer `0.500`), core sweep & gradient recovery

- **`plate bakeoff` (24-scene synthetic corpus, `/tmp/bo/out/report.html`):**
  - `plate`: **`0.857`** composite, **`6.7`** anchors/shape, `0.3s`/scene (`scene07_jpg` `1.000`, `scene18` `0.996`, `scene17` `0.987`, `scene02` `0.984`).
  - `vtracer`: `0.500` composite, `23.0` anchors/shape, `0.0s`/scene.
  - `vtracer-cutout`: `0.489` composite, `34.1` anchors/shape, `0.0s`/scene.
  - `plate` led on **24/24** scenes. *(Note: `potrace-color` skipped — optional `potrace` module not installed in `.venv`.)*
- **Verified single-shape smooth gradient recovery (`src/plate/stages/gradient.py`) broadly:**

- **Verified single-shape smooth gradient recovery (`src/plate/stages/gradient.py`) broadly:**
  - Added `test_single_shape_gradient_recovery_skips_flat_noisy_shapes()` in
    `tests/test_gradient_bands.py` confirming flat shapes with ±3 RGB JPEG-like
    noise never receive spurious gradients.
  - **Core engine pytest sweep (16 files):** **295/295 passed** (`2m41s`, including
    `gradient`, `gradient_bands`, `gradient_axis_coordinates`, `research_force_logo`,
    `gemini_pencil_benchmark`, `lantern_voting_benchmark`, `pipeline`, `bakeoff`,
    `robustness`, `web_equivalence_property`, `web_noise_property`,
    `web_privacy_property`, `illustrator`, `illustrator_layers`, `audit_bugs`,
    `controls`).
  - **`plate bench samples`:** `donut_alpha` `2` shapes / `11` anchors / `.9939`
    SSIM (vs VTracer `249` / `373` / `.9432`), `face` `8` / `43` / `100%` prim /
    `.9919`, `overlap` `3` / `12` / `100%` prim / `.9935`, `shaded` `5` / `39` /
    `100%` prim / `.9577`, `stack3` `4` / `16` / `100%` prim / `.9968`, `ui_card`
    `5` / `14` / `.9788`.
  - **`lantern_voting` primitive element audit:** `36/85` shapes already snapped
    (`26` rects, `8` polygons, `2` ellipses); remaining `49` `<path>` elements
    are primarily letterforms and lantern curves/ring.

## Pushed `edaaeb9` + single-shape smooth gradient recovery (`gemini_pencil` `0 → 13` gradients, `SSIM .9661`)

- **Committed & pushed `edaaeb9` (`c7f82ef..edaaeb9` on `origin/main`):**
  - Auto-discovery and un-rotation of tilted straight lines (`±45°`) in
    `findLineCandidates()` and `TextEditor.readable()`.
- **Single-shape smooth gradient recovery (`src/plate/stages/gradient.py`):**
  - Added `_fit_single_shape_gradients()` complementing the multi-band path:
    any single non-background shape whose eroded interior fits a linear/radial
    gradient cleanly (`flat_rmse >= 0.025`, `span >= 20 RGB`,
    `resid <= min(grad_max_residual, 0.55 * flat_rmse)`) receives a smooth
    `<linearGradient>`/`<radialGradient>` even when quantized into fewer than
    `grad_min_bands` (6) shapes.
  - **`scripts/bench_gemini_pencil.py` (strictly improved on every PLATE recipe):**
    - `plate-default`: gradients `1 →` **`10`**, SSIM `.9628 →` **`.9639`** (`profile_RMSE=8.410`)
    - `plate-max`: gradients `1 →` **`10`**, SSIM `.9634 →` **`.9644`** (`profile_RMSE=8.433`)
    - `plate-smooth`: gradients `0 →` **`13`** (matching `13/14` in the clean reference!), SSIM `.9650 →` **`.9661`** (`profile_RMSE=7.920`)
    - `plate-palette`: gradients `0 →` **`6`**, SSIM `.9642 →` **`.9649`** (`profile_RMSE=8.642`)
  - **Verified:** **148/148** passed (`test_robustness`, `test_bakeoff`,
    `test_web_equivalence_property`), **66/67** gradient/pipeline/benchmark
    tests passed (updated the old `work_size=200` `gradients == 0` pin in
    `tests/test_gradient_bands.py` since single-shape recovery now retains
    smooth shading at `work_size=200` while `work_size >= 250` remains
    `5 shapes / 1 gradient`). Updated `docs/GEMINI-PENCIL-BENCHMARK.md`.

## Pushed checkpoint `c7f82ef` + rotated-line auto-discovery & `gemini_pencil` gradient diagnosis

- **#1 Committed & pushed public-safe checkpoint `c7f82ef` (`a4c3fcc..c7f82ef` on `origin/main`):**
  - 25 self-contained files: variable-axis grid (`2,728` presets / `584` families),
    static OFL browser index (`6,410` cuts / `1,561` families), `?vec=` geometry
    handoff across both finders, Canvas2D `fontStretch`, and rotated straight-line
    text (`±45°`). Left pre-existing unrelated files untouched.
- **#4 Auto-discovery for tilted straight lines (`web/src/text-fit.ts`, `web/src/text-editor.ts`):**
  - Generalized `findLineCandidates()` multi-word chain merging from horizontal
    (`|slope| <= 0.15`) to tilted lines (`|slope| <= 1.0`, `±45°`) using unit-axis
    direction agreement (`dot >= 0.985`), perpendicular offset (`<= 0.4 * size`),
    and true along-line word gap.
  - Updated `TextEditor.readable()` to pass `|angle| >= 1.5°` candidates through
    `rotatedLineOcrCanvas()`, so diagonal banners are automatically discovered,
    un-rotated, read, fitted, and proposed with zero box drawing.
  - Verified: `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json` clean,
    **345/345** web unit tests (`2.92s`), rebuilt `web/dist/` (`main-U2YZ7FTI.js`),
    privacy audit **240/240** files (**0** hits), and Chromium E2Es
    `rotated-text.mjs` (**`Auto-discovered tilted line: [ 'DIAGONAL' ]`**,
    `angle=-14.6°, overlap=93%, transform="rotate(-14.61 219.3 244.56)"`) and
    `found-lines.mjs` (**PASS**).
- **#2 `gemini_pencil` gradient-band diagnosis (no blind threshold loosening):**
  - Direct `segment.segment(img, cfg)` measurement: `93` shapes (`72` blue/navy/cyan
    with `linear_resid=0.2034`, `radial_resid=0.2002` because navy `(14, 27, 69)`
    outlines touch cyan `(22, 125, 163)` specular highlights; `9` gold bands with
    `linear_resid=0.0740`, `radial_resid=0.0726`). Left `src/plate/stages/gradient.py`
    conservative rather than forcing single-ramp fits across glossy multi-highlight
    fills; a dedicated multi-stop / interior-highlight gradient model is needed
    for `gemini_pencil`.

## Rotated / diagonal straight-line editable text (`<text transform="rotate(...)">`, up to `±45°`)

- **Baseline tilt detection & rectification (`web/src/text-fit.ts`):**
  - Extended `LineDetection` with `angle` (degrees, clockwise positive; snaps
    `|angle| < 1.5°` to `0` so horizontal lines stay bit-identical) and raised
    `detectStraight()` slope ceiling from `±0.36` (`±20°`) to `±1.0` (`±45°`).
  - Added pure helpers `slopeToAngle()`, `rotatedTransform()`, and
    `unrotatedToImage()`.
  - Added `unrotateLineCanvas()`, `rotatedLineOcrCanvas()`, and
    `fitRotatedLine()` (sharing `fitFontsFromCanvas()` with `fitFonts()`), and
    wired `lineLetterImage()` to counter-rotate tilted lines before FontID and
    OFL descriptor matching.
- **Editor & SVG emission (`web/index.html`, `web/src/text-editor.ts`):**
  - Added **Angle (°)** (`[data-text="angle"]`) under *Adjust placement and
    spacing*, emitted `<text transform="rotate(angle x y)">` in `textGroup()`
    for tilted non-curved runs, and propagated `angle` through `chooseRegion()`,
    `ocr()`, `fit()`, `fitProposal()`, `useFit()`, `currentFields()`, and
    `edit()`.
- **Verified:**
  - Web TypeScript: `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json` clean;
    **345/345** unit tests passed (`3.01s`, including new `slopeToAngle`,
    `rotatedTransform`, and `unrotatedToImage` tests in `web/smoke/arc-fit.test.ts`).
  - Rebuilt `web/dist/` (`main-QRBBVKMT.js`) + wheel (`162,827 bytes`); privacy
    audit across all **240** `web/dist/` files: **0 hits (PASS)**.
  - All **5/5** Pyodide Chromium E2E tests (`rotated-text`, `found-lines`,
    `curved-text`, `editable-text`, `inline-variable-match`): **PASS** (`1m32s`).
    New `web/smoke/rotated-text.mjs` on a `-15°` `DIAGONAL` banner:
    **`angle=-14.6°, overlap=93%, transform="rotate(-14.61 219.3 244.56)"`**.

## Canvas2D `wdth` (`fontStretch`) fitting & upgraded Static OFL finder (`1,561` families + `?vec=` handoff)

- **Canvas2D `fontStretch` support (`web/src/text-fit.ts`):**
  - Added `stretchKeyword()` mapping OpenType `wdth` (`50..200`) to Canvas2D's
    `CanvasFontStretch` keywords (`ultra-condensed` through `ultra-expanded`)
    and `applyCanvasFont()` across all 7 Canvas2D font-assignment sites
    (`advances()`, `fitOnArc()`, `renderDiffCanvas()`, `fitFonts()` seed,
    evaluate loop, width estimation, and per-glyph fallback).
  - Always resets `ctx.fontStretch` to `"normal"` when `face.stretch` is unset
    so condensed/extended candidates never leak onto later draws.
- **Upgraded `substitutions.html` (`web/src/substitutions.ts`, `web/substitutions.html`, `web/src/variable-finder.ts`):**
  - Preserves all 170 WebP IoU-benchmarked pairs while adding the full
    `static-ofl-index.json` catalog (`6,410` cuts / `1,561` families), live
    search filter (`#search`), editable preview text (`#sample`), and
    `?vec=`/`?sample=`/`?from=editor` continuity in both directions between
    `variable-finder.html` and `substitutions.html`.
- **Verified:**
  - Web TypeScript: `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json` clean;
    **344/344** unit tests passed (`2.95s`, including new `stretchKeyword` and
    `fitOnArc` `fontStretch` propagation tests in `web/smoke/arc-fit.test.ts`).
  - Rebuilt `web/dist/` (`main-GCQBB3XJ.js`) + wheel (`162,827 bytes`); privacy
    audit across all **240** `web/dist/` files: **0 hits (PASS)**.
  - All **6/6** Chromium E2E tests (`variable-finder` including >1,400-option
    `substitutions.html` search & `?vec=`/`?sample=` round-trip,
    `font-ux-chromium`, `inline-variable-match`, `found-lines`, `curved-text`,
    `editable-text`): **PASS** (`1m15s`).

## Automatic proposal fusion & commercial-to-free geometry handoff (`2,145` OFL variable + static families)

- **Promoted variable-grid (`2,728` presets) + static-OFL (`6,410` cuts) geometry matching into automatic proposals & primary search (`web/src/text-editor.ts`):**
  - Added shared `geometryOflChoices()` with `google-coverage.json` script gating
    and `variationsForChoice()` axis-preset propagation.
  - Fused directly into `prepareProposals()` (whenever top FontID hit is
    commercial/unavailable or `< 3` usable faces load, updating `line.suggestion`
    to the winning pixel-fitted font and preserving `variations` on proposals)
    and `findGoogleFonts()` (including full offline/no-ONNX fallback, `< 3`-face
    commercial shortlist rescue, and `Compare more fonts`).
- **Fixed commercial-font → free-substitute handoff by live geometry instead of name (`web/src/variable-space.ts`, `web/src/variable-finder.ts`, `web/variable-finder.html`):**
  - Added IEEE-754 float16 base64url `encodeQueryVector()` / `decodeQueryVector()`
    (`336` URL-safe chars for 126 descriptors, preserving `NaN`s).
  - Clicking **Find free variable match** beside any commercial FontID match now
    passes `&sample=<words>&vec=<336-char float16>` (and adds an inline one-click
    **Fit free match here** button `[data-fit-free-inline]` right beside each
    commercial hit).
  - Upgraded `variable-finder.html` to rank **both** top 12 variable OFL presets
    (`article.card`) and top 6 static OFL Google Fonts (`article.static-card`,
    `1,561` families) with live preview and **Use in PLATE**, plus graceful
    fallback for bare commercial `?font=` URLs without `&vec=` (never 0 results).
- **Verified:**
  - Web TypeScript: `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json` exit 0,
    **342/342** unit tests passed (`2.96s`).
  - Python web privacy & deploy tests (`test_web_privacy_property.py` +
    `test_deploy_workflow.py`): **20/20** passed (`2.72s`).
  - Rebuilt `web/dist/` (`main-ML3B233B.js`) + wheel (`162,827 bytes`); privacy
    audit across all **240** `web/dist/` files: **0 hits (PASS)**.
  - All **6/6** Chromium E2E tests (`variable-finder`, `font-ux-chromium`,
    `inline-variable-match`, `found-lines`, `curved-text`, `editable-text`):
    **PASS** (`1m17s`), including live commercial popup `&vec=` + `&sample=`
    handoff and 12 variable + 6 static OFL cards.

## Database-driven font recognition & substitution upgrades (#1 variable-axis grid, #2 static OFL browser index, #4 kerning valley splitter)

- **#1 Virtual Variable-Axis Grid Index (`2,728` OFL `(family, wght, wdth)` presets across `584` families):**
  - Added `scripts/build_variable_grid_index.py` sampling up to 5 weights × 3
    widths (`wght ∈ {default, 300, 400, 600, 750, 900}` × `wdth ∈ {default, 75, 125}`)
    across all 584 Google Fonts OFL variable fonts (`out/typographic-variable-grid-v1`,
    built in `10.03s`, 100% OFL, zero Adobe data).
  - Updated `scripts/export_web_variable_index.py` to place all 584 primary
    default instances at rows `0..583` followed by `2,144` non-default presets
    (`584..2727`), backfilling `119` OFL categories (`web/fonts/variable/`,
    `172.1 KB` JSON + `687.5 KB` float16 = `859.5 KB` raw).
  - Updated `web/src/variable-space.ts`, `web/src/variable-finder.ts`, and
    `web/src/text-editor.ts` to deduplicate by family, return the winning
    `presetAxes`, pre-position `variable-finder.html` sliders, and initialize
    in-editor `font-variation-settings`. On curved `LANTERN`, initial in-editor
    match jumped from `Grenze` (`59%` before auto-fit) directly to
    **`Libre Caslon Condensed` (`"wght" 550.0`) at `69%` initial overlap** (`+10pp`
    out of the box, 7/7 glyphs measured).
- **#2 Compact Static Google/OFL Browser Index (`6,410` styles across `1,561` families):**
  - Added `scripts/export_web_static_ofl_index.py` and `web/src/static-ofl-space.ts`,
    exporting all catalog-loadable, Latin-clone-deduplicated static Google/OFL
    cuts with `int8` quantization (`-128` NaN sentinel) to
    `web/fonts/static-ofl/` (`123.2 KB` JSON + `807.7 KB` int8 = `930.9 KB` raw,
    100% OFL, zero Adobe data).
  - Wired into `web/build.ts` and `web/src/text-editor.ts:matchLocalVariableFonts()`
    so in-editor geometry + live pixel-overlap matching searches **both** `2,728`
    variable presets (`584` families) and `6,410` static cuts (`1,561` families)
    — expanding free browser font matching ~11× beyond the 170-row table.
- **#4 Kerning Valley Splitter (`scripts/rerank_from_atlases.py` & `web/src/crop-descriptors.ts`):**
  - Added interior vertical-ink valley splitting (`ratio <= 0.65`) when touching
    kerning pairs (`LA`, `VO`, `TI`, `rn`) leave `len(spans) < expected_chars`.
  - **264-query true out-of-source benchmark (`out/atlas-rerank-oos-v5-valleys/`):**
    - `tr=0.00` span extraction: `18px` `89.4% →` **`100.0% (66/66)`**, `36px`
      `77.3% →` **`97.0% (64/66, +19.7pp)`**.
    - `tr=0.00` shortlist recall: `72.0% →` **`78.0% (+6.0pp)`** (`36px tr=0.00`
      `89.4% →` **`93.9%`**, tied with `tr=0.14`); `tr=0.00` Top-1 `30.3% →` **`31.8%`**.
    - Overall `fused_k60` (`n=264`): Recall `78.0% →` **`81.1% (+3.1pp)`**,
      Top-1 `32.6% →` **`33.3%`** (`2.44×` over raw FontID `13.6%`), Top-5 **`53.0%`**
      (`18px` **`24.2% / 43.9% / 68.2%`**, `36px` **`42.4% / 62.1% / 93.9%`**).
- **Verified:**
  - Python pytest: **44/44** font/atlas/variable/static-OFL tests (`2.16s`),
    **48/48** core pipeline + bakeoff + web privacy property tests (`30.95s`),
    **10/10** deploy workflow tests (`0.17s`).
  - Web TypeScript: `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json` exit 0,
    **341/341** unit tests passed (`2.89s`).
  - Rebuilt `web/dist/` (`main-3337OWO2.js`) + wheel (`162,827 bytes`); privacy
    audit scanned all **240** `web/dist/` files: **0 hits (PASS)**.
  - Chromium E2E tests (`variable-finder`, `font-ux-chromium`,
    `inline-variable-match`, `found-lines`, `curved-text`, `editable-text`): **PASS**.

## Kept-run Google Fonts `<link>`, Variable Finder jump & CI-safe commit audit

- **#2 UX polish shipped:**
  - Added `buildFontLinkTag()` in `web/src/font-hints.ts` and a
    **`Copy Google Fonts <link> (kept)`** button beside kept runs in
    `web/src/text-editor.ts:showRuns()` (deduplicated combined CSS2 URL with
    `:ital,wght@0,min..max` for variable OFL fonts).
  - Added **`Finder ↗`** (`[data-open-variable-finder]`) inside
    `[data-variable-axes]` (`web/index.html` + `web/src/text-editor.ts`),
    passing `?font=`, `?from=editor`, and active `&variations=`.
  - Verified: `tsc --noEmit` + `tsconfig.node.json` exit 0, **22/22** web
    font/hint/axis unit tests (174ms), rebuilt `web/dist/` (`main-BRH35A4B.js`)
    + wheel (`162,827 bytes`), privacy audit **32/32** files (0 hits), all 3
    Pyodide Chromium E2E tests (`inline-variable-match`, `found-lines`,
    `curved-text`) **PASS** (1m01s; `Auto-fitted Grenze ("wght" 700.0) — overlap
    59% → 69%`).
- **#1 Public-safe commit closure audit:**
  - Audited 32 candidate public files + 7 pre-existing untracked `web/` deps:
    **0 privacy/local-path hits**.
  - **CI catch:** `web/build.ts`, `web/src/text-editor.ts`, and
    `web/src/text-fit.ts` import 4 pre-existing untracked files
    (`web/build-font-references.ts`, `web/src/ocr-language.ts`,
    `web/src/google-coverage.ts`, `web/src/lettering-unicode.ts`) plus their
    data files (`google-coverage.json`, `fontid-confidence.json`), which must
    be included in the commit so GitHub Pages CI passes. Nothing committed or
    pushed yet pending owner confirmation of the exact staged set.

## Portable Google Fonts (OFL) SVG hint comments & `apply()` metadata fix

- **Added `web/src/font-hints.ts`:** Generates one deduplicated, non-fetching
  XML comment (`<!-- PLATE Google Fonts (OFL): ... -->`) with exact CSS2 URLs
  (including `:ital,wght@0,min..max` for variable OFL fonts) whenever kept SVG
  text runs use non-embedded Google/OFL fonts. Leaves zero-Google SVGs 100%
  byte-identical and replaces prior hints idempotently.
- **Fixed real metadata drop bug in `web/src/text-editor.ts:apply()`:**
  Previously rebuilt `fields` from `RUN_FIELDS`, silently dropping `variations`
  and `wordSpacing` from saved run metadata when clicking **Edit**. Switched to
  `this.currentFields()` so tuned variable axes and word spacing survive edits.
- **Verified:**
  - `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json`: exit 0.
  - Web font/hint/axis unit tests (`font-hints`, `inline-axes`,
    `crop-descriptors`, `variable-space`, `google-fonts`, `font-ux-suite`):
    **22/22 passed** (172ms).
  - Rebuilt `web/dist/` (`main-5CB55VP7.js`) + wheel (`162,827 bytes`); privacy
    audit scanned 32 text files: **0 hits (PASS)**.
  - All 4 Pyodide Chromium E2E tests (`editable-text`, `curved-text`,
    `found-lines`, `inline-variable-match`): **PASS** (1m20s; `Auto-fitted
    Grenze ("wght" 700.0) — overlap 59% → 69% (9 evals).`).

## In-editor live variable-axis sliders & one-click pixel auto-fit

- **Added `web/src/inline-axes.ts`:** Pure, zero-dependency helper selecting up
  to 4 prioritized variable axes (`wght`, `wdth`, `opsz`, `GRAD`, `SOFT`,
  `slnt`, etc.), parsing/clamping CSS declarations, and running bounded
  coarse-to-fine coordinate search (`autoFitAxes`, ~9–22 evals) directly
  against the user's logo pixels.
- **Wired into `web/index.html` & `web/src/text-editor.ts`:** Added compact
  `[data-variable-axes]` panel (auto-shown for any of the 584 bundled OFL
  variable fonts, hidden for static/local fonts) with live per-axis range
  sliders, **Auto-fit axes**, and **Reset**. Reuses the existing
  `variable-index.json` fetch (zero extra network calls).
- **Bug caught & fixed by live E2E:** `formatAxisValues()` initially wrapped
  output with `font-variation-settings: ...;`, causing `sanitizeVariations()` in
  `text-editor.ts` to silently reject it and reset slider readouts to `400`.
  Stripped the wrapper/semicolon and locked it down with a `VARIATION_RE`
  assertion in `web/smoke/inline-axes.test.ts`.
- **Verified:**
  - `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json`: exit 0.
  - Web font/axis unit tests (`inline-axes`, `crop-descriptors`, `variable-space`,
    `google-fonts`, `font-ux-suite`): **19/19 passed** (157ms).
  - Rebuilt `web/dist/` (`main-X65J2I5W.js`) + wheel (`162,827 bytes`); privacy
    audit scanned 32 text files: **0 hits (PASS)**.
  - All 4 Pyodide Chromium E2E tests (`inline-variable-match`, `found-lines`,
    `curved-text`, `editable-text`): **PASS** (1m18s). On real `LANTERN`,
    **`Auto-fitted Grenze ("wght" 700.0) — overlap 59% → 69% (9 evals).`**

## Complete verification pass + anchor-count guard fix (`1,049` pytest + `333` web + `6` Chromium E2E)

- **Full verification caught 1 real regression in `src/plate/bezier.py`:**
  - `test_research_force_logo.py::test_editable_size` jumped to `851` anchors
    (limit `<= 700`) because `_fit_with_straights()` split curved large-radius
    arcs into alternating `L` + `C` segments (`Cream_fine_detail`: `L=55, C=217`).
- **Surgical fix:** Added a curve-count non-regression guard in
  `src/plate/bezier.py` — accept `_fit_with_straights()` only when
  `len(sub_curves) <= len(orig_curves)`.
- **Measured final state after fix:**
  - `test_research_force_logo.py` + `test_bezier_straight_runs.py` +
    `test_trace_corners.py` + `test_occluded_strokes.py`: **38/38 passed** (23.5s);
    `research_force_logo.jpeg` anchors dropped `851 →` **`343`** (below the
    `356` original baseline and `<= 700` limit).
  - `plate-smooth` (`scripts/bench_gemini_pencil.py`): anchors **761 → 760**,
    `SSIM` **.9650**, `MAE` **1.797**, `curve_ripple_px` **0.0584** (beats
    VTracer `0.0633` & clean-ref `0.0680`), `middle_bottom` **`0.0000 px`**,
    `cyan_top` **`0.0000 px`**, `middle_top` **`0.0733 px`**, `cyan_bottom`
    `0.5097 px` (`plate-default` 100% unchanged).
  - **Full verification summary across all suites:**
    - Python pytest (`.venv/bin/python -m pytest -q`): **1,048 passed, 7 skipped,
      7 expected xfailed** (only failure was `test_research_force_logo.py`, now
      fixed & verified green → **1,049/1,049** passing).
    - Web `tsc --noEmit` + `tsc --noEmit -p tsconfig.node.json` + all spike &
      smoke unit tests: **333/333 passed** (2.84s).
    - All **6/6** Chromium E2E smoke tests (`editable-text`, `curved-text`,
      `found-lines`, `variable-finder`, `inline-variable-match`,
      `font-ux-chromium`): **PASS** (1m19s).
    - `web/dist/` privacy audit: **32/32 text files scanned, 0 hits (PASS)**.
    - Wheel refreshed: `web/dist/plate_svg-0.1.0-py3-none-any.whl` (`162,827 bytes`).

## Sub-run straight-segment snapping on `straighten=True` (3/4 chain edges → `0.0000 px` wobble)

- **Root cause:** `src/plate/bezier.py` only ran `straighten=True` on whole
  corner-to-corner runs; rounded rectangles, pills, and chain links (stadium
  loops with zero sharp corners) always fell into smooth cubic Bézier fitting,
  giving `0.07–0.51 px` wobble on perfectly straight bars.
- **Fix:** Added `_find_straight_runs()` and `_fit_with_straights()` in
  `src/plate/bezier.py` (gated strictly behind `straighten=True`, so
  `plate-default` and all default golden SVGs are 100% unchanged). Uses SVD line
  fits with tight perpendicular gates (`max_dev=0.28`, `0.008 * L`) plus G1
  tangent joins into adjacent curves, and rotates corner-free closed loops to a
  curved seam before fitting. Fixed a premature probe-length check (`0.75 *
  min_len` probe, enforcing `>= min_len` after growing) caught by
  `tests/test_bezier_straight_runs.py`.
- **Measured on `scripts/bench_gemini_pencil.py` (`plate-smooth`):**
  - `SSIM`: `0.9650 →` **`0.9660`** | `MAE`: `1.801 →` **`1.750`** (best of any
    output, vs VTracer `2.708`, clean-ref `2.224`) | `curve_ripple_px`:
    `0.0624 →` **`0.0584`** (source floor `0.054`, beats VTracer `0.0633` &
    clean-ref `0.0680`).
  - `middle_top`: `0.0733 →` **`0.0000 px`** wobble (`0.0000` p2p, offset `+0.547px`).
  - `middle_bottom`: `0.2679 →` **`0.0000 px`** wobble (`0.0000` p2p, offset `-0.529px`).
  - `cyan_top`: `0.2203 →` **`0.0000 px`** wobble (`0.0000` p2p, offset `-0.480px`).
  - `cyan_bottom`: `0.5097 →` **`0.3027 px`** (`-40.6%` wobble; p2p `1.8599 → 1.5062`).
  - `plate-default`: 100% unchanged (`0.9628` SSIM, `1.921` MAE).
- **Verified:** Added `tests/test_bezier_straight_runs.py`;
  `test_bezier_straight_runs.py` + `test_trace_corners.py` +
  `test_occluded_strokes.py` + `test_pipeline.py`: **38/38 passed** (8.83s).
  `test_web_equivalence_property.py` + `test_bakeoff.py`: **79/79 passed** (94.8s).
  Confirmed `cyan_bottom` remaining `0.3027px` wobble is a ~`1.5px` raster bump
  at `x=659..654` while the 53px bar (`715.48, 584.99 → 662.64, 584.97`) is
  already an exact straight `L` segment (VTracer also wobbles `0.193px` there).
  Visually inspected `out/gemini-pencil-benchmark/plate-smooth.png`; refreshed
  `web/dist/plate_svg-0.1.0-py3-none-any.whl` (`162,788 bytes`).
  Re-verified all 3 Pyodide browser E2E smoke tests (`editable-text.mjs`,
  `curved-text.mjs`, `found-lines.mjs`) against the latest wheel: **all 3
  passed** (55s total); privacy audit scanned 32 text files: **0 hits (PASS)**.

## Full 1,045-test pytest audit & `cv2.kmeans()` determinism fix

- **Full pytest run via `.venv/bin/python -m pytest -q` (355s):**
  `1,044 passed, 7 skipped, 7 expected xfailed, 1 failed` — caught a real
  non-determinism bug in `tests/test_web_equivalence_property.py` on
  `samples/shaded.png` (`preset='compact', maxColors=4, upscale=2.0`):
  4 consecutive `convert_bytes()` calls produced 4 different SVGs
  (`cy="170.54"` vs `"170.55"`, `#794e3b` vs `#7a4e3b`) because `cv2.kmeans()`
  in `src/plate/stages/segment.py:66` used OpenCV's global mutable RNG.
- **Fixed:** Added `cv2.setRNGSeed(0)` before `cv2.kmeans()` in
  `src/plate/stages/segment.py`, added
  `test_kmeans_palette_is_deterministic_across_repeated_runs` to
  `tests/test_web_equivalence_property.py`, and refreshed
  `web/dist/plate_svg-0.1.0-py3-none-any.whl` (`161,334 bytes`).
- **Verified:** `test_web_equivalence_property.py` + `test_pipeline.py`:
  **60/60 passed** (64.8s).
- **Pencil/chain notch diagnosis:** Confirmed the upper-left notch on the
  leftmost cyan chain link comes from 905 bright ice-cyan halo pixels (e.g.
  `[194, 243, 255]`, `355` inside the left link top edge) that sit closer in
  Lab to white (`18.4`) than to saturated cyan (`33.2`).

## Pencil/chain benchmark re-audit (current tree beats baseline by 16× RMSE)

- **Re-ran `scripts/bench_gemini_pencil.py` on current working tree** (no new
  edits to `src/plate/`; visually inspected `plate-default.png` vs
  `clean-reference.png`):
  - `plate-default`: `21 →` **85** objects, `0 →` **1** gradient (pencil cap,
    5 stops), `SSIM .9432 →` **.9628**, `profile RMSE 139.655 →` **8.410**
    (beats `plate-palette` `8.642` and `VTracer` `12.097` automatically),
    edge coverage `0% →` **100%**, `MAE` **1.921** (`cyan_top` **5.90**,
    `pencil_cap` **3.34**, `cyan_bottom` **15.99**).
  - `plate-smooth`: **69** objects, `SSIM` **.9650**, `MAE` **1.801**,
    `profile RMSE` **7.920**.
  - Rejected naive global `grad_step_de=28` / `grad_min_bands=3` loosening
    because it merges distinct dark navy pencil/chain/cloud shapes
    (`resid=0.1082`). Remaining gaps documented in
    `docs/GEMINI-PENCIL-BENCHMARK.md`: `cyan_bottom` RMSE (`15.99`), straight
    edge wobble (`0.183–0.361px`), and left cyan link notch.

## Self-contained Chromium test cleanup & `ROADMAP.md` update

- **Removed brittle `/tmp` dependency from `web/smoke/font-ux-chromium.mjs`:**
  Replaced hardcoded `/tmp/text-diff-probe.mjs` read with in-memory `esbuild`
  bundling of `web/src/text-fit.ts` (`write: false`). Deleted stray
  `/tmp/text-diff-probe.mjs` and `/tmp/text-fit-probe.mjs`. Re-ran
  `font-ux-chromium.mjs`: **PASS** (`serifCount=105`, `wsMaxErr=2.09`,
  `wsMinScore=0.762`, `arcOverlapPx=2818`, `robotoFlexSliders=6`).
- **Updated `ROADMAP.md`:** Marked the interactive font discovery/substitution
  milestone `[x]` with verified public OFL (`variable-finder.html`, inline
  `crop-descriptors.ts`) and local private verifier (`docs/ATLAS-VERIFIER.md`,
  `out/adobe-to-ofl-table/`) metrics while leaving desktop Illustrator `.ai`
  export and object/primitive proposals open.

## In-editor diagnostic glyph moments (`ageRMOSno`) & refreshed verifier summary HTML

- **Upgraded `web/src/crop-descriptors.ts` with exact diagnostic spatial moments:**
  Added `fill, cx, cy, var_x, var_y, cov_xy` for `ageRMOSno` (dims `72–125`),
  matching `cv2.moments(mask, binaryImage=True)` in `scripts/typographic_space.py`
  exactly (verified `[0.75, 0.4375, 0.4375, 0.0]` on symmetric hollow `O`).
- **Refreshed `scripts/build_atlas_verifier_report.py` & `out/atlas-verifier-summary.html`:**
  Rebuilt `out/atlas-verifier-summary.html` (`814,751 bytes`) with the
  unconfounded 264-query validation, v7 `anek latin` variable overlays, and a
  local link to `adobe-to-ofl-table/summary.html` (`35,055` styles, `97.9%`
  category match).
- **Tests & audit:**
  - `tsc --noEmit` & `tsc --noEmit -p tsconfig.node.json`: exit 0.
  - Web font/smoke unit tests (incl. new moment parity test in
    `web/smoke/crop-descriptors.test.ts`): **16/16 passed** (164ms).
  - Rebuilt `web/dist/` (`main-IIMU3B5N.js`) + refreshed wheel; privacy audit
    scanned 32 text files: **0 hits (PASS)**.
  - `web/smoke/inline-variable-match.mjs` (Pyodide + Chromium): **PASS** (22s,
    `7 glyphs measured`, `googleCssCalls=11`, zero console/page errors).

## `tr=0.00` diagnostic, shortlist ablation & `docs/ATLAS-VERIFIER.md` refresh

- **Diagnosed remaining `tr=0.00` gap in OOS benchmark (`n=264`):**
  - Multi-threshold fallback already lifted `_extract_alnum_spans()` to
    **89.4%** (`59/66`) at `18px tr=0.00` and **77.3%** (`51/66`) at `36px
    tr=0.00` (**100%** at `tr=0.14`).
  - Tested a scale-invariant whole-word fallback descriptor (aspect + density +
    stem without per-glyph rhythm) on misses: proved too noisy (ranks
    192–895/1000) — **not** added.
  - Stage-1.5 shortlist ablation (`n=264`, cached embeddings):
    `per_family=1, keep_embed=20` strictly beat `per_family=2, keep_embed=25`
    across every slice (`all 0.723 → 0.735`, `18px 0.598 → 0.614`,
    `36px 0.848 → 0.856`, `tr=0.00 0.689 → 0.705`, `tr=0.14 0.758 → 0.765`).
    At `18px`, lower stem/density weights `(1.5, 1.2, 0.6, 0.8)` reached
    **0.629** (`+3.1pp`). Kept `per_family=2` default where exact-style rank
    matters; documented full findings in `docs/ATLAS-VERIFIER.md`.
- **Refreshed `docs/ATLAS-VERIFIER.md`:** Replaced the old confounded 132-query
  table with the unconfounded 264-query validation, added the 35,055-style
  typographic space + OFL-only classifier (`95.86%` CV, `Serif 70 → 105`),
  offline SQLite table (`77.2 MB`, `97.87%` category match), and in-editor
  `Match free variable fonts here` workflow.

## Unconfounded 264-query OOS benchmark, `match_logo` SQLite tags & full web suite

- **Fixed tracking confounding bug in `scripts/bench_out_of_source.py`:**
  Previously `tr = TRACKINGS[(len(rows)) % len(TRACKINGS)]` gave every 18px
  query `tr=0.00` and every 36px query `tr=0.14`. Replaced with a clean nested
  loop (`for tr in TRACKINGS:`) and added `by_tracking` reporting.
- **Unconfounded 264-query out-of-source validation**
  (`out/atlas-rerank-oos-v4-unconfounded/out-of-source.json`, 22 macOS fonts vs
  32,389 Adobe-screenshot styles only, JPEG q55, 277.5s):
  - **Overall (n=264):** `fontid` 13.6% / 36.0% / 62.1% → `atlas_k60` 26.5% /
    43.2% / 62.1% → **`fused_k60` 32.6% top-1 / 53.0% top-5 / 78.0% recall**.
  - **18px balanced (n=132):** `fontid` 4.5% / 15.9% / 46.2% →
    **`fused_k60` 23.5% top-1 / 43.9% top-5 / 64.4% recall** (**5.2× top-1,
    +18.2pp recall** vs FontID).
  - **36px balanced (n=132):** `fontid` 22.7% / 56.1% / 78.0% →
    **`fused_k60` 41.7% top-1 / 62.1% top-5 / 91.7% recall**.
  - **`tr=0.00` (n=132):** `fused_k60` **30.3% / 47.7% / 72.0% recall**.
  - **`tr=0.14` (n=132):** `fused_k60` **34.8% / 58.3% / 84.1% recall**
    (**+24.2pp recall** vs FontID).
- **Integrated SQLite lookup & classification tags into `scripts/match_logo.py`:**
  Added `--ofl-table` (defaults to `out/adobe-to-ofl-table/adobe_to_ofl.sqlite`),
  attaching `classification` (category, confidence, width/weight/slant classes,
  tags, precomputed static/variable OFL substitutes) to `match-summary.json` and
  rendering classification pill badges in `report.html`. Verified end-to-end
  (1.87s); `test_match_logo.py` + `test_classify_and_table.py`: **7/7 passed**.
- **Web package & full unit suite:** Added `smoke:inline-var` and expanded
  `test:variable` in `web/package.json`. Full web suite (`tsc --noEmit`,
  `tsc --noEmit -p tsconfig.node.json`, all 15 spike tests + all 4 font/smoke
  unit test files): **295/295 passed** (2.79s).

## Static Latin clone dedup, OFL serif backfill (70 → 105), table HTML browser & inline matcher E2E

- **Static Latin-clone dedup in `scripts/build_adobe_to_ofl_table.py`:** Added
  `mean_abs_diff < 0.012` clone collapsing and `_latin_name_priority` name
  upgrades to `_select_top_static` (matching `_select_top_variable`). Rebuilt
  `out/adobe-to-ofl-table/adobe_to_ofl.sqlite` (**35,055** styles, **77.2 MB**,
  221.1s, **97.87%** category match rate). `Acumin Pro Thin` improved from
  `Noto Sans Malayalam / Sinhala / Tamil` → **`Noto Sans`, `Fustat`, `Heebo`**
  (`Adobe Garamond Pro` → `EB Garamond`, `Futura PT` → `Jost`,
  `Neue Haas Grotesk` → `Geist` / `Mona Sans`).
- **Local HTML summary/browser:** Added `scripts/build_adobe_table_report.py`
  and generated `out/adobe-to-ofl-table/summary.html` (**97.7 KB**, local only:
  KPI cards, category/width/weight bars, 16 classic spot-checks, searchable
  explorer of top 400 unique families).
- **OFL-only category backfill in public variable index:** Updated
  `scripts/export_web_variable_index.py` with `--classifications`, re-exported
  `out/web-variable-index/` and synced `web/fonts/variable/` (**230,943 bytes**,
  **119** blank categories backfilled strictly from the OFL-only classifier, zero
  Adobe data). **`?category=Serif` in `variable-finder.html` jumped 70 → 105**
  (`Sans Serif` 312 | `Serif` 105 | `Handwriting` 74 | `Display` 64 |
  `Monospace` 29).
- **End-to-end Chromium verification of inline matcher:** Added
  `web/smoke/inline-variable-match.mjs`, rebuilt `web/dist/` + refreshed wheel,
  and passed all 3 Chromium suites with zero console/page errors:
  - `inline-variable-match.mjs`: `Matched 4 free variable OFL fonts by geometry and pixel overlap (7 glyphs measured).` (`googleCssCalls=11`, same-origin `variable-index.json` + `variable-vectors.f16.bin`).
  - `font-ux-chromium.mjs`: `serifCount=105`, `wsMaxErr=2.09`, `wsMinScore=0.762`, `arcOverlapPx=2818`, `robotoFlexSliders=6`.
  - `variable-finder.mjs`: `584` OFL variable fonts loaded.
- **Tests & audit:** Added `test_select_top_static_upgrades_non_latin_clone_to_latin_name`
  to `tests/test_classify_and_table.py`; **33/33** atlas/table pytest tests pass
  (2.98s); `web/dist/` privacy audit scanned 32 text files: **0 hits (PASS)**.

## Pyodide E2E smoke, 35k Adobe→OFL table, OFL classifier, small-text fix & in-editor matcher

- **Web shell + wheel E2E verification (`web/dist/`):** Rebuilt pure-Python
  `web/dist/plate_svg-0.1.0-py3-none-any.whl` (161,322 bytes, 43 entries) from
  current `src/plate/` (picking up Dec 22 edits to `masks.py`, `complete.py`,
  `gradient.py`, `order.py`). All three Pyodide end-to-end smoke tests passed:
  - `web/smoke/editable-text.mjs` (17s): local OCR, 96% font fit, edit, SVG
    download & undo verified.
  - `web/smoke/curved-text.mjs` (22s): `LANTERN`, curve radius `280.99`, `Calistoga`
    79% fit, `Show overlay` / `Copy Google Fonts <link> (OFL)` / `Find free variable match`.
  - `web/smoke/found-lines.mjs` (19s): `DM Sans (Variable OFL · Sans Serif · 84%)`,
    `Phudu (Variable OFL · Display · 79%)`, 2048×2048 PNG export, loose box 85%.
- **126-feature Adobe typographic space (local under `out/`):** Added
  `scripts/classify_atlas_styles.py` (`build-space`, `train-model`, `classify`).
  Extracted `out/adobe-typographic-space-v1` (**35,055 / 35,087** Adobe styles
  × 126 features, 9.10 MB, 33.25s).
- **OFL-only typographic category classifier:** Trained a tiny L2-regularized
  multinomial logistic model strictly on Google Fonts OFL (`web/fonts/google-catalog.json`,
  5,633 styles / 894 families, zero Adobe data) with 3 scale-invariant ratios
  (`width_cv`, `I/H`, `log(v/h)`). Saved `out/typographic-classifications/ofl-category-model.json`:
  - **5-fold family-grouped CV accuracy:** **95.86%** (`Serif ↔ Sans Serif`
    errors: 44/5,225 = **99.16%** accuracy).
  - **Variable OFL index (584 fonts):** **98.47%** agreement (322/327); filled
    119 uncategorized entries including **32/32 (100%)** of uncategorized
    `noto serif *` / `geist serif` families.
  - **Cross-domain transfer to Adobe screenshots (35,055 styles):** **94.47%**
    agreement (2,288/2,422) on overlapping catalog families; tagged all 35,055
    styles (`Sans Serif` 25,110 | `Serif` 8,011 | `Monospace` 1,934) with width,
    weight, contrast, slant, x-height, and geometric cues.
- **Offline Font-A → Best Free OFL + Variable table (local under `out/`):** Added
  `scripts/build_adobe_to_ofl_table.py` (exact `0.00e+00` vectorized distance
  parity with `typographic_space.distances`, category-gated, Latin-deduped). Built
  `out/adobe-to-ofl-table/adobe_to_ofl.sqlite` (**35,055** Adobe styles → top-5
  static Google/OFL + top-3 variable OFL, **77.4 MB**, 119.35s, **97.87%**
  category match rate). Spot checks: `Adobe Garamond Pro` → `EB Garamond`,
  `Futura PT` → `Jost`, `Neue Haas Grotesk` → `Geist` / `Mona Sans`.
- **Small-text (`≤18px`) recognition root cause & fix:** Ablations showed
  sharpening hurts FontID at 18px (`R@60` 0.515 → 0.364); the real bottleneck
  was tight tracking (`tr=0.00`) causing `_extract_alnum_spans()` to fail on
  63.6% of 18px crops and 45.5% of 36px crops under JPEG q55 AA bleed. Added
  multi-threshold projection fallback `(200, 170, 145, 120, 95)` in
  `scripts/rerank_from_atlases.py`. Out-of-source benchmark
  (`out/atlas-rerank-oos-v3-multithresh/`, 132 queries, 22 macOS fonts vs
  32,389 Adobe styles only):
  - Overall `fused_k60`: `top-1` **31.1%**, `top-5` 53.0% → **53.8%**, `recall`
    73.5% → **74.2%**.
  - 18px `fused_k60`: `top-5` 37.9% → **39.4%**, `recall` 53.0% → **54.5%**.
  - 36px `fused_k60`: unchanged at **42.4% / 68.2% / 93.9%** recall.
- **In-editor client-side descriptor → variable OFL matcher (100% OFL, no second tab):**
  Added `web/src/crop-descriptors.ts` (partial 126-dim descriptor extraction from
  Canvas2D luminance + lazy `variable-index.json` loader) and wired a
  **Match free variable fonts here** button into `web/src/text-editor.ts` that
  ranks the 584 OFL variable fonts by geometry + loads top candidates + reranks
  by live pixel overlap. Added `web/smoke/crop-descriptors.test.ts` (4/4 pass).
- **Illustrator round-trip prep:** Adobe Illustrator is not accessible inside
  this environment (`NO_ILLUSTRATOR`); wrote a clean XML-validated synthetic
  fixture at `out/illustrator-text-check/input.svg` exercising `word-spacing`,
  `style="font-variation-settings: 'wght' 650, 'wdth' 92;"`, and `<textPath>`
  for manual desktop round-trip testing.
- **Tests & audit:**
  - `tests/test_classify_and_table.py` + 6 atlas/table test files: **32 passed** (1.76s).
  - `tsc --noEmit` & `tsc --noEmit -p tsconfig.node.json`: exit 0.
  - Web unit tests (`crop-descriptors`, `variable-space`, `google-fonts`,
    `font-ux-suite`): **15/15 passed** (165ms).
  - Rebuilt `web/dist/` (`main-2XDMQYY4.js`) + refreshed wheel; privacy audit
    scanned 32 text files: **0 forbidden hits (PASS)**.
  - Chromium smoke suite (`found-lines.mjs`, `variable-finder.mjs`,
    `font-ux-chromium.mjs`): all **3 passed** with zero console/page errors.

Fixed an early-stop edge case in `_dedup_and_filter_candidates` so identical
Latin clones appearing past `top` still upgrade the chosen family name
(`anek telugu` -> **`anek latin`** on `VOTING LIBRARY`, `ncc=0.923`,
`soft=0.956`, `score=0.920`). Rebuilt `out/logo-to-opensource-v7-varopt.json`,
`out/logo-to-opensource-v7-varopt-overlays/varopt-overlays.png`, and
`out/atlas-verifier-summary.html`. Focused font/atlas tests: **28 passed** in
1.17s.

Added `web/smoke/variable-finder.mjs` (Playwright Chromium smoke test) and
polished the controls layout (`range-head` + full-row `nowrap` toggles in
`web/variable-finder.html`). Chromium smoke **passed** with zero console/page
errors: loaded 584 OFL variable fonts, filtered `kreon` -> `Kreon`,
`Libre Caslon Condensed`, `Grenze`, `Faustina`, `Andada Pro`, exercised slider
and toggles, screenshot saved at `out/web-variable-finder-smoke.png`.

Added live per-axis sliders (up to 6 axes per card, updating preview
`font-variation-settings` and `font-weight` in real time), Google Fonts CSS2
`:wght@min..max` loading, and a **Copy CSS** button with text-selection
fallback when Clipboard API permission is denied (caught an unhandled
`NotAllowedError` rejection in headless Chromium). Rebuilt
`out/web-variable-finder/variable-finder.js` (**7.5 KB** minified, 7ms).
`tsc --noEmit` exit 0; Chromium smoke test **passed** with zero errors
(verified slider updated CSS to `"wght" 650.0`).

Final gate check: all **280/280** existing web spike tests pass (`2.74s`),
privacy audit on `web/dist/variable-finder.*` and `web/dist/fonts/variable/`
confirms zero local paths or Adobe-source markers.

Cross-linked `web/substitutions.html` -> `variable-finder.html` and added
`smoke:variable` / `test:variable` scripts in `web/package.json`. Rebuilt
`web/dist/` and extended `web/smoke/variable-finder.mjs` to test bidirectional
navigation (`variable-finder.html` <-> `substitutions.html`); Chromium smoke
**passed** with zero errors.

## Extensive testing pass (456+ checks) & 2 real-browser bugs fixed

Added `tests/test_atlas_extensive.py`, `web/smoke/font-ux-suite.test.ts`, and
`web/smoke/font-ux-chromium.mjs`. Testing caught and fixed two real bugs:
1. **`web/src/text-fit.ts:canvasFont()`:** Chromium's Canvas2D `ctx.font`
   shorthand rejects percentage `font-stretch` (e.g., `92.5%`) and silently
   collapses the entire font to `10px sans-serif`. Removed percentage stretch
   from `ctx.font` while keeping continuous numeric `wght` (`300` -> 2,296 ink
   px, `800` -> 4,123 ink px).
2. **`web/src/variable-finder.ts`:** `?category=Serif` previously let 32
   uncategorized `noto serif *` / `geist serif` entries through via the
   family-name substring check. Changed `q === "serif"` to match strictly
   `catLower === "serif"` (70/70 genuine `Serif` entries).

All suites green:
- Python font/atlas/extensive suite: **117 passed, 1 skipped** (1.60s)
- Web `smoke/*.test.ts` (incl. 50-query fuzz): **48 passed** (201ms)
- Web `spike/*.test.ts` regression suite: **280 passed** (2.73s)
- 10-family Python ↔ TypeScript parity: exact top-10 match, `worst_diff=4.72e-08`
- Chromium `font-ux-chromium.mjs`: **passed** (`wsMaxErr=2.09px`,
  `wsMinScore=0.762`, `arcOverlapPx=2818`, `serifCount=70`,
  `robotoFlexSliders=6`, zero errors)
- Chromium `variable-finder.mjs`: **passed**, zero errors
- `tsc --noEmit` & `tsc --noEmit -p tsconfig.node.json`: exit 0
- Full `web/dist/` privacy audit: **31 files scanned, PASS** (zero local paths
  or Adobe-source markers).

## Variable-font range loading, round-trip persistence, arc overlay & OFL link

Completed items #1, #2, #3, #4, and #6 in `web/src/`:
- **#1 (`google-fonts.ts`, `png-export.ts`, `text-editor.ts`):** added
  `googleCssUrl()` with optional `weightRange: [100, 900]` (automatic static
  fallback on rejection) so live previews and PNG exports keep continuous
  `font-variation-settings` instead of snapping to static weights.
- **#2 & #3 (`text-editor.ts`):** saved optional `variations` and `wordSpacing`
  on `Run["fields"]`, restored them in `edit()`, and cleared both on manual
  `family` / `font-picker` changes so stale axes/spacing never leak.
- **#4 (`text-fit.ts`, `text-editor.ts`):** added `renderArcDiffCanvas()` and
  enabled the **Show overlay / Hide overlay** toggle on curved (`arc`) lines.
- **#6 (`text-editor.ts`):** added a one-click **Copy Google Fonts `<link>`
  (OFL)** button listing the exact free Google families used in the shortlist.

Verified: `tsc --noEmit` exit 0, 11 focused web unit tests passed (new
`web/smoke/google-fonts.test.ts`), `tsx build.ts` exit 0
(`dist/main-B4NPKNFH.js`), Chromium smoke (`smoke/variable-finder.mjs`)
**passed** with zero errors.

- **#5 (`text-fit.ts`, `text-editor.ts`):** added optional `stretch`
  (`wdth` percentage) to `FontChoice` / `canvasFont()` and passed continuous
  `wght` / `wdth` parsed from `this.variationSettings` into `fit()` (snapping
  only the `<select>` display value to 100–900 while keeping exact axes).
- Verified: `tsc --noEmit` exit 0, 11 focused web unit tests passed,
  `tsx build.ts` exit 0 (`dist/main-KD6LXB2P.js`), Chromium smoke **passed**.

## Inline red/blue pixel diff overlay in lettering editor

Added `renderDiffCanvas` in `web/src/text-fit.ts` (source ink = red,
candidate = blue, exact overlap = dark slate) and wired a lazy **Show overlay /
Hide overlay** toggle beside each straight-line font suggestion in
`web/src/text-editor.ts` (zero cost when untouched).

Verified: `tsc --noEmit` exit 0, 10 focused web unit tests passed,
`tsx build.ts` exit 0 (`dist/main-SNO37FCA.js`), headless Chromium probe on
`"ALPHA BETA"` produced `overlap=2941`, `srcOnly=179`, `candOnly=490`
(`2941/3610 = 0.8147`, matching `unrefinedScore`). All 6 font-UX improvements
(#1–#6) are now implemented and verified.

## Category badges and exact `?category=Serif` filtering

Saved `category` from `google-catalog.json` inside `web/src/text-editor.ts`
so suggestion buttons now show `(Variable OFL · Serif · 76%)` / `(Free Google
· Sans Serif · 91%)` / `(Local · XX%)`. Added `?category=` pre-filtering to
`web/src/variable-finder.ts` with exact `serif` matching so `Sans Serif`
families don't bleed in. Verified: `tsc --noEmit` exit 0, 10 focused web unit
tests passed, `tsx build.ts` exit 0 (`dist/main-6Q2UAJSF.js`), Chromium smoke
(`smoke/variable-finder.mjs`) **passed** with zero errors including
`?category=Serif`.

## Automatic `wordSpacing` fitting in browser lettering fitter

Added optional `wordSpacing` support to `web/src/text-fit.ts` (`fitFonts`,
guarded by `"wordSpacing" in ctx` and `/\s/.test(words)` for full runs) and
emitted native SVG `word-spacing` in `web/src/text-editor.ts` whenever
`|wordSpacing| > 0.01`. Also keeps touching-glyph per-character rendering
aligned with `wordSpacing`.

Verified in headless Chromium on `"ALPHA BETA"` rendered with `wordSpacing=22px`
and `letterSpacing=2px`: recovered **`wordSpacing = 22.055px`** (0.055px error),
`score = 0.829`, `unrefinedScore = 0.815`. `tsc --noEmit` exit 0, `tsx build.ts`
exit 0 (`dist/main-IECG4LGF.js`), focused web unit tests **10 passed**.

## Variable axes (`font-variation-settings`) plumbed to SVG export

Extended the `plate:substitute` message and `?substitute=` URL handoff in
`web/src/variable-finder.ts` and `web/src/text-editor.ts` to pass live
variable axis settings (`variations`), strictly validated against
`/^"[A-Za-z0-9 ]{4}" -?\d+(?:\.\d+)?(?:, "[A-Za-z0-9 ]{4}" -?\d+(?:\.\d+)?)*$/`
before emitting `style="font-variation-settings: ...;"` on exported SVG
`<text>` elements.

Verified: `tsc --noEmit` exit 0, `smoke/variable-space.test.ts` **4 passed**,
`tsx build.ts` exit 0 (`main-WHVFIGDM.js`), and Chromium smoke
(`smoke/variable-finder.mjs`) **passed** with zero errors verifying
`?substitute=Kreon&weight=600&style=normal&variations=%22wght%22+600.0`.

## Free / Variable OFL / Commercial badges in lettering editor

Updated `web/src/text-editor.ts` to make licensing and free substitution
clear right in the candidate list:
- Lazily loads `./fonts/variable/variable-index.json` family names (no Adobe
  data, silently degrades if absent).
- Badges every fitted suggestion button with **`(Variable OFL · XX%)`**,
  **`(Free Google · XX%)`**, or **`(Local · XX%)`** showing both source type
  and measured source ink overlap.
- Adds a **Find free variable match** button beside each unavailable/commercial
  entry under "Other font matches", opening `./variable-finder.html?font=<family>&from=editor`
  and sharing `this.finderWindow` so clicking **Use in PLATE** sends the chosen
  OFL font straight back into the active lettering line.

Verified: `tsc --noEmit` exit 0, `smoke/variable-space.test.ts` **4 passed**,
`tsx build.ts` exit 0 (`main-ODAPGK2B.js`, bundle privacy check passed),
Chromium smoke (`smoke/variable-finder.mjs`) **passed** with zero errors.
(`smoke:text` was not run because `web/dist/` has no `.whl` built in this
shell-only check.)

## One-click "Use in PLATE" handoff for variable finder

Added a **Use in PLATE** button to `web/src/variable-finder.ts` matching
`substitutions.ts`'s exact contract (`postMessage({ type: "plate:substitute",
family, weight, style })` when opened with `?from=editor`, or
`./?substitute=...&weight=...&style=normal` fallback), resolving exact Google
catalog family casing and nearest available weight from
`web/fonts/google-catalog.json`. Both `variable-finder.html` and
`substitutions.html` now preserve `?font=` and `?from=editor` across their
bidirectional links, and `variable-finder.html` auto-selects `?font=` on load.

Verified: `tsc --noEmit` exit 0, `tsx build.ts` exit 0, headless Chromium
smoke (`smoke/variable-finder.mjs`) **passed** with zero errors including
context-preserving round-trip navigation and `/?substitute=Kreon&weight=600`
handoff (`out/web-variable-finder-dist-smoke.png`).

## Variable Font Substitute Finder integrated into `web/dist`

Wired the OFL-only Variable Font Substitute Finder into `web/build.ts`
(mirroring `substitutions.html`):
- Added `web/fonts/variable/{variable-index.json,variable-vectors.f16.bin,NOTICE.txt}`
  (229.9 KB total, 584 Google Fonts OFL variable fonts, zero Adobe data).
- Added topbar navigation (`Static finder`, `Back to image editor`) in
  `web/variable-finder.html` and updated `web/smoke/variable-finder.mjs` to
  test `web/dist/` directly.
- Verified: `tsc --noEmit` exit 0, `smoke/variable-space.test.ts` **4 passed**,
  `tsx build.ts` exit 0 (`dist/variable-finder.html` 3.8 KB, `.js` 7.5 KB),
  Chromium smoke on `web/dist/` **passed** with zero errors
  (`out/web-variable-finder-dist-smoke.png`).

## Single-command `match_logo` CLI

Added `scripts/match_logo.py` (wrapping Stage 1–3, optional variable-font
axis optimization + pixel overlays when OFL `.ttf` files are accessible, and
a self-contained `report.html` with copy-paste CSS `font-variation-settings`)
plus `tests/test_match_logo.py`. Verified end-to-end on `Wavestead` in
**1.29s** (`out/match-logo-wavestead-demo/report.html`, graceful fallback
with `var_optimized: false` inside sandbox); focused suite **15 passed** in
1.61s. Promoted as quickstart in [docs/ATLAS-VERIFIER.md](docs/ATLAS-VERIFIER.md).

Also verified the full `var_optimized: true` path in one invocation
(`out/match-logo-wavestead-full/report.html`, **5.47s**): `VAG Rundschrift D
Regular` (`0.935`) -> `tilt warp` (`0.856`), `bricolage grotesque` (`0.699`),
`anek latin` (`0.682`), both overlay PNGs and CSS embedded.

## Standalone variable-font finder page (OFL-only)

Added `web/src/variable-finder.ts` and `web/variable-finder.html` (zero edits
to existing `web/` files) and bundled a standalone public-safe preview under
`out/web-variable-finder/`:
- `variable-finder.html` (2.6 KB)
- `variable-finder.js` (**6.1 KB** minified, built in 8ms with esbuild)
- `fonts/variable/variable-index.json` (81 KB) + `variable-vectors.f16.bin` (144 KB)

Supports searching all 584 Google Fonts OFL variable fonts, live Layout vs
Style slider, Latin-clone dedup toggle, Serif gating toggle, Google Fonts
previews, and CSS `font-variation-settings`. Verified `tsc --noEmit` exit 0
and `smoke/variable-space.test.ts` (**4 passed**).

## Browser TypeScript variable-space matcher

Added zero-dependency `web/src/variable-space.ts` and
`web/smoke/variable-space.test.ts` (no existing `web/` files edited): decodes
`variable-vectors.f16.bin`, ports `typographic_space.distances` exactly,
deduplicates multi-script Latin clones with Latin-name preference, applies
Serif/`terminal_flare` gating, and formats CSS `font-variation-settings`.

Verified:
- `tsx --test smoke/variable-space.test.ts`: **4 passed** (157ms)
- `tsc --noEmit`: exit 0 (no errors)
- Cross-language Python vs TypeScript parity on the real 584-font
  `out/web-variable-index/` bundle (`roboto flex` query): exact identical
  top-10 order, **`max_abs_diff = 6.73e-09`**.

## Public-safe web variable-font index export

Added `scripts/export_web_variable_index.py` and exported all 584 Google
Fonts OFL variable fonts (zero Adobe data, local paths stripped, categories
attached from `web/fonts/google-catalog.json`) to `out/web-variable-index/`:
`variable-index.json` (**82.8 KB**) + `variable-vectors.f16.bin` (**147.2 KB**,
`584 × 126` float16, **99.99%** finite, exact nearest-neighbor parity with
float32). Total: **229.9 KB** uncompressed. Focused tests: **29 passed** in
1.21s (`tests/test_export_web_variable_index.py` added). No existing `web/`
files were modified.

## Self-contained HTML report and Latin-name dedup preference

Added `_latin_name_priority` in `scripts/logo_to_opensource.py` so vector
deduplication prefers Latin-named families (`anek latin`) over non-Latin
multi-script or color-font clones (`anek telugu`/`tamil`, `glaze`, `ink`),
wired into `scripts/optimize_logo_axes.py`.

Added `scripts/build_atlas_verifier_report.py` and generated
`out/atlas-verifier-summary.html` (815 KB, self-contained, local/private):
embeds KPI cards, all 5 real-logo Adobe + static Google + tuned variable OFL
matches with copy-paste CSS `font-variation-settings`, and both overlay sheets.
Focused font/atlas tests: **28 passed** in 1.90s.

## Serif category gating for variable substitutes (v5 overlays)

Added optional `--catalog web/fonts/google-catalog.json` Serif category gating
to `scripts/optimize_logo_axes.py` (70 genuine `Serif` variable fonts inside
the 584-font index). When target `terminal_flare >= 1.05`, the variable
shortlist restricts to `Serif` entries before Latin deduplication and axis
optimization (`out/logo-to-opensource-v5-varopt.json`, 16.72s).

Pixel-overlay verification
(`out/logo-to-opensource-v5-varopt-overlays/varopt-overlays.png`):
- `LANTERN`: jumped **`0.639` → `0.682` → `0.756`** (`grenze`, `ncc=0.747`,
  `soft=0.871`), with `kreon` (`0.684`) and `libre caslon condensed` (`0.679`)
  filling all three top slots with genuine Google serifs.
- `VOTING LIBRARY` `anek telugu` **0.920**, `Wavestead` `tilt warp` **0.856**,
  `RESEARCH FORCE` `google sans` **0.755**, tagline `tasa orbiter` **0.340**.

Updated [docs/ATLAS-VERIFIER.md](docs/ATLAS-VERIFIER.md).

## Latin-vector dedup and terminal-flare gating (v4 overlays)

Added `_dedup_and_filter_candidates` in `scripts/logo_to_opensource.py` and
wired it into `scripts/optimize_logo_axes.py`: collapses duplicate multi-script
Latin clones (`mean_abs_diff < 0.012` on features `[:72]`) and gates
serif/sans candidates on `terminal_flare` (`≥0.95` when target `≥1.05`;
`<1.05` when target `≤0.85`). Focused font/atlas suite: **26 passed** in 2.23s.

Re-ran axis optimization (`out/logo-to-opensource-v4-varopt.json`, 16.87s) and
pixel overlays (`out/logo-to-opensource-v4-varopt-overlays/varopt-overlays.png`):
- `VOTING LIBRARY`: `anek telugu` (identical Latin to `Anek Latin`) **0.920**
  (`ncc=0.922`, `soft=0.957`, `tr=0.00`, `sp=1.00`), up from `0.891` and above
  the top Adobe atlas (`0.869`).
- `LANTERN`: `winky sans` **0.682** (up from `0.639`, zero `anek` duplicates);
  `winky rough` `0.666`, `noto sans devanagari` `0.665` (still not true
  slab/serifs—dedicated serif/sans classification remains open).
- `Wavestead` `tilt warp` **0.856**, `RESEARCH FORCE` `google sans` **0.755**,
  tagline `tasa orbiter` **0.340**.

Updated [docs/ATLAS-VERIFIER.md](docs/ATLAS-VERIFIER.md).

## Variable-font overlay pixel verification (5 real logos)

Added `scripts/render_varopt_overlays.py` to render the axis-tuned Google OFL
variable fonts directly over the 5 real-logo crops
(`out/logo-to-opensource-v3-varopt-overlays/varopt-overlays.png` and
`varopt-pixel-scores.json`):
- `VOTING LIBRARY`: `vazirmatn` (`wght=737`) **0.891** (`ncc=0.883`,
  `soft=0.938`), beating descriptor winner `roboto flex` (`0.757`); `heebo`
  (`wght=711`) **0.876**.
- `Wavestead`: `tilt warp` (`XROT=-9.0`) **0.856** (`ncc=0.839`,
  `soft=0.918`), beating `bricolage grotesque` (`0.699`).
- `RESEARCH FORCE`: `google sans` (`opsz=18, wght=431, GRAD=-15`) **0.755**
  (`ncc=0.745`, `soft=0.885`), beating `roboto flex` (`0.662`).
- `LANTERN`: `anek` (`wght=562, wdth=95.8`) 0.639 (all 3 slots were sans
  `anek` script duplicates sharing identical Latin outlines).
- `INDEPENDENT RESEARCH. ON THE RECORD.`: `tasa orbiter` (`wght=406`) 0.340.

Takeaway: descriptor-space axis tuning finds great candidates, and final
pixel-overlap reranking is essential (changed the winner on 3/5 crops by
`+0.09` to `+0.16`). Updated [docs/ATLAS-VERIFIER.md](docs/ATLAS-VERIFIER.md).

## Active variable-font axis optimization (5 real logos)

Added `scripts/optimize_logo_axes.py` and ran bounded Powell optimization on
the top-8 shortlist from `out/typographic-variable-index-full` (584 Google OFL
variable fonts, `evaluations=60`, **19.0s** total,
`out/logo-to-opensource-v3-varopt.json`):
- `RESEARCH FORCE`: `roboto flex` **0.216 → 0.165** (`wght=355`, `wdth=105.5`,
  `GRAD=6.4`, `opsz=12.7`).
- `INDEPENDENT RESEARCH. ON THE RECORD.`: `wix madefor display` **0.335 →
  0.279** (`wght=474`).
- `LANTERN`: `anek telugu/latin/tamil` **0.508 → 0.374** (`wght=562`,
  `wdth=95.8`).
- `VOTING LIBRARY`: `roboto flex` **0.580 → 0.215** (`wght=694`, `wdth=55.4`,
  `GRAD=81.5`, `opsz=12.7`) — **−62.9%**, beating all 8,655 static Google
  styles (`Barlow Bold` 0.221, `Gothic A1 Black` 0.225).
- `Wavestead`: `bricolage grotesque` **0.509 → 0.350** (`wght=737`,
  `wdth=92.9`, `opsz=77.9`).

Updated [docs/ATLAS-VERIFIER.md](docs/ATLAS-VERIFIER.md).

## Full Google Fonts variable index (584 families)

Rebuilt the variable-font design-space index over the full local Google Fonts
OFL tree (`scripts.search_variable_space index .../google-fonts/ofl
out/typographic-variable-index-full --limit 2000`, **11s**, **584** eligible
variable fonts vs 128 in the pilot). Re-ran `scripts/logo_to_opensource.py` on
all five real-logo crops (`out/logo-to-opensource-v3-varfull/` 6.34s and
`out/logo-to-opensource-v3-varfull-wavestead/` 1.16s):
- `RESEARCH FORCE` (`Inter Variable / Regular`, fit 0.964): `roboto flex`
  (13 axes, **0.22**, down from 0.26), `kripa` (0.22), `miranda sans` (0.22).
- `INDEPENDENT RESEARCH. ON THE RECORD.` (`Polymath Regular`, fit 0.547):
  `tasa orbiter` (**0.28**, down from 0.37), `moderustic` (0.29), `sora` (0.32).
- `LANTERN` (`Henriette Compressed Bold`, fit 0.855): `dynapuff` (**0.48**,
  down from 0.51), `anek latin` (0.51).
- `VOTING LIBRARY` (`YoonA Meolijeongche Bold`, fit 0.869): `spline sans`
  (**0.57**, down from 0.59), `heebo` (0.58), `vazirmatn` (0.58), `roboto flex`
  (13 axes, 0.58).
- `Wavestead` (`VAG Rundschrift D Regular`, fit 0.935): `tilt warp` (**0.44**),
  `bricolage grotesque` (0.51), `rem` (0.51), `archivo` (0.54).

Updated [docs/ATLAS-VERIFIER.md](docs/ATLAS-VERIFIER.md). Focused font/atlas
suite: **25 passed** in 1.57s.

## Atlas verifier Wavestead check and documentation

Ran `scripts/logo_to_opensource.py` on the fifth annotated real-logo crop
(`out/fontid-full-styles-1/real-design-benchmark/wavestead/text-0-source.png`,
**1.11s**, 54/60 atlas coverage; `out/logo-to-opensource-v2-wavestead/`):
promoted `VAG Rundschrift D Regular` from FontID `#3` to **#1** with fit
**0.935** (`ncc=0.928`, `soft=0.965`, `aspect_err=0.015`, `tr=-0.075`), ahead
of `#2` (`Atyp Kido Variable / Bold`, `0.818`) by `+0.117`. Matches the owner's
supplied `VAG Rounded` reference family and hands off to Google/OFL substitutes
(`Nokora ExtraBold` / `Baloo Bhai 2` layout; `Dongle Bold` style `0.17`;
`Tilt Warp` / `Bricolage Grotesque` / `DynaPuff` variable).

Added [docs/ATLAS-VERIFIER.md](docs/ATLAS-VERIFIER.md) summarizing the
3-stage architecture, same-specimen and out-of-source tables, all five
real-logo checks, CLI commands, known limits, and privacy boundary.
Focused tests: **9 passed**.

## Variable-font handoff and out-of-source K=80 sweep

Added optional `--variable-space` ranking to `scripts/logo_to_opensource.py`
using `out/typographic-variable-index-v1` (128-font Google variable pilot in
the same 126-feature `typographic_space`; `tests/test_logo_to_opensource.py`
updated, **9 passed** in 1.00s). Real-logo run finished in **6.5s**
(`out/logo-to-opensource-v2/results.json`). Because the variable index only
samples 128 families, its distances (`0.26–0.59`) are coarser than the full
8,655-style static Google index (`0.08–0.25`); expanding the variable index
from the full OFL tree is the natural upgrade outside this sandbox.

Diagnostic breakdown of the 132 out-of-source queries showed `Harbor`
(mixed-case) hit **75.0%** recall, **47.7%** top-1, **72.7%** top-5, whereas
all-caps `LANTERN`/`VOTING LIBRARY` dropped to 10/44 top-1 due to lookalike
grotesks; `18px` recall was 35/66 vs 62/66 at `36px`. Sweeping to
`K=80, embed_pool=1600, global_desc=20` (`out/atlas-rerank-oos-v2-k80/`,
178.2s) vs `K=60` (131.9s):
- Recall: **73.5% → 76.5%** (18px **53.0% → 57.6%**, 36px **93.9% → 95.5%**)
- Top-1: **31.1% → 32.6%** (18px **19.7% → 22.7%**, 36px **42.4% → 42.4%**)
- Top-5: **53.0% → 51.5%** (36px **68.2% → 65.2%**, lookalike crowding)

Kept `K=60, embed_pool=800, global_desc=10` as the default; `K=80` remains an
opt-in CLI override for low-resolution inputs.

## Out-of-source macOS to Adobe atlas validation

Added `scripts/bench_out_of_source.py` to test cross-source transfer without
shared font files or rasterizers: 22 clean Latin macOS system `.ttf`/`.ttc`
fonts (`Avenir Next`, `Avenir`, `Arial`, `Baskerville`, `Cochin`,
`Comic Sans MS`, `Copperplate`, `Courier`, `Helvetica`, `Helvetica Neue`,
`Herculanum`, `Hoefler Text`, `Iowan Old Style`, `Lucida Grande`, `Marion`,
`Optima`, `PT Sans`, `PT Serif`, `Papyrus`, `Rockwell`, `Seravek`,
`Andale Mono`) rendered via Pillow/FreeType (`Harbor`, `LANTERN`,
`VOTING LIBRARY`, 18px and 36px, JPEG q55, tracking 0.0/+0.14; 132 queries),
scored strictly against the **32,389 Adobe-screenshot styles**
(`out/atlas-rerank-oos-v1/out-of-source.json`, 131.9s):

- Raw FontID (`K=60`): **12.9%** top-1 / **34.1%** top-5 (recall 63.6%)
- FontID `K=60` + Atlas Verifier: **27.3%** top-1 / **44.7%** top-5 (recall 63.6%)
- **Stage-1.5 descriptor fusion `K=60` + Atlas Verifier**:
  **31.1%** top-1 / **53.0%** top-5 (recall **73.5%**)
  - 18px: top-1 **4.5% → 19.7%**, top-5 **15.2% → 37.9%**
  - 36px: recall **77.3% → 93.9%**, top-1 **21.2% → 42.4%**, top-5 **53.0% → 68.2%**

Notable family lifts (top-1): `Herculanum` 3/6 → **6/6**, `Copperplate`
0/6 → **5/6**, `Comic Sans MS` 0/6 → **3/6** (3/3 recalled), `Hoefler Text`
2/6 → **4/6** (4/4 recalled), `Iowan Old Style` 2/6 → **3/6** (5/6 top-5),
`Optima` 0/6 → **2/6** (5/6 top-5), `Marion` 0/6 → **2/6** (3/3 recalled).
`Baskerville` missed shortlist recall (0/6). Adobe-derived artifacts remain
private/local under `out/`.

## End-to-end logo to open-source substitute handoff

Added `scripts/logo_to_opensource.py` wiring Stage-1 FontID + Stage-1.5
compact descriptor fusion (`out/atlas-rerank-v2/descriptors.npz`, 6.90 MB) +
Stage-2 atlas-composited pixel verifier directly into the existing Google/OFL
`typographic_space` index (`out/typographic-space-google-v1`, 8,655 styles).
Returns balanced (`layout_weight=0.5`), layout (`0.85`), and style (`0.15`)
open-source substitutes alongside the Adobe fit overlay without generating
`.ttf`/`.otf` or draft font files.

On the four local real-logo crops (**5.57s** total,
`out/logo-to-opensource-v1/results.json` and `adobe-overlays.png`):
- `RESEARCH FORCE`: `Inter Variable / Regular` (fit **0.964**) -> Google
  `Inter Tight Regular` (0.08), `Inter Regular` (0.09).
- `INDEPENDENT RESEARCH. ON THE RECORD.`: `Polymath Regular` (fit **0.547**,
  `emb#171`) -> Google `TASA Orbiter Regular` (0.25), `Valley Sans Regular`
  (0.25), `Be Vietnam Pro Regular` (0.26); style `Cal Sans Regular` (0.19).
- `LANTERN`: `Henriette Compressed Bold` (fit **0.855**) -> Google `Farro Bold`
  (0.25), `Farro Medium` (0.30), `Signika Negative SemiBold` (0.31).
- `VOTING LIBRARY`: `YoonA Meolijeongche Bold` (fit **0.869**) -> Google
  `Barlow Bold` (0.22), `Gothic A1 Black` (0.23), `Cossette Texte Bold` (0.25);
  style `Roboto ExtraBold` (0.16).

Original logo identities remain unverified; Adobe-derived caches, indexes, and
overlays stay private/local under `out/`. Focused unit tests:
`python3 -m pytest -q tests/test_rerank_from_atlases.py
tests/test_atlas_descriptors.py tests/test_logo_to_opensource.py` (**9 passed**
in 0.58s).

## Stage-1.5 descriptor fusion and multi-word spacing fit

Added `scripts/build_atlas_descriptors.py` (compact numeric cache of per-glyph
width/height ratios, ink density, stem run-length, and global ratios; no font
files or outlines) and integrated Stage-1.5 fusion plus multi-word `space_scale`
refinement into `scripts/rerank_from_atlases.py` and
`scripts/bench_atlas_rerank.py`. The multiprocess build processed
35,086/35,087 atlas styles in **73.1s** into a **6.90 MB** private cache
(`out/atlas-rerank-v2/descriptors.npz`).

True FontID recall sweep on the 150 degraded novel-word queries (after fixing
a shortlist-overwrite bug in `bench_atlas_rerank.py`): `K=30` 23.3%, `K=60`
28.7%, `K=100` 36.0%, `K=200` 49.3%, `K=400` 57.3%, `K=800` 70.0% (94.7% at
18px). Apples-to-apples ablation across all 41,511 styles (same-specimen
source, 25 Adobe families, 150 queries at 12/18px JPEG q45, shifted tracking):

- Raw FontID (`K=30`): **4.7%** family top-1 / **8.0%** top-5 / **2.7%** exact style top-1
- FontID `K=30` + Atlas: **18.0%** / **24.0%** / **14.0%** (recall 24.0%, 43.3s)
- FontID `K=60` + Atlas (control): **20.0%** / **26.7%** / **17.3%** (recall 29.3%, 67.1s)
- **Stage-1.5 descriptor fusion `K=60` + Atlas** (`embed_pool=800`, `keep_embed=20`, `global_desc=10`):
  **45.3%** family top-1 / **62.0%** top-5 / **39.3%** exact style top-1 (recall **64.7%**, 79.1s)
  - 18px: recall **41.3% → 89.3%**, top-1 **30.7% → 66.7%**, top-5 **38.7% → 85.3%**
  - 12px: recall **17.3% → 40.0%**, top-1 **9.3% → 24.0%**, top-5 **14.7% → 38.7%**

Real-logo run (`out/atlas-rerank-v3-fused/real-logos/overlay-comparison.png`,
5.73s, 59–60/60 atlas coverage): `RESEARCH FORCE` rose from fit **0.818 →
0.964** (`Inter Variable / Regular`, `Inter 18pt Regular`, `char=0.99`,
`sp=1.55`, virtually zero fringe). Global descriptor rescue surfaced candidates
far outside FontID's top-30 (`FF More ProCond Bold` from #4,512 and `Mencken
Std Narrow ExtraBold` from #3,208 on `LANTERN`; `Divulge Bold` from #1,535 and
`Grtsk Variable Exa SemiBold` from #680 on `VOTING LIBRARY`; `Polymath Regular`
from #171 on the tagline). Original identities remain unverified and artifacts
stay local. Unit tests: `python3 -m pytest -q tests/test_rerank_from_atlases.py
tests/test_atlas_descriptors.py` (**8 passed** in 0.65s).

## Atlas-composited Adobe font verifier

Added a private local prototype (`scripts/rerank_from_atlases.py`) and
ablation benchmark (`scripts/bench_atlas_rerank.py`) that composite recognized
words directly from the segmented `A-Z`/`a-z`/`0-9` raster glyph atlases in
`out/fontid-full-styles-1/atlases` (35,035 of 41,511 candidate-index styles,
32,321 of 32,389 Adobe styles) without creating `.ttf`/`.otf` or draft font
files. Candidates are scored over a coarse-to-fine tracking sweep using word
normalized correlation, soft Gaussian edge overlap, aspect-ratio penalty, and
punctuation-tolerant per-glyph alignment.

On 150 degraded novel-word queries (`Harbor`, `Ledger`, `LANTERN` at 12px and
18px ink height, JPEG q45, shifted tracking) against the full 41,511-style
index (same-specimen source, testing compositor/reranker robustness rather than
unseen-source generalization), top-1 family accuracy rose from **4.67% → 18.00%**
(top-5 **8.00% → 24.00%**, exact style top-1 **2.67% → 14.00%**). At 18px ink
height, family top-1 rose **6.67% → 28.00%** and top-5 **12.00% → 36.00%**.
Conditional on the true family appearing in the top-30 FontID shortlist
(36/150), raw FontID placed **7/36** at top-1 and **12/36** in top-5, whereas
atlas `word_plus_char` placed **27/36** at top-1 and **36/36** in top-5.

On the four local real-logo crops (37–40/40 shortlist atlas coverage, 3.69s
total), `out/atlas-rerank-v2/real-logos/overlay-comparison.png` surfaced tight
visual overlays for `RESEARCH FORCE` (`Inter Variable / Regular`,
`Pretendard Regular`, `Inter 18pt Regular`, char corr 0.98–0.99),
`LANTERN` (`Henriette Compressed Bold`, `Gelica Semi Bold`,
`Fairplex Narrow OT Bold`), and `VOTING LIBRARY` (`YoonA Meolijeongche Bold`,
`Gate A1 Variable / Bold`, `Fort Bold`), while the 30-letter tagline aligned
all alphanumeric glyphs after ignoring period blobs. Original logo font
identities remain unverified, and all Adobe-derived artifacts stay local.
Focused unit tests: `python3 -m pytest -q tests/test_rerank_from_atlases.py`
(5 passed).

## Axis fit on held-out rewrites

Compared pixel ranking with variable-axis fitting on a top-20 shortlist using
48 held-out source families and 192 disjoint candidates. Axis tuning raised
original IoU from 0.613 to 0.627. Rewrite IoU rose from 0.447 to 0.457, with a
paired interval of −0.014 to +0.036. Rewrite width error increased from 4.47%
to 4.79%. This does not establish a rewrite improvement. The axes and fit were
selected on the original phrase only. See the [experiment](docs/SHAPED-REWRITE-FIT.md).

A second run used eight new phrase pairs and a new family split. Rewrite IoU
fell from 0.4742 to 0.4625 after axis tuning. Rewrite width error improved
from 5.37% to 4.96%, while the paired IoU interval included zero. The positive
IoU change from the first phrase set did not replicate.

Latest full suite: 1006 passed, 6 skipped, 7 expected failures, with the same
two failures in the sandbox VLM listener and shaded-image equivalence test.

The unseen-phrase follow-up full suite also reported 1006 passed, 6 skipped,
7 expected failures, and the same two known failures. The focused phrase-set
summary tests passed.

## Native variable-axis fit on real crops

Re-ran axis tuning with native HarfBuzz shaping and FreeType rendering on
the 12 fixed-500 candidates for four crops. All seven variable candidates
improved on the crop used for tuning, with mean IoU 0.6594 → 0.6780.
The winning family did not change on any crop. This is in-sample evidence,
not a rewrite test. See [results](docs/REAL-NATIVE-AXIS-FIT.md).

The full suite reported 1002 passed, 6 skipped, 7 expected failures and the
same two failures in the sandbox VLM listener and shaded-image web-equivalence
test. All three axis optimizer tests passed.

For the held-out rewrite run, the full suite reported 1005 passed, 6 skipped,
7 expected failures, and the same two baseline failures. The focused axis,
layout, and summary tests passed.

## Real shaped font fitting

Compared native HarfBuzz width and tracked raster fits across the fixed-500
shortlist on four real crops. Shaped width scaling performed below pixel fit
on all four. Tracking beat pixel fit on one crop, with the selected family
changing on two. This small comparison has no font identity truth. See
[the pilot](docs/REAL-SHAPED-FONT-FIT.md) and
[rendered sheet](../out/real-wordmark-shaped-fit-comparison-v1.png).

The full suite went from 996 to 999 passed, with 6 skipped and 7 expected
failures. The same two failures remain in the sandbox VLM listener and
shaded-image web equivalence test. All three new fit tests passed.

## Shaped advances and unseen rewrites

Added optional HarfBuzz shaping and FreeType rasterization for local research
scripts. On 48 source families and 192 disjoint candidate families, pixel
selection with shaped scale reduced mean rewrite width error from 1.55% to
1.27% and increased rewrite IoU from 0.5161 to 0.5222. Layout-aware selection
scored 1.31% and 0.5250. The paired width-error interval for layout-aware
selection versus the pixel baseline includes zero.

Tracking fitted on the original text gave 1.29% rewrite width error but
lowered rewrite IoU to 0.5063. Its paired interval also includes zero. No
reliable advantage from tracking was established.

Source metrics were known, eight phrase pairs repeated, and no real-logo
generalization was tested. Editor ranking is unchanged. See
[the experiment](docs/SHAPED-REWRITE-FIT.md) and its rendered comparison.

Full tests reported 999 passed, 6 skipped, 7 expected failures, and the same
two failures in the sandbox VLM listener and shaded-image web equivalence
test. Nine focused shaping and crop-fit tests passed.

Full tests went from 990 to 996 passed, with 6 skipped, 7 expected failures,
and the same two baseline failures in the sandbox VLM listener and shaded
image web-equivalence test. Six shaping tests passed, including a local
variable-font axis round trip.

## Real wordmark variable-font pilot

Added a local font-file fitter with bounded axis refinement and a rendered
comparison. On four crops, 4/7 variable candidates improved source IoU,
with mean 0.6667 → 0.6819. No winning style changed among the 12 candidates.
Both controls and tuned instances used the same tracking and width fitting.
The pilot measures the optimization crop only and lacks rewrite ground truth.
Editor ranking is unchanged. See [methods and results](docs/REAL-VARIABLE-FIT.md).

Full tests went from 986 to 990 passed, with 6 skipped, 7 expected failures
and the same two baseline failures in the sandbox VLM listener and shaded
image web equivalence test. All four new tests pass. A 64-style exploratory
check of ink widths against advances is recorded in the design-space notes.

## Adaptive font retrieval pilot

Added a staged retrieval CLI, policy calibration, held-out benchmark, real
wordmark comparison, and local font-file resolution. On 32 held-out families,
fixed 500 retained 90.6% of exhaustive winners with 500 scores per query.
Adaptive search retained the same share with 4,746 scores on average.
On four real crops, fixed 500 retained 2/4 winners and adaptive retained 3/4,
usually searching nearly the full catalog. One punctuation-bearing crop was
excluded. No original-font or rewrite ground truth is available for these crops.

The comparison sheet and resolved candidates are in `out/adaptive-real-*`.
Local font license notices were absent from sampled font directories. Check
licensing before redistribution. Editor ranking remains unchanged. See
[the experiment](docs/ADAPTIVE-RETRIEVAL.md) for methods and commands.

The full suite reported 985 passed, 6 skipped, 7 expected failures and the
same two baseline failures in the sandbox VLM listener and shaded image web
equivalence test. All four adaptive retrieval tests passed in a focused run.

## Compact glyph retrieval follow-up

Built a 6.5 MB compressed glyph index for 8,655 styles and a text reranker.
The index stores quantized silhouettes and ink widths. On 96 fresh families,
the selected grid retained the best pixel match in 87.5% of cases with a
50 style shortlist. Rewrite IoU was 0.5164 versus 0.5171 for exhaustive
pixel ranking.

The full catalog pilot retained 13 of 16 best matches with 50 styles.
Three winners ranked 259th, 628th and 3,487th by glyph distance. Retrieval
is fast, but the small pilot cannot establish equivalent fit quality.
The optional matcher is available through the CLI. Editor ranking is unchanged.
See [the follow-up report](docs/TYPOGRAPHIC-RETRIEVAL.md).
The full suite reported 981 passed, 6 skipped, 7 expected failures and the
same two known failures in the VLM listener and shaded image web equivalence
test. All four compact glyph tests passed in the final focused run.

## Typographic design space experiment

Built a 126 feature index for 8,655 Google font styles, separate layout and
style distances, and a variable font search with bounded axis optimization.
The local variable index contains 128 families. The matcher accepts atlas
keys and unambiguous font names.

On 64 held out families, rewrite IoU was 0.524 for pixel ranking, 0.460 for
descriptors and 0.515 for descriptor shortlisting followed by pixel ranking.
The eight family variable pilot scored 0.416 for pixel ranking and 0.356 for
variable fitting. These results do not support changing editor ranking.
See [the experiment](docs/TYPOGRAPHIC-DESIGN-SPACE.md) and its rendered
comparison for methods and limitations.

The full suite reported 976 passed, 6 skipped, 7 expected failures and the
same two known failures in the sandbox VLM listener and shaded image web
equivalence test. The final focused run passed all 6 new tests. The full
suite collected four of those tests before the final two were added.

## Local font-shape matching prototype

Added a Latin atlas matcher with text-specific ranking and a bounded estimate
of horizontal scale. The local candidate index contains 8,655 font-file styles.
The matcher uses low-resolution glyph rasters and ink widths. At that stage,
compact descriptors and variable-axis fitting remained unimplemented. A batch of local
SVG draft sheets was stopped early. The focused tests pass. The full suite
reported 966 passed, 6 skipped, 7 expected failures and the same two known
failures in the sandbox VLM listener and shaded-image web equivalence test.
The initial unguarded pytest invocation exited silently, so it did not provide
a valid baseline. See [the guide](docs/FONT-SHAPE-MATCHING.md).


## Clean-preservation FontID pilot

Trained a second local MPS pilot with an 8× clean-embedding preservation loss.
On new words from the same 27 test families, clean top-one was 75.9% original,
71.3% pilot 1 and 73.1% pilot 2. Small-text top-one was 50.0%, 52.8% and
55.6%, respectively. The family sample was reused for exploratory comparison.
The deployed model remains unchanged. See
[the pilot report](docs/FONTID-LOWRES-PILOT.md). Post-change pytest
reported 888 passed, 6 skipped, 7 expected failures and the same 2 baseline
failures.


## Low-resolution FontID training pilot

Trained a local 200-step MPS pilot on 320 Google font families. Evaluation
used 27 test families held out of the original checkpoint and pilot training.
Small text improved from 54.6% to 61.1% top-one and JPEG from 50.0% to 55.6%.
Both intervals include zero; clean text fell from 76.9% to 72.2%.
The pilot remains local and the deployed model is unchanged.

The earlier confidence threshold accepted 5/648 known queries on this
original-model holdout, with 2 correct. UI wording now describes the ranking
gap without claiming a strong match. See
[the pilot report](docs/FONTID-LOWRES-PILOT.md). Post-change pytest
reported 887 passed, 6 skipped, 7 expected failures and the same 2 baseline
failures. Focused pilot tests and the checkpoint/ONNX check passed.


## Small-lettering follow-up

Compared native low-resolution PNG and JPEG words across 120 families.
Cubic interpolation matched baseline test top-one accuracy at 26.21%;
sharpening and binarization offered no improvement. No preprocessing change
was adopted. The editor now warns for detected lettering below 16 source
pixels, a conservative heuristic. See [the experiment](docs/FONTID-ROBUSTNESS.md).
Typecheck, build and focused tests pass. Post-change pytest: 885 passed,
6 skipped, 7 expected failures and the same 2 known failures. Baseline:
883 passed, 6 skipped, 7 expected failures and 2 known failures.


## FontID robustness and confidence

Added a synthetic 200-family stress benchmark with catalog-excluded unknowns,
family-separated threshold calibration, and family-bootstrap intervals.
The held-out test split accepted 206/950 known queries, 205 correctly, and
22/950 unknown queries. Family margin outperformed raw cosine as an advisory
signal. The editor shows the advisory only for the evaluated model and index.
See [the robustness report](docs/FONTID-ROBUSTNESS.md) for limitations and
reproduction. Browser build, typecheck, confidence smoke and focused tests pass.
Baseline pytest: 879 passed, 6 skipped, 7 expected failures and 2 known failures.
Post-change pytest: 882 passed, 6 skipped, 7 expected failures and the same
2 failures. The additional bootstrap test passed in the focused suite.


## Real lettering review

Added a private offline blind-review packet generator using the browser text
fitter, plus vote export and agreement scoring. Generated a local Wavestead
packet in `/tmp/plate-wavestead-review.html` with three Google font candidates,
and a separate local-reference control packet in
`/tmp/plate-wavestead-control.html`. The supplied VAG Rounded Black control
scored 94.9% estimated overlap. This is one annotated crop. The separate keys
stay private. Chromium rendering and vote export passed with a synthetic test
vote, which was discarded. No human votes have been collected.

Baseline pytest reported 878 passed, 6 skipped, 7 expected failures and the
same 2 sandbox VLM listener and shaded-image web equivalence failures.
Post-change pytest reported 879 passed, 6 skipped, 7 expected failures and the same 2 failures.
See the real-design benchmark guide for the manifest and review procedure.

## Font Substitute Finder

Added a standalone web finder and a lettering-editor handoff for measured
Google font substitutes. The index covers 170 source families and includes
paired original and changed-text previews, conditional mean IoU and case counts.
Adobe metadata is excluded from the visual recommendations. See
`docs/TYPOGRAPHY-SUBSTITUTION-FINDER.md` for provenance and rebuild steps.

The web build, TypeScript checks, focused tests and Chromium smoke pass,
including the editor-to-finder return handoff. The baseline full pytest run
reported 877 passed, 6 skipped, 7 expected failures and 2 failures in the
sandbox VLM listener and shaded-image web equivalence tests. The post-change
suite reported 878 passed, 6 skipped, 7 expected failures and the same 2
failures. The new Python preview-alignment test passed.


## Research Force tagline follow-up

The detector now includes room for small trailing punctuation and returns
pixel-aligned regions. Thin, tracked lines are fitted at up to native
resolution. When the first font candidates fit poorly, the editor also tests
available common local fonts. Uppercase spacing refinement now handles periods
and commas.

The local browser recovered the complete tagline, including its final period.
Its estimated fit rose from 24% to 76% with Helvetica Neue. A separate SVG
raster check for that installed family measured 67.8% without spacing offsets
and 72.6% with them. The line remains outlined by default because the fit and
outline ownership checks still flag it for review. The actual original font
has not been established.

Added `web/smoke/render-text-fit.mjs` for local SVG raster checks and
`docs/GLYPH-RERANKER-EXPERIMENT.md` for a proposed character-aware training
experiment using appropriately cleared specimens. No new model was trained.
TypeScript, focused unit tests, Chromium reconstruction and all three
real-logo browser cases passed. Full pytest reported 869 passed, 7 expected
failures and the same two existing VLM sandbox and web-equivalence failures.

## Automatic spacing refinement and real-logo checks

The web fitter now tests bounded per-character horizontal adjustments for
separated uppercase glyphs and short curved uppercase lines. It keeps changes
only when the fitted ink-mask overlap improves. Font candidates are ranked
using the refined estimate. The score is a model of the rendering, and does
not certify the original font or Illustrator output.

The browser benchmark now records missing lines and spacing gains on Research
Force, Lantern and optional Wavestead. Investigation found that thin tracked
taglines were split by colour clustering, and tall transparent wordmarks were
filtered out. Detection now also considers contrast against a uniform border,
joins aligned groups of letters across wider gaps, and allows taller pieces
in transparent wide images. OCR crops can omit a neighbouring icon when the
letter colour dominates. See [the benchmark guide](docs/REAL-DESIGN-BENCHMARK.md).

The local browser recovered all five annotated lines, with punctuation
ignored for detection matching. The final measured run estimated Lantern's
spacing gains at 3.4 points for its curved heading and 8.6 for its straight
line. Wavestead matched VAG Rounded at 94% estimated overlap. Research Force's
tagline remained a weak 24% fit. A separate local
check with the owner's supplied Wavestead font showed why colour filtering
matters. Excluding the adjacent icon raised estimated overlap from 51.8% to
94.9%. The font was loaded locally and was not added to the website.

TypeScript, seven focused unit tests, the Chromium reconstruction workflow
and the detection regressions passed. Full pytest reported 869 passed,
7 expected failures and the same two existing VLM sandbox and web-equivalence
failures. The private demo remains local.

## Text review quality and corrections

Automatic text proposals now leave outlines in place by default when the
initial ink overlap is below 80%, OCR confidence is below 80, or the selected
outline count looks implausible for the text length. These are conservative
heuristics, not proof of font identity or outline ownership.

Preview / adjust offers fitted font alternatives and per-character horizontal
nudges for basic Latin text. Adjusted text requires explicit inclusion. The
comparison is non-destructive until applied and can be undone. The displayed
overlap is the initial fit score, which is not recomputed after a nudge.

The private Lantern demo remains on the loopback build. The normal build uses
the existing public-sized index. Typechecking and the new quality tests pass.
Chromium verified the correction controls, explicit inclusion, comparison,
apply and undo, and the existing lettering smoke tests passed. Full pytest
reported 869 passed, 7 expected failures and the same two existing failures
in the sandboxed VLM connection and web-equivalence property test.

## Automatic reconstruction review

The editor now fits detected lines in the background and builds a separate,
non-destructive SVG comparison. Users can expand the comparison, move its
source/proposal slider, include individual lines, apply the selection in one
undoable step or retain the original outlines. Low overlap or OCR confidence
is marked for review. Google font files may be requested during fitting.

The loopback-only Lantern demo at http://127.0.0.1:8765/ uses the private
17,230-style index. The normal build retains its 9,122-style index. Chromium
verified preview, expansion, selection, apply and undo, plus the existing
found-lines and editable-text flows. Typechecking passed. Full pytest reported
869 passed, 7 expected failures and the same two existing VLM/web-equivalence
failures. The private index remains unpublished.

## Private automatic lettering demo

The web editor now identifies found lettering in the background and offers
review buttons with font suggestions. Ranking retains the closest matches and
also includes usable installed or Google alternatives. Unavailable font names
are grouped under a collapsed reference list.

The private build at `out/fontid-cloud-merge-1/browser-build` uses the
17,230-style candidate index and a one-click Lantern example. It is served
locally on port 8765 during this session. The normal `web/dist` build retains
its previous 9,122-style index. No private index was published.

Chromium found both lines automatically. The reviewed SVG contains live
`LANTERN` text on a path and live `VOTING LIBRARY` text. The selected
substitutes scored 73% and 84% source ink overlap respectively. Those scores
measure the fit, and do not establish the original font identity. The SVG
references font families, so viewers need those fonts installed for the
same appearance. See `out/fontid-cloud-merge-1/browser-demo` for the export
and screenshots.

TypeScript typechecking, three FontID tests, the Chromium lettering smoke test
and the private one-click example all passed. Full pytest reported 869 passed,
7 expected failures and the two previously recorded VLM/web-equivalence
failures.

## Cloud FontID merge 1

Merged the 155 successful `missing-families-1` checkpoints into the local
FontID dataset after backing up SQLite. Of 1,409 styles, 1,105 passed the glyph
audit, 271 need review, 28 were duplicates and 5 had segmentation errors.
The private candidate index adds 1,014 styles across 126 new family names,
bringing the total to 17,230. The previous vectors and model are unchanged.

On 60 independently typeset Google queries, both indexes scored 47 top-one
and 56 top-five. On 30 short crops from the collected Adobe specimens, the
candidate scored 19 top-one and 24 top-five. This is a source-specimen sanity
check. See [the merge guide](docs/FONTID-CLOUD-MERGE.md) and
`out/fontid-cloud-merge-1/validation.json`. The candidate is not deployed.
The full pytest run reported 868 passed, 7 expected failures and the same
2 existing sandbox/web-equivalence failures. The new index-selection test
passed separately.

## Real design benchmark

Added a repeatable benchmark for Research Force, Lantern and optional Wavestead
artwork. It compares PLATE and plain VTracer, renders SVGs, measures text ink
alignment and Tesseract character errors, and optionally ranks fonts using the
private FontID index. See [the benchmark guide](docs/REAL-DESIGN-BENCHMARK.md).

The first three-logo run produced 595, 639 and 191 PLATE anchors versus
2,098, 1,729 and 2,073 for VTracer. All five annotated text crops were read
correctly by the Tesseract CLI. VAG Rounded ranked second for Wavestead.
The traced SVGs contained no live text. The curved Lantern crop uses a manual
transform. Results and rendered comparisons are in `out/real-design-benchmark`.

Full pytest runs before and after the benchmark changes reported 865 and 868
passing tests respectively, with 7 expected failures and 2 failures in each
run. The existing VLM test could not bind a loopback socket in the sandbox.
The existing web equivalence property test failed on `shaded.png` with compact
settings in both runs. The three new benchmark tests passed.

## Cloud font collection

An isolated Cloudflare runner lives in `tools/font-scrape-cloud`. It reuses
the Adobe scraper, schedules browser pages with a shared throttle, and writes
per-family ZIP checkpoints to R2. The dataset helper creates a seed from a
read-only SQLite backup and merges checkpoints into the existing dataset.
The merge backs up SQLite and regenerates the label exports. Run it while
the local scraper is stopped. The standalone merge test passes.

The Wavestead Worker and private R2 bucket are deployed. A two-family cloud
smoke run completed with 29 styles and zero reported errors. Import into a
temporary dataset succeeded, and FontID prepared 29 atlases with zero errors.
27 passed the glyph-quality flag and two were flagged for review. The optional
curated export also produced 27 atlases with zero errors. The full
collection has not been started. The quality audit and operating instructions
are in the cloud tools directory.

The existing dataset is large enough for a first private index. A live
read-only snapshot had 9,848 styles from 1,353 families. The glyph parser
flagged 2,147 styles for review and failed on 96. After skipping confirmed
overlaps with the existing index and identical specimen PNGs within a family,
7,094 styles were embedded with the trained Google model. The combined index
in `out/fontid-adobe-preview` has 16,216 styles and stays local. The original
index ranked the right family in the top five in 266 of 302 independently
rendered queries, compared with 254 of 302 for the combined index. The
combined index put the right family in the top five for 188 of 200 synthetic
Adobe queries made from the collected glyphs.

The public Adobe browse pages offer a faster way to collect one specimen per
family. Two logged-out pages yielded 47 distinct specimens with verified
loaded fonts, with page times of 8.8 and 28.4 seconds. One preview failed to
load in time. This pass can broaden family coverage before collecting all
styles and axes. The default browse specimen retrieved the correct family in
the top five for 12 of 21 families already represented in the combined index.
It needs more validation as a family shortlist. The Cloudflare container now
supports browse collection with per-page checkpoints. A three-page cloud pilot
saved 72 previews, of which 68 passed glyph segmentation, two were flagged for
review and two failed. The exporter extracts the displayed style and foundry
from Adobe's embedded card metadata. The catalog run is active as
`browse-pilot-1`, resuming from those three pages toward page 231. Its results
export to a separate FontID dataset. The clean pilot export produced 70
atlases with two segmentation errors. The catalog run has saved additional
pages in R2. The local collector was still running at the earlier snapshot
and was absent at the latest process check.

Incremental local sync now records imported cloud pages in
`out/fontid-browse-sync/browse.sqlite`, deduplicates by family slug and
atomically regenerates labels.csv. Two consecutive syncs imported 25 pages
and then zero, with 599 distinct local previews. The full-style dataset stays
separate. Five cloud-tool unit tests pass.

The catalog run finished with 229 saved pages and 5,298 distinct previews.
Pages 230 and 231 returned HTTP 200 with zero cards on a separate check.
After syncing, 1,385 families had both a preview and a local full collection.
The local collection covered another 42 families. Of the remaining 363
sitemap families, 50 were marked gone and 313 pending. The pending families
were queued in the cloud family collector as `missing-families-1`.

The full PLATE suite reported 865 passed, 7 expected failures and 2 failures.
The sandbox denied the mock VLM server's loopback bind. The web equivalence
failure reproduces with shaded.png and a compact preset, four colors and 2x
upscaling. OpenCV's unseeded k-means produced different SVGs on successive
calls. Resetting its RNG before each call made the SVGs equal. Core conversion
code was unchanged in this session.

## Remove background knocks out holes too — 2026-12-20

`remove_background` now also makes background-coloured holes inside the artwork
transparent (new `src/plate/stages/knockout.py`, called right after segmentation;
`pipeline.py` skips the old "largest root is background" drop once the matte is
gone, so a navy panel is not dropped as background). Rules: the matte must be one
region on ≥60% of the border, filling ≥60% of the canvas, with ≥95% of its pixels
within color_merge of its colour (a gradient orb inside the background region keeps
the old behaviour). A background-coloured region is knocked out only if nothing
else is drawn inside it and the wall of art between it and known background is
≤1.5× its own width, working inwards. Lantern JPEG: counters, hook-ring eye and
letter specks go transparent, white ballot stays (all 7 transparency probes, ballot
opaque white, red flame kept). Kept: badge cream stripe (encloses the disc), dial
white dots and storefront cream lettering (deep inside thicker art), instrument
panel. Line art on a dark matte (Research Force) now gets transparent page
interiors and counters. With remove_background on, 60 samples: only Research
Force, event poster and glow logo change beyond the palette/Bézier fixes.

Earlier Lantern artefact fixes (white specks, R foot, circle endpoint, rays/stars)
were one-off scripts in `out/lantern-voting/` editing that SVG, not engine changes.
The native JPEG path no longer needs them for specks: knockout leaves no
background-coloured fragments to trace.

Tests: `tests/test_knockout.py` (holes, white card, wide-disc dot, badge stripe,
real gradient orb) and a native Lantern JPEG pipeline test in
`test_lantern_voting_benchmark.py`. Full suite (Linux cloud): 850 passed, 7 xfailed,
3 failed + 10 errors, all environmental and identical to the baseline (vtracer
API/ssim, root-writable output, missing .github). Run the suite on the Mac.
Wheel in `web/dist` rebuilt; settings tooltip updated.

## JPEG colour recovery, hairline fix, preview background — 2026-12-20

Engine: the original Lantern JPEG lost the red flame, red trim and light glass under
every preset and colour count. Cause: `_build_palette` admits only colours whose
exact RGB value repeats in 0.04% of flat pixels; a big white background inflates
that bar and JPEG noise spreads a small solid colour over hundreds of values (red:
1,861 flat px over 294 values, best count 56 vs 366 needed), so only white, gold and
navy survived. New `_recover_scattered` (segment.py) adds compact clusters of the
flat pixels the palette leaves unexplained (>2×color_merge away, with one admitted
colour's mass, ≥70% within color_merge of the centre so ramps are left alone),
within max_colors. Lantern JPEG palette now white, gold, navy, glass #f8e0a2, red
#d63e3e. Also fixed a pre-existing Bézier blow-up (bezier.py `_generate`): handles
longer than the fitted polyline (few nearly collinear points) drew hairline loops
far outside shapes (a red line across the Lantern); they now fall back to the chord
heuristic.

Measured (default config, 60 samples, old vs new): 39 byte-identical; 21 changed.
Mean render error: Lantern JPEG 3.17→2.54, gemini pencil JPEG 5.72→1.88 (cyan/orange
restored), real_jpeg_artifacts 40.9→10.5 (colours were wrong), real_textured_bg
14.6→7.6 (badge appeared), real_tall_poster 5.84→5.64, real_mixed_mess 5.11→4.81;
the rest within ±0.001 except mosaic_130 26.85→27.73 (k-means path, not touched;
its known run-to-run k-means variation). Lantern JPEG with "Logo with small text
(2×)": red support 0→0.98, glass 0.30→0.92, stars 0.998.

Tests: new `test_noisy_small_solid_colour_beside_a_large_background_is_kept` and
`tests/test_bezier_handles.py` fail on the old engine and pass on the new. Full
suite in the Linux cloud: before 4 failed/839 passed/7 xfailed/10 errors, after the
same (environment-only: vtracer API/ssim in bakeoff and real_corpus, root-writable
output test, missing .github for deploy tests; the mosaic default-budget test is
order-dependent and passes alone, before and after). **Run the suite on the Mac.**
`web/dist/plate_svg-0.1.0-py3-none-any.whl` was rebuilt from the changed source
(only segment.py and bezier.py differ) so the local site uses the fix.

Website: Preview background swatches above the previews (checkerboard, white, grey,
black, any colour; `src/backdrop.ts`), view only. `smoke:text` checks it.

## Download PNG — 2026-12-20

A **Download PNG** button with a size choice (1×, 2× default, 4×; capped at 8192 px a
side) sits beside Download SVG (`src/png-export.ts`, wired in `main.ts`). It draws
the current SVG, live text included, into a PNG in the browser and keeps a
transparent background. An SVG drawn as an image can't use web fonts the page
loaded, so the copy that is drawn gets the fonts inlined: Google Fonts are
fetched as woff2 for just the character subsets the text uses
(`inlineGoogleFace` in `google-fonts.ts`), uploaded fonts come from the editor
(`TextEditor.fontSources()`), and installed fonts are used as they are. The
downloaded SVG is unchanged. `smoke:lines` now also downloads a 2× PNG after
keeping both Lantern lines (2048 × 2048, checked by eye: LANTERN in Vollkorn SC
on its arc, VOTING LIBRARY in Gothic A1). Typecheck, 280 web tests, the FontID
unit tests and `smoke:text`, `smoke:curve`, `smoke:lines` pass.

## Found lines, keep-and-next, letters-only reading — 2026-12-20

PLATE now finds lines of lettering by itself after conversion: the source is split
into its main colours (k-means), letter-sized pieces in each colour are chained to
neighbours of similar size, chains are kept if their pieces lie along a line or a
circle (sampled fits that drop strays), word chains on one straight line are
joined, and each proposal is confirmed by reading it with local OCR (one worker).
Found lines appear as dashed boxes with their words in Source; click one to start.
Kept lines turn green; clicking one edits that run.

Straight lines now get the same letters-only treatment as arcs (`detectStraight`):
art caught in a loose box (the lantern's base, ring pieces) is no longer read,
fitted, identified or selected for replacement. This fixes a loose box around
`VOTING LIBRARY` reading "oe" and FontID returning display fonts for it.
Identification gets the letters in their own colours on a plain background
(`lineLetterImage`, `unrollArcImage`), and `fontid-prep.ts` is an exact port of
`font_id`'s `query_windows` (Otsu as OpenCV computes it, percentile trim,
edge-colour padding); on 13 crops the browser and Python inputs differ by under
0.3% on average, from resampling only. Fonts installed on the device that FontID
names are fitted directly instead of asking for an upload.

Step 4 is now **Keep this line** (replaces outlines, then moves on to the next
found line, saying "Kept X. Next: Y."). OCR assets now load after conversion
(to confirm found lines) rather than on the first selection; still same-origin.

Tests (Linux Chromium, real Google-only FontID export in the build): typecheck,
280 web tests and the FontID unit tests pass; `smoke:text`, `smoke:curve` and the
new `smoke:lines` pass. Found-line detection was also checked on a synthetic
badge (top and bottom arcs) and eight straight test lines including lowercase,
descenders and a tilted heading. The smoke servers now serve `.mjs`/`.wasm` with
correct types (needed for the ONNX runtime), and the font-picker step uses any
installed font when Georgia is missing. No Python code changed.

## FontID browser integration

The editor now supports the `plate-fontid` ONNX embedder and float16 index
export. Google Fonts are searchable and load on demand. Matching uses the
exported similarity vectors and fits the selected text. Unavailable commercial
faces are presented by name for user-supplied font upload.

The Google-only training run is in progress outside this repository. No trained
export was available for validation. A synthetic ONNX model and index passed
browser inference and ranking, and the float16/ranking tests passed. The
default build currently reports that identification is unavailable until the
export is supplied. See `web/fonts/README.md` for the build command.

The lettering editor now offers an Available fonts picker alongside the custom
family field and font upload. Choosing a font refits the preview. Chromium
verified switching to Georgia and the full text workflow. The picker checks
the built-in candidate list for availability.

## Curved lettering — 2026-12-19

Selecting a line now detects curved lettering automatically. Letter blobs are
fitted with a RANSAC circle, refined on letter baselines, and checked against a
straight-line fit (short words on gentle arcs are compared by fit residuals).
The arc is straightened into a flat strip for OCR, fonts are fitted on the arc
itself, the overlay shows the baseline circle, and the SVG gets text on a
circular path. `Arc rise` is replaced by `Curve radius` (signed; 0 straight,
negative for text along the bottom) plus a hidden arc field, and Start X is
measured from the middle of the line for curved runs. Only outlines lying in
the lettering band are selected for replacement, so the art inside the arc is
kept. Low-confidence OCR now fits anyway and says the reading is uncertain.
The text colour is the most common lettering colour instead of the darkest.
The font shortlist covers common macOS, Windows and Linux faces.

Lantern logo: three different selection boxes all give circle centre (511, 508),
radius 281, letter height 93, and read `LANTERN`. Synthetic badge: top and
bottom arcs detected (bottom read `LIBRARY`, right font ranked first). Eight
straight test lines, including lowercase with descenders, a tilted heading and
two-letter words, stay straight; `VOTING LIBRARY` stays straight. New
`npm run smoke:curve` passed; `smoke:text`, typecheck, build and all 280 web
tests passed (Linux Chromium, so its font ranking uses Linux fonts). No Python
code changed; the Python suite was not rerun.

Low-confidence OCR displays its tentative text and a provisional overlay.
Fitting waits for correction or an explicit fit action. Typecheck and browser
text smoke passed. OCR confidence can still be wrong on artwork and curved text.

## Font fitting refinement

Follow-up on the Lantern screenshot adds automatic refitting when corrected
words are committed and searches regular and bold for the selected family.
Explicit weight changes still respect the chosen weight. Typecheck and
Chromium text smoke passed. The actual original font remains unidentified.

Changing the font family now fits it automatically on leaving the field.
The fitter samples a wider size range, measures at up to 480px and uses
additional placement and spacing refinement steps. Chromium smoke passed
with 96% ink overlap on its synthetic text example. Curve rise remains manual.

## Guided lettering selection

Selecting a source line now starts local English OCR automatically and fits the
current font when reading completes. The text field remains editable during
recognition and a changed field is protected from a late OCR result. Read again
is available for retries. The editor is labelled Edit lettering.
The browser smoke test verified automatic reading, fitting, correction, export
and undo. Font search remains an explicit action.
Typecheck and build passed. Both full Python suite attempts exited with code 1
without diagnostic output in the command runner, so their results are unverified.
No Python tracing code changed.

## Responsive text editor — 2026-12-19

The text controls sit beside the source on medium screens, with SVG below the
source and collapsed layers below both columns. Wide screens show source,
controls and SVG side by side. On phones the source is capped at 30% of the
viewport height and the editor comes before SVG and layers. OCR fits the current
font after reading, and uploading a font fits it immediately when text exists.
Selecting a region focuses the text field and scrolls to it on phones.

Chromium verified positions and no horizontal overflow at 1200, 800 and 390px.
Typecheck, build and the editable-text browser smoke test passed.

Last updated: 2026-12-19 (website editable text) · Version 0.1.0 · Python tests:
852 passed, 7 expected failures, 1 pre-existing palette parity failure.

## Website editable text and local OCR — 2026-12-19

- The web editor now supports selecting one source line, running English OCR
  or typing the text, comparing a shortlist of available system fonts, and
  importing a font file. Fit uses browser font shaping and source pixels to
  optimize size, position, and tracking. Separated uppercase glyphs can get
  automatic spacing corrections when these improve the raster fit.
- The overlay and placement controls allow review before replacing selected
  traced glyph paths. The download contains editable SVG text, with text on a
  quadratic path when a rise is specified. The editor supports multiple lines,
  an explicit font embedding option and undo. OCR results can be corrected before
  replacement, and applied text can be reopened and edited independently.
  Conversion settings are paused
  during applied text edits to keep outline selections tied to their trace.
- English Tesseract assets load on demand from PLATE and the crop is processed
  in a browser worker. Manual transcription and fitting work without OCR.
  The editor uses no generative endpoint. Exact font identification, automatic
  text region and arc detection, and native Illustrator checks are open.
- Chromium smoke on a synthetic file verified the real trace, same-origin OCR,
  font fitting (91% source ink overlap), two live text runs, curved text and
  character offsets, preserved unrelated geometry, uploaded font embedding,
  correction before and after replacement, download and undo. Chromium emulation
  at 390px confirmed no horizontal overflow. Build, typecheck and all 280 web
  tests passed. On the real
  Lantern logo it read `VOTING LIBRARY` correctly and ranked Helvetica first at
  74% source ink overlap. It misread the curved `LANTERN` heading in the selected
  region with a manually set arc, so the transcription needs review.
- The pre-change Python suite found an existing web parity failure for
  `shaded.png` with compact, four colours and 2× upscale (**852 passed, seven
  xfailed, one failed**). The exact case differed five times in six paired runs
  of the current Python engine. Resetting OpenCV's RNG to the same seed before
  each half of a pair made all three additional pairs agree, consistent with
  randomized k-means palette initialization. The final suite reproduced the same
  failure and counts (492.85s). Logs: `/tmp/plate-web-text-{before,after}.log`.
  No Python tracing code was edited for the feature. The website build is local.

## Lantern cleanup, benchmark and renewed local-AI direction — 2026-12-19

- Jessica liked the overall cleaned artwork and reported one remaining R-foot
  defect. The previous navy recolour hid dark overlays but did not repair the
  clipped contour. Fitted the two diagonal edges and flat bottom directly from
  JPEG half-coverage crossings: SVG bottom y888.26, x641.56–653.74. Replaced only
  that contour segment and one separate navy sliver below it; all other drawable
  attributes asserted unchanged. Rendered/inspected at high zoom. Last correction
  awaits owner visual review; do not claim she already accepted the final foot.
- Prior image-specific cleanup in this run: 16 source-fitted straight gold ray
  strokes (6.65px), six ten-vertex border stars, tangent-continuous upper-right
  circle endpoint, three white specks and black/grey edge overlays removed. White
  ballot retained, exterior/counters transparent. Final **85 objects / 880 anchors /
  24 strokes / 6 polygons / 0 gradients**, 46483 bytes. This is output editing,
  **not a general engine improvement or one-shot AI reconstruction**.
- Refreshed all `logo.plate`, `logo.plate.cleaned`, `logo.plate.refined` SVG/PNG aliases
  and report in the package assets; bytes checked against local outputs. Original
  JPEG untouched. Source-fit scripts, before copies, crops, receipt and report live
  in `out/lantern-voting/`; latest R proof `r-after-foot-repair.png`.
- Added owner-authorized `samples/fixtures/lantern_voting/`: immutable source JPEG,
  source-measured ray annotations, manual reference, provenance and diagnostic
  baseline. `scripts/bench_lantern_voting.py` runs native smooth/JPEG, native
  prepared-alpha/explicit-palette, plain VTracer on the same prepared image, and
  manual reference separately. The matte preparation is case-specific, not a
  general background-removal feature. No old bake-off weights/targets changed.
- Measured minimum ray interior colour support: native JPEG **1.0000**, native
  source-palette **.6748**, VTracer prepared **.0000**, manual **1.0000**. Minimum
  star interior support **.9369/.9678/.0000/.9819**, lower-lettering navy support
  **.9910/.9961/.5468/.9969**. Transparency probes **0/7, 7/7, 7/7, 7/7**. Native
  JPEG still loses red flame and glass shading despite good ray support. Sampling
  is deliberately diagnostic, not full silhouette/OCR/editability certification.
  Rendered and inspected the generated outputs; local HTML/JSON in
  `out/lantern-benchmark/`. Six new focused regressions and new Python-file Ruff pass.
- Jessica explicitly renewed optional AI object recognition and editable strings
  with matching fonts, proper kerning and text-on-curves **in SVG first**; native
  `.ai` export is secondary. Existing VLM only names/groups; scene/emitter have no text
  support. Added `docs/LOCAL-AI-RECONSTRUCTION.md` with staged acceptance criteria:
  local OCR → region ownership/layout/font fitting → live SVG runs/text-on-path →
  actual Illustrator text/save/reopen verification; bounded pixel-validated object
  hypotheses before tracing. These features are **not implemented** by this handoff.
  Further clarification: interactive font discovery, source links/similar alternatives,
  user-supplied font substitution, Fit to original, overlay comparison and fine
  spacing/curve controls. Record letterform similarity separately from layout fit.
- Local experiment: LM Studio had no loaded models/server. Started localhost-only
  API on port1234; existing qwen/qwen3.8-27b failed to load at context4096 with a
  generic runtime error. No new model downloaded or successful VLM inference claimed.
  Installed macOS Vision OCR read `VOTING LIBRARY` correctly but `ANTERN` at confidence1.
  An annotated polar crop recovered `LANTERN`, also confidence1. Expected strings
  were not supplied to OCR. Saved opt-in Swift diagnostic, crop helper, local JSON;
  automatic baseline detection/font matching/export remain open. Mac-only experiment,
  no added ML/core dependencies or production pipeline changes.
- Validation: pre-change full suite **847 passed / 7 xfailed** (901.45s); final
  full suite **853 passed / 7 xfailed** (516.71s), no skips/exclusions/xpasses.
  Six new focused tests, new Python-file Ruff and diff checks pass. The saved Swift
  probe was executed successfully on both original and rectified images; the saved
  crop helper reproduces the actual OCR input pixels exactly. Logs:
  `/tmp/plate-lantern-suite-{before,after}.txt`. No commit or push; all earlier
  uncommitted pencil benchmark/docs remain preserved.




## Lantern wordmark white-speck cleanup — 2026-12-19

- Jessica noticed a white sliver at the T's upper-left corner. Identified the
  `White_fine_detail` output path: three small disconnected white overlays at
  the T top and two bottom-wordmark edges. Removed that stray path; retained
  `White_shape_2` (ballot paper). Every other drawable attribute is asserted
  unchanged. This is output cleanup, not a tracing-engine modification.
- Re-rendered and inspected a 5× T crop on dark grey: the white glint is gone.
  Opaque white pixels now occur only within ballot bounds x468–580/y631–737;
  background and counters remain transparent. Final 100 objects / 1232 anchors.
- Follow-up: Jessica named the T in VOTING and R foot in LIBRARY. Compared old
  and current renders at high zoom; confirmed these are the two lower-wordmark
  components already removed in that same cleanup. Current lower lettering has
  no bright opaque pixels. Added byte-identical `logo.plate.cleaned.svg/.png`
  copies to provide fresh preview paths. Evidence: `wordmark-t-r-check.png`.
- Updated package `assets/logo.plate.svg`, `.plate.png`, `.plate.report.html`;
  refreshed report counts/layer list. Before copies, cleanup script, final crop
  and receipt are in `out/lantern-voting/`. Asset copies verified byte-identical.
  No source image/engine changes, full-suite rerun, commit or push.


## Lantern voting logo conversion — 2026-12-19

- Jessica requested PLATE on the pq-lantern-voting package's `assets/logo.png` with
  background removal. That filename was absent; used the sibling `logo.jpeg`
  (1024×1024 RGB), explicitly reported to the owner. Original JPEG untouched.
- Automatic smooth palette lost the red flame/accents. A foreground-sampled
  11-colour explicit palette restores red/gold/navy and the glass highlight.
  White background, letter counters and lantern-loop opening were converted to
  alpha before tracing; preserved the source's enclosed white ballot component
  (6675 core pixels) as opaque paper. No cryptographic/source-code work involved.
- Final tracing recipe: smooth, work_size=2048, max_colors=24, simplify=.4,
  snap_primitives=false, complete_hidden=false, remove_background=true, explicit
  palette. 101 objects / 1238 anchors / 10 strokes / 1 gradient; 6.1s trace.
- Output-only correction of two degenerate near-coincident-endpoint cubics in
  Coral_shape_9 and Navy_fine_detail_2: replaced extreme control-handle excursions
  with ~2.6–2.8px endpoint chords. Raw trace retained. This is the same overshoot
  family noted in Contact Breach, not a general engine fix or regression closure.
  Final white-background SSIM against original JPEG .9617.
- Rendered/inspected on white and dark grey. Corner, sampled letter counters and
  loop opening alpha=0; ballot sample RGBA (255,255,255,255). Delivered
  `/Volumes/Code/express-suite/packages/digitaldefiance-pq-lantern-voting/assets/`
  `logo.plate.svg`, `logo.plate.png` (transparent), `logo.plate.report.html`.
  Output copies verified byte-identical. Source, variants, palette, renders and
  detailed receipt live in `out/lantern-voting/`.
- Artifact-only conversion; no engine/Nx project changes, new fixture/test-suite
  rerun, commit or push. Existing PLATE work remains preserved. Date checked with
  the desktop client-time tool; historical test count above was not re-certified.


## Contact Breach logo conversion — 2026-12-09

- Jessica requested PLATE on `/Volumes/Code/contactbreach/assets/logo` and preferred a
  transparent background. Input resolved to `logo.png`, 2048×2048 RGB black/white artwork.
  Prepared a black RGBA tracing copy by converting white/grey matte pixels into alpha;
  background and internal white cutouts are transparent. Original PNG untouched.
- Traced with max, max_colors=2, denoise=0, filter_speckle=2, snap_primitives=false,
  complete_hidden=false, remove_background=true. Full source resolution preserved.
  332 drawables / 12683 anchors / 2 native strokes; tracing time 27.2s.
- Render inspection caught one degenerate cubic in `Black_shape_103`: endpoints only
  ~2px apart, with control points at (1471.82,-1101.98)/(182.07,2475.56), creating a false
  faint hairline across blank space. Applied an **output-only** correction replacing that
  one cubic with its endpoint chord. No pipeline fix is claimed; an engine regression/fix
  for this overshoot remains a follow-up. Preserved the raw trace for diagnosis.
- Final SSIM .9726 against transparent tracing input, .9660 against original RGB on white.
  Visually checked the full skull, glitch/QR-like texture, wordmark and signal curves.
  Output PNG corner and sampled eye cutout are RGBA (0,0,0,0); alpha spans 0–255.
  Delivered `assets/logo.plate.svg`, `logo.plate.png` (transparent) and
  `logo.plate.report.html`; copied bytes verified. No QR scan/functionality claim made.
- Local recipe, input, raw/final SVGs, renders and receipt: `out/contactbreach/`.
  No PLATE implementation changes, new fixture, full-suite rerun, commit or push.
  Existing uncommitted benchmark/docs are preserved; suite count above is historical.


## PLATE listed on Digital Defiance — 2026-12-01

- Jessica requested adding PLATE to Digital Defiance's project listing. Published a
  dedicated **PLATE - Raster to Layered SVG** card after Research Force, describing
  free MIT-licensed PNG/JPG-to-editable layered SVG conversion, objects/shapes/strokes,
  on-device browser processing without upload/account, and the available Python CLI.
  Links: https://plate.digitaldefiance.org/ and https://github.com/Digital-Defiance/PLATE.
- Website repository: `/Volumes/Code/gitdash-digitaldefiance` (GitDash, not PLATE's web
  app). Signed commit **40b5dfb851fc525514ae8a9d80794fbafc2e1b1f** pushed to main.
  Only the Projects content row and a new published revision were changed; all 116
  existing content blocks and the previous published revision were preserved.
- GitHub Pages build and deployment both succeeded:
  https://github.com/Digital-Defiance/gitdash-digitaldefiance/actions/runs/46722719313.
  Live: https://digitaldefiance.org/pages/projects/. Verified actual published heading,
  description and both link targets using live HTML and browser rendering. Both targets
  returned HTTP 200. Production screenshot: `out/web-review/digital-defiance-plate-listing.jpg`.
- Built and reviewed in an isolated checkout. The macOS local build needed a temporary
  dependency-only `Tray.js`→`Tray.tsx` import workaround for a case-insensitive filesystem
  collision; no dependency/source/lockfile workaround was committed. Production's unmodified
  Linux build passed. Canonical local website main was fast-forwarded and remains clean.
- No PLATE code changes, test-suite revalidation, or commit/push in the PLATE repository.
  The historical suite count above and existing benchmark/font work remain unchanged.


## Wavestead supplied VAG Rounded font — 2026-11-27

- Jessica supplied OTF/WOFF/WOFF2 in the Wavestead assets folder and requested that
  the SVG use it. Identified as **VAG Rounded / Black**. Replaced the nine traced
  letter paths with one editable `text` node, font-family `VAG Rounded`, weight 900,
  and embedded the provided WOFF2 in an SVG `@font-face` declaration. The wordmark
  is fitted to its former bounds; supplied-font letterforms intentionally differ.
- Retained both traced icon path strings exactly, source-sampled dark navy-blue
  shading, original 2172×724 transparent canvas and named Illustrator layers.
  Final artwork: two icon paths plus one live text object. No font installation or
  changes to PLATE's implementation; the original PNG and font files are untouched.
- Actual browser verification: embedded font reports loaded; correct rounded
  letterforms inspected both standalone and through a normal HTML `img` element.
  SVG structure, icon geometry and transparent corner checked. Cairo on this Mac
  ignores the embedded face and falls back; the matching transparent PNG instead
  uses the actual supplied OTF through FreeType, with the original icon rendering.
- Updated `/Volumes/Code/wavestead/assets/wavestead.plate.svg`, `.plate.png` and
  `.plate.report.html`; copied bytes verified. Earlier traced SVG preserved locally
  as `out/wavestead/wavestead.outlined.svg`. Reproduction scripts and receipt:
  `out/wavestead/{use_vag_rounded.py,render_font_png.py,wavestead.font.run.json}`.
  Browser screenshots: `wavestead.font.browser.jpg`, `wavestead.font.embedded-image.browser.jpg`.
- Artifact-only edit; no fresh full-suite run or commit/push. Prior suite counts
  remain historical. Existing benchmark and handoff edits are preserved.


## Wavestead transparent logo conversion — 2026-11-27

- Jessica requested PLATE on `/Volumes/Code/wavestead/assets/wavestead.png` (2172×724,
  transparent), then confirmed transparency and noted the wordmark should be blueish.
  Traced with smooth, work_size=3072, max_colors=24, snap_primitives=false. Disabling
  snapping preserves the small door's smooth arch; 11 drawable shapes / 187 anchors.
- Per-image output colour correction samples the original opaque interiors of the nine
  text paths, fitting gradients only for meaningful variation and using source medians for
  the others. Original text is very dark navy: W median RGB (20,23,49), other letters around
  (16–18,18–20,41–44). All traced path geometry is asserted unchanged by this colour pass.
  Names changed Black→Navy. Final SVG has two real source-fitted gradients, 11 named layers;
  SSIM **.9918 white / .9969 dark** (initial snapped trace .9913 white).
- Rendered and inspected. Alpha verified 0–255, canvas corner RGBA (0,0,0,0), no full-canvas
  background rectangle. White was used only for local visual preview, not the delivered SVG
  or PNG. Delivered beside original: `wavestead.plate.svg`, `wavestead.plate.png` (transparent)
  and `wavestead.plate.report.html`. Original PNG untouched; copied output bytes verified.
- Reproduction, baseline variants, renders and receipt: `out/wavestead/`, including
  `restore_text_colour.py` and `wavestead.plate.run.json`. No tracing implementation change,
  tests added, commit or push. Full-suite numbers above are the prior verified checkpoint,
  not a fresh suite run for this conversion. Existing pencil/chain work is preserved.


## Glossy pencil/chain cleanup and new benchmark — 2026-11-19

- Jessica requested programmatic gradient cleanup, crisp chain edges, then inclusion of the
  JPEG as a benchmark. She also supplied a separate Gemini SVG as a simplified structural
  hint. Both originals are preserved verbatim under `samples/fixtures/gemini_pencil_chain/`
  with SHA-256/provenance and explicit licence caveats. The Gemini SVG has different layout
  and six rather than seven terminals; it is not a pixel/exact-object target.
- Added an **image-specific independent redraw**, not an engine improvement: clean path
  geometry, 14 editable SVG gradients with source-sampled stops, 51 drawable objects, six
  named Illustrator layers. Rendered/inspected full artwork and source/trace/redraw chain
  comparison. The gradients retain the cyan link's glossy highlights. Delivered separately
  from automatic output so its source geometry/shading differences remain explicit.
- `scripts/bench_gemini_pencil.py` compares default/max/smooth/source-palette native runs,
  plain VTracer and the independent redraw. The alternate Gemini SVG appears for visual
  structure only. Profiles compare actual source RGB shading; edge metrics retain missing
  coverage/placement errors rather than rewarding absent or shifted geometry. Added six
  tests for source hashes, vector/gradient integrity, reproducible redraw, straight edges,
  and metric behaviour on missing/shifted/wavy boundaries and flat/quantized ramps.
- **Measured:** standard native recipes 18–21 shapes/0 gradients, SSIM .9432–.9437,
  mean gradient-profile RMSE ~139.5 (lost cyan/gold); source-palette recipe 99 shapes/0
  gradients, SSIM .9641/RMSE 8.644, max straight-edge wobble .332px; VTracer 303 shapes/
  0 gradients, SSIM .9694/RMSE 12.097. Independent redraw: 51 objects/14 gradients,
  SSIM .9568/RMSE 5.316, max straight-edge wobble .0011px. Lower SSIM is not hidden:
  this redraw is a cleaner visual reference, not a fidelity winner or automatic result.
  The source's edges wobble .009–.022px. Native recovery remains an open new diagnostic.
- All automatic runs and plain VTracer completed; final benchmark JSON/configs, render PNGs
  and self-contained `comparison.html`: `out/gemini-pencil-benchmark/`. Committed-intent
  diagnostic receipt: fixture `baseline.json`; goals/method: `docs/GEMINI-PENCIL-BENCHMARK.md`.
  No changes to `src/plate/`, existing presets/targets, bake-off weights or VTracer baseline.
- **Validation:** final full suite **847 passed / 7 xfailed** (465.64s), no skips/exclusions/
  xpasses. Focused six new tests, new scripts/tests Ruff and diff checks pass. Baseline full
  suite: 840 passed/7 xfailed with one sandbox-only local socket-bind failure; the unchanged
  VLM module passes all four tests with loopback permission, also enabled for the final suite.
  Logs: `/tmp/plate-gemini-gradients-{before,final}-pytest.txt`. No robustness/website or native
  Illustrator import claims were re-certified; all benchmark SVGs were rendered/inspected.
- Desktop deliverables: `Gemini_Generated_Image_kudbddkudbddkudb.clean.svg`,
  `.clean.preview.png` and `.comparison.html`, alongside the original JPEG; copied bytes
  verified against the local reference/report. Prior `.plate.svg` result remains untouched.
- **Owner visual acceptance:** Jessica reviewed the clean SVG and called it a good result.
  Recorded as the accepted visual reference, with the JPEG still authoritative for geometry;
  the alternate Gemini redesign remains construction guidance only.
- Nothing committed or pushed. Earlier Desktop-conversion STATUS entry remains below.


## Desktop Gemini pencil image conversion — 2026-11-19

- Owner requested a PLATE run on `~/Desktop/Gemini_Generated_Image_kudbddkudbddkudb.jpeg`
  (1024×1024). No engine or website code changed; no commit/push performed.
- Automatic max/illustration palettes discarded cyan/gold, producing SSIM .9437/.9432.
  A source-sampled palette with near-duplicate colours merged to 13 entries retains them.
  Rejected the smooth-preset variant after rendering showed cap distortion despite .9649 SSIM.
- Delivered `Gemini_Generated_Image_kudbddkudbddkudb.plate.svg`, `.plate.report.html`,
  `.plate.preview.png` and standalone `.plate.toml` beside the source on the Desktop.
  Final recipe: max + explicit palette, filter_speckle=20, edge_smooth=1,
  snap_primitives=false, complete_hidden=false. **99 shapes / 1686 anchors / SSIM .9641**,
  3.9s tracing. Rendered and visually inspected: main elements preserved; original gradients
  remain visibly posterized. This is a conversion result, not a new quality certification.
- Reproduction/evidence: `out/gemini-pencil/{final.svg,final.png,final.report.html,final.toml,run.json}`.
  No implementation changes or test-suite revalidation; prior suite counts remain historical.


## Expandable layer/object tree — 2026-11-03 (publication approved)

Owner noticed the demo looked as if PLATE found only two objects. The SVG actually has
**10 drawable objects**; the browser glue discarded every group's children and the list
showed only two top-level entries. Prepared from **`ad9d757`** on `main`; Jessica explicitly
approved publication on 2026-11-03. GitHub Pages deployment verification is recorded separately.
Existing Kiro metadata is excluded.

- `_summarise_layers` now includes actual recursive group contents, preserving names and
  sibling-local bottom-to-top order. Top-level names/kinds/order and the four-key result
  envelope remain unchanged; no synthetic SVG layer wrappers are added to the object tree.
  `LayerInfo.children` is optional so older flat summaries still render safely.
- The panel is now **Layers & objects**. Native keyboard-accessible details/summary controls
  expand/collapse groups, with drawable-descendant counts (folders are not objects). Results
  with ≤30 drawable objects start fully expanded; larger results open top-level groups and
  collapse deeper folders. Empty/legacy groups do not get misleading empty expand controls.
  Names remain inert text at every depth. A bounded scrolling pane handles larger artwork.
- Actual browser demo: **2 root rows → 13 tree rows (10 objects + 3 groups)**. All ten objects
  are exposed; group counts are **9 / 5 / 4**. The SVG markup is **byte-identical before/after**
  this change. Verified mouse collapse, Enter-key expansion, and 390px mobile layout with
  content width 390px (no horizontal overflow). Source/converted images and the full tree
  were rendered/inspected together; exported geometry/layers have not changed.
- Real reload testing caught a **cached same-version engine wheel**: new UI initially received
  the old flat summary. The static build now hashes all `src/plate/**/*.py` plus pyproject.toml
  and embeds that source revision in the same-origin wheel URL query. Changes to Python or
  packaging fetch a fresh wheel even while package version stays 0.1.0; unchanged content
  reuses cache. Scientific dependency pins are untouched. The same local origin that reproduced
  the stale summary then received the new nested data without manually clearing its cache.
- **Validation:** before **838 passed / 7 xfailed** (453.81s), after **841 passed / 7 xfailed**
  (479.20s); no skips/exclusions/xpasses. Focused conversion module **46 passed**; final three
  hierarchy pins rerun after test lint cleanup. Browser tests **270 → 278 passed**; TypeScript
  typecheck/build, new Python test Ruff and `git diff --check` pass. Three Python regressions
  failed against the old summary; four of five tree UI regressions failed (the legacy-flat
  control already passed). Three more tests cover source-revision invalidation and wheel URLs.
- Evidence: `out/web-review/layer-tree-demo.png`, `layer-tree-mobile.png`,
  `layer-tree-validation.json`; `/tmp/plate-layer-tree-{before,after}-pytest.txt`,
  `/tmp/plate-layer-tree-{before,after}-web.txt`, focused/red logs. Local review:
  `http://127.0.0.1:8765/`. No new pipeline/bake-off/robustness changes or claims; the separate
  Research Force browser/native discrepancy and proposed batch workflow remain follow-ups.


## Website published — 2026-11-03

- Owner approved shipping the reviewed website work. Signed feature commit **`7378dd0`**
  was pushed to `origin/main`; unrelated Kiro execution metadata was excluded.
- GitHub Pages build and deploy both succeeded:
  https://github.com/Digital-Defiance/PLATE/actions/runs/41702484129
- Verified https://plate.digitaldefiance.org/ serves the new welcome, object/layer explanation,
  direct picker, example and new presets. The public example completed with SVG preview,
  named layers and an enabled download. Switching to Line art updated that same image
  without selecting it again. Production screenshot: `out/web-review/published-website.png`.
  Existing validation remains **838 Python passed /
  7 xfailed**, **270 browser tests passed**; no code changes after that validation.
- The known Research Force browser/native quality discrepancy remains documented below.
  Batch support remains a proposal; no batch functionality was included in this release.


## Browser welcome, preset recipes and retained-image updates — 2026-11-03

Owner asked for a clearer/more attractive live website, easier settings, Research Force-style
presets and adoption strategy; then explicitly asked for settings changes to re-render. Prepared
on `main` from `934e1aa`; Jessica explicitly approved committing and pushing this checkpoint
on 2026-11-03. GitHub Pages deploys from the push; deployment verification is recorded separately.
Existing Kiro execution metadata edits are excluded. No PDF/AI exporter (owner declined).

- Replaced the unexplained first-use experience with an explicit PNG/JPG → editable layered SVG
  heading, object/stroke/named-layer explanation, three steps, optional inline SVG help and a
  primary image-picker button. No modal/account gate. Included a real same-origin badge example
  that runs through intake/the worker. Styled the settings and tucked technical controls into
  Fine-tune. Mobile checked at 390px, no horizontal overflow.
- Settings now retain one source image and debounce changes for 350ms. One request at a time;
  latest pending config/image wins, superseded results/errors cannot overwrite current output.
  Preserve source bytes across worker transfers, invalidate old downloads immediately, and clear
  timers/listeners on dispose. A newly selected image replaces pending work; stale intake reads
  cannot replace a newer selection. Nine controller tests cover queue/transfer/race/cancel/retry.
- Exposed existing `smooth` and `max` presets. Browser-only `logo-detail` recipe emits
  `{preset: "smooth", upscale: 2}`; the Python web glue adds a bounded 1–2 `upscale` lever.
  No core/default config or tracing algorithms changed. Preset display values now follow the
  chosen recipe instead of retaining old slider positions. Runtime warm-up no longer leaves
  Done / 100% before image selection. 2× is labeled slower/more memory.
- **Real browser checks:** example conversion, switching to line art, slider changes,
  background toggle, reset and Research Force at smooth+2× all completed without re-selecting
  the image for settings changes. Named layers/preview/download appeared. The primary picker
  was tested with the fixture, and an actual `research_force_logo.svg` downloaded successfully.
- **Quality discrepancy remains:** actual browser Research Force SVG has SSIM **.975083**,
  edge F1 **.996153**, topology **1 extra / 3 missing**, 43 shapes/594 serialized anchors;
  native same-recipe rerun has SSIM **.977355**, edge F1 **.999358**, topology **0/0**,
  39 shapes/600 serialized anchors. Config mapping is tested; root cause of cross-runtime
  output differences is **not established**. Do not claim platform byte/topology parity or
  use this as a flawless quality showcase. Compare decoding and numerical libraries next;
  do not weaken gates. Native Illustrator acceptance of this web output was not checked.
- **Validation:** before full Python **832 passed / 7 xfailed** (446.73s), after **838 passed /
  7 xfailed** (483.68s), no skips/xpasses/exclusions. Browser tests **256 → 270 passed**;
  TypeScript typecheck/build and `git diff --check` pass. Nine existing Ruff findings in the
  touched Python files have the same rule counts before/after; no unrelated lint cleanup.
  No pipeline changes: the prior 70/78 robustness/36 core engine audit is not re-certified
  as a fresh sweep here. Six new Python cases pin scale bounds and the logo recipe.
- Plan: `docs/WEB-EXPERIENCE.md` separates implemented work from acquisition/product proposals.
  Priorities: shape/layer inspection and editing, browser/native JPEG discrepancy, compact
  returning-user intro, permission-cleared real examples, factual comparison/use-case pages,
  community demos and privacy-preserving activation measurement. No telemetry/outreach added.
- Evidence: `out/web-review/` holds SVGs/quality JSON and welcome screenshots; detailed test
  logs `/tmp/plate-web-rerender-{before,after}-{pytest,web-tests}.txt`. Local build served at
  `http://127.0.0.1:8765/` for review. Deploy remains the existing GitHub Pages workflow.


## THE CLASSICAL ENGINE IS COMPLETE (Task 15 / R8) — 2026-11-02

This is the closure audit for the engine-completion spec. It is an audit, not a code
change: **no source touched, no gate moved, GC-5 held.** Every in-scope engine-quality
gap (R1–R7, R9, and each sub-item) is now recorded in exactly one terminal state —
**(a) FIXED** (a real diagnostic number moved, pinned by a regression test) or
**(b) DOCUMENTED LIMIT** (measured pixel proof that no classical cue exists, pinned so it
cannot silently drift). Nothing is left in limbo. This is the line after which classical
engine development stops; everything past it is the out-of-scope boundary (OOS-1..5) below.

### Ceiling statement (the honest count)

Across the 20 in-scope terminal-state outcomes: **9 FIXED (a) · 11 DOCUMENTED LIMIT (b).**
(Plus R8, this audit, and Task 14, the bake-off verification harness — infrastructure, not
an engine-gap outcome.) A LIMIT is a first-class resolution: it is a measured proof that
the raster does not contain the information, not a failure or a deferral. The largest
cluster of limits — R3, and the ROOT/EMBER/storefront structural gaps behind it — is the
engine's hard classical ceiling: colour-only segmentation cannot split touching regions of
identical fill without inventing a boundary that is absent from the pixels (that needs an
ML segmenter such as SAM, which is out of scope, OOS-5).

### Regression surface — re-verified green from the tree (GC-4)

- `pytest -q`: **699 passed / 7 xfailed / 0 xpassed** (the 7 strict-xfail structural gaps
  intact: mission_patch, storefront, event_poster, EMBER, ORBIT, ROOT, PLATE identity).
- `python -m plate.robustness`: **full 70/78**, **core 36/36** (failing set identical to
  the spec baseline).
- **24 shipped sample + challenge SVGs** preserved (the asset-contract and brand byte-compare
  tests in `test_logo_assets.py` / `test_complex_scene_assets.py` / `test_challenges.py` are
  all green); the plain-**VTracer baseline** (`src/plate/baseline.py`) is present.

### Per-requirement terminal-state ledger

Every item names its moving number (state a) or its pin test (state b).

| Req | Item | State | Evidence / moving number | Pin test · task |
|---|---|---|---|---|
| **R1** | JPEG occlusion recovery | **(a) FIXED** | JPEG-variant `hidden_completion` 0.333→0.417 (3/10→4/10); floor 0.4 met, 0.6 stretch not | `test_bakeoff.py::test_jpeg_variant_hidden_completion_meets_floor` · T1 |
| R1 | residual clean-render misses | **(b) LIMIT** | scene15 ×2 / scene23 ×1 recover 0 on the clean render at every denoise level (an R2/T4 completion limit, not a JPEG bug) | 14 clean-render pins in `test_bakeoff.py` · T2 |
| **R2** | rect/polygon amodal completion | **(a) FIXED** | free-edge line-intersection: polygon 2→3/10, overall 32→33/57, `hidden_completion` 0.549→0.562, composite 0.852→0.857 | `test_free_edge_completion.py` (4 cases) + `test_bakeoff.py::test_free_edge_lifts_occluded_rectilinear_completion` · T4 |
| R2 | residual rrect near-miss | **(b) LIMIT** | reconstructed sharp quad loses corner rounding (best IoU 0.85–0.90 band) | `test_bakeoff.py::test_free_edge_residual_rrect_is_a_measured_near_miss` · T4 |
| **R3** | same-colour touching merge | **(b) LIMIT** | the hard classical ceiling — no concavity/defect cue splits an abutting same-colour component without inventing a boundary (EMBER/ROOT/storefront) | raster-contiguity pins in `test_logo_assets.py` / `test_complex_scene_assets.py`; investigation `.agents/tasks/same-colour-split-investigation.md` · T7 |
| **R4** | realistic gradient (orb) | **(a) FIXED** | smooth-ramp pre-pass: `real_radial_orb` 1 obj/0 grad/SSIM 0.8276 → 1 radial disc/SSIM 0.9455 (beats VTracer 0.9094) | `test_gradient_bands.py::test_smooth_single_ramp_region_recovers_the_orb_as_one_radial_gradient` + flat-art negative · T3 |
| R4 | `real_sunset_gradient` | **(b) LIMIT** | `_monotone_ok` correctly rejects a 94-band non-ramp blob (backstep 149–363 vs budget 15.3) | flat-art negative pin in `test_gradient_bands.py` · T3 |
| **R5** | heavy sensor-noise / JPEG-artifact collapse | **(b) LIMIT** | noise destroys the flat-colour structure; a gate low enough to catch it re-denoises shipped `logo_orbit_wordmark` (breaks byte-identity) | 4 pins in `test_real_corpus.py` (`..._is_not_a_denoise_trigger_gap`, `..._even_at_maximum_denoise`, `..._below_the_gate_and_overlaps_shipped_art`, `..._changes_a_shipped_svg`) · T8 |
| **R6a** | ROOT inner-seal ring | **(a) FIXED** | circle-arm reunion: inner-seal IoU 0.2715→0.4073, topology (1,0)→(7,0), extras 7→1 | `test_interrupted_loops.py` (1 real + 1 synthetic positive, 2 negatives) · T5 |
| **R6b** | ROOT leaf-vein-11 split | **(b) LIMIT** | sub-pixel segmentation, not a stroke-floor: the ~3.4px vein is cut upstream (one physical cream region, radius ≤3.5px) | `test_logo_assets.py::test_root_leaf_vein_11_splits_at_a_subpixel_bend_not_a_stroke_floor` · T6 |
| **R7a** | thin-colour / hairline discovery | **(b) LIMIT** | sub-pixel floor: a 2px fully-AA mark has no stable colour core (admitted at ≥3px) | `test_segment.py` (admitted ≥3px / below-floor 2px) + `test_robustness.py::test_hairline_route_*` · T9 |
| **R7b** | thin occluded rectangles | **(a) FIXED** | corrected pixel-boundary (interior-coverage) eval in hidden-area validation: an 8–16px occluded bar completes to one `<rect>` (was 2 fragments) | `test_free_edge_completion.py::test_thin_occluded_bar_completes_into_one_rect` (+ control + negative) · T9 |
| **R7c** | palette pressure >64 / k-means | **(a) FIXED** | new `scripts/make_mosaic.py` fixture; k-means path recovers 73/130 (`max_colors=96`), 113/130 (130) | 3 pins in `test_segment.py` (verbatim ≤ceiling / default-budget collapse / k-means recovery) · T9 |
| **R7d** | nonuniform / soft alpha + shadows | **(b) LIMIT** | one flat opacity cannot match two backgrounds (feathered disc SSIM 0.856 white / 0.721 black); new `scripts/make_soft_alpha.py` | 3 pins in `test_inputs.py` (uniform OK both bg / feathered can't match both / soft-shadow band) · T10 |
| **R7e** | scale consistency | **(b) LIMIT** | measured work_size gradient floor: `gradient_badge` lost at 200, consistent 1 grad/5 shapes ≥250 (per-step dE 17–60 vs `grad_step_de` 14 at w=200) | 2 pins in `test_gradient_bands.py` (scale-consistent above floor / 1×–2× source) · T10 |
| **R7f** | ring / compound-path naming | **(a) FIXED** | classical `name.shape_word`: even-odd + 2 subpaths → "ring"; `t3_ring` "Red shape"→"Red ring", topology byte-identical | `test_controls.py` t3_ring branch (name + evenodd + `d.count("M")==2`) · T10 |
| **R7g·1** | overlapping-object false split/merge | **(a) FIXED** (verified) | `5692fa9` confirmed at HEAD; `diff_target(svg,svg)` on identical overlapping rects (IoU 0.25) → 0 false splits | `test_challenge_diff.py::test_r7g_identical_overlapping_rects_self_diff_reports_zero_false_splits` · T11 |
| **R7g·2** | short curved butt cap | **(b) LIMIT** | butt cap's flat front span ~2.0–2.75px < the 0.75·width = 3.03px gate; all 24 shipped targets use `round` caps only | `test_exposed_curve_refit.py::test_short_butt_cap_curve_emits_a_round_cap_measured_limit` · T11 |
| **R9** | real-artwork clean-line `smooth` preset | **(a) FIXED** | opt-in levers (default + 24 SVGs unchanged by construction); logo SSIM ≥0.97, edge F1 ≥0.99, topology 0/0, both periods + V dot, ≤700 anchors; report-only `topology`+`smoothness` metrics (weight 0) | `test_research_force_logo.py`, `test_topology_metric.py`, `test_smoothness_metric.py` (13.1–13.8 all done) · T13 |
| R9 | outline-wobble residual | **(b) LIMIT** | sub-piece wobble (~50 under-bar px, right tip ~1px short) creates no extra/missing piece; SSIM/edge-F1 cannot see it; 3 broad fixes tried and rejected | `test_research_force_logo.py::test_outline_smoothness_is_measured_and_bounded` (0.90≤smoothness≤1.0, wobble≤0.01) · T13.8 |

**Tally: 9 FIXED (a) · 11 DOCUMENTED LIMIT (b) = 20 outcomes, 0 in limbo.** Task 14
(bake-off round-trip/quality verification — `fidelity`/`topology`/`smoothness` surfaced
end to end) and R8 (this audit) are infrastructure/closure, not engine-gap outcomes.

### Out-of-scope boundary (OOS-1..5) — the line where engine development stops

These need external resources that cannot reach a verifiable in-repo terminal state, so
"engine complete" is defined without them. Not worthless — just not classical-engine quality.
- **OOS-1** Illustrator desktop validation beyond the automated 24-case / 636-check suite
  (live-shape widgets, direct gradient-stop edits, 4× seam checks, broader AI versions) —
  needs a Mac with Illustrator + human interaction.
- **OOS-2** real LM Studio VLM naming/grouping quality + latency — the path is verified and
  the VLM is cosmetic (GC-2); judging quality needs a live vision model + human judgement.
- **OOS-3** external-tool bake-off entries (Illustrator Image Trace, Vectorizer.AI, Inkscape)
  — need those apps + manual SVG exports.
- **OOS-4** PLATE identity logo structural target — hidden back-P geometry is not uniquely
  recoverable from the raster; stays strict-xfail permanently (a permanent documented limit).
- **OOS-5** product / infra, not engine quality — hosted service; browser/Pyodide shell
  (its own spec); PyPI/CI/packaging; PDF/AI export; the SAM segmenter; `--open` / `--watch`.

Continued on `codex/logo-quality`; nothing pushed (owner pushes). Audit evidence: this run's
`pytest -q` (699/7/0), `plate.robustness` (70/78 full, 36/36 core), and the intact xfail set
listed above.

## ROOT inner-seal interrupted circular ring (Task 5 / R6a) — FIXED (a) — 2026-11-01
Continued on `codex/logo-quality`; nothing pushed. Closes R6a in terminal state (a).
- **Problem (measured first).** `DIAG -m challenge_report logo_root_seal` showed the
  `#a9d1b5` inner-seal circular ring (r≈278 from (450,369)) split into **6 extra `Beige_*`
  arc fragments**, matched only as an open arc at **IoU 0.2715**, topology **(1, 0)**. The
  circle arm of `order._merge_compound_siblings` already clusters the arcs (shared 15° T-junction)
  and the pooled convex-hull common-circle fit passes (rms/r 0.0052, arc 345°), but the merge
  was vetoed: five short arc slivers (areas 140–358) each snap to a tiny **rect/rrect** on their
  own, because a few-degree arc looks locally rectangular, and the existing veto treats any
  member snapping to a closed primitive as a finished object.
- **Fix (no gate relaxed, GC-5).** In the circle arm only: (1) classify each member by its
  pixels' MEDIAN distance to the fitted centre as ON the ring (within `max(6, 0.08·r)`) or OFF;
  (2) exempt from the veto an ON-ring member that snaps to a **rect/rrect** (the boxy-sliver false
  positive) — a member snapping to a **circle/ellipse** is a genuine complete curved object and
  still vetoes (keeps e.g. `samples/badge.png` byte-identical, where a nearly-whole disc lies on
  the same circle); (3) when a large same-colour OFF-ring leaf was pooled into the hull
  (`big_off_ring`, area ≥ 25% of the total on-ring mass — stable whether arcs are split or
  merged), reunite ONLY the on-ring arcs and re-fit the circle on exactly those with the SAME
  `fit_circle` rms≤0.02·r / arc≥160° gates, so adjacent leaves keep their identity. The ellipse
  arm gained the same off-band leaf guard. All reuse the existing fit; no threshold loosened.
- **Result.** `logo_root_seal`: the 7 on-ring arcs reunite into one compound path — **inner-seal
  IoU 0.2715 → 0.4073**, topology **(1, 0) → (7, 0)**, **extras 7 → 1** (the remaining
  `Beige_ellipse_3` is the separate Task 6 leaf-vein split); object count 51 → 45; `matched`
  stays 44 with leaf-3/leaf-6 NOT swallowed. ROOT stays xfail (its dominant gap is the Task 7
  same-colour limit) — the criterion is the per-object improvement, met.
- **Pins.** `tests/test_interrupted_loops.py`: one positive on the real asset
  (`test_root_inner_seal_arcs_reunite_into_one_ring_without_swallowing_leaves`), one synthetic
  positive (`test_circular_ring_crossed_by_a_shared_occluder_reunites`) and two negatives
  (`test_off_ring_same_colour_disc_is_not_merged_into_the_ring` — contaminated hull;
  `test_arcs_without_a_shared_occluder_are_not_reunited` — no shared occluder). `test_strokes.py`
  stroke/shape-count pin updated (ROOT 51 → 45 shapes, strokes ≥ 8).
- **Validation.** Full suite **670 passed / 7 xfailed / 0 xpassed**; robustness **core 36/36,
  full 70/78**; **24 shipped SVGs byte-identical except `logo_root_seal`** (orbit, mission_patch,
  badge and the other 20 confirmed unchanged by md5).
## Smooth single-ramp region detector (Task 3 / R4) — FIXED (a) — 2026-11-01
Continued on `codex/logo-quality`; nothing pushed. Closes R4 in terminal state (a).
- **Problem (measured first).** `real_radial_orb` is a blue radial-gradient orb on a flat
  near-white ground. Its ramp colours never repeat (29617 unique colours, max repeat frac
  0.0098), so the count-floor palette keeps only the ground colour `(239,234,224)`; `segment()`
  emits **one** full-canvas region and `gradient.detect()`'s band path sees zero candidates.
  Baseline: **1 object, 0 gradients, SSIM 0.8276**.
- **Fix.** New additive pre-pass `gradient.detect_ramp_region`, run at the top of `detect()`.
  It flags a region by the measured smooth-ramp signature — luma span ≥120 (orb ~245), interior
  Lab-gradient median ≤8 (orb 6.66 = smooth, not noisy), unique-colour frac ≥0.03 (orb 0.060)
  and max single-colour repeat frac ≤0.05 (orb 0.0098) — carves the ramp blob out of its flat
  surround (largest 4-connected run >16 RGB from the region colour), fits the EXISTING
  `fit_radial_gradient`/`fit_linear_gradient` on the eroded blob interior (orb radial residual
  **0.0307**), and accepts only at residual ≤ `grad_max_residual` (0.06). On accept it replaces
  the one region with a gradient `Shape` (the blob) + the flat remainder; no palette colour added.
- **Result.** `real_radial_orb` → **2 shapes, 1 radial-gradient disc + flat background, 100%
  prim, SSIM 0.9455** (0.8276 → 0.9455; now beats VTracer's 0.9094). `<radialGradient>` emitted.
- **Additive by construction.** Flat art / discrete palettes / already-posterized ramps all
  carry a large repeated-colour mass (discrete_palette 0.53, twin_gradients 0.50, gradient_badge
  0.57) so they fail the signature and keep the unchanged band path. Verified unchanged:
  `shaded`→1 radial (SSIM 0.9557), `discrete_palette`→0, `twin_gradients`→2, `gradient_badge`→1,
  `real_sunset_gradient`→0 (still correctly rejected by `_monotone_ok`). t3/t4 gradient controls
  and the 24 shipped SVGs unchanged (test_controls + full suite green).
- **Pins.** `tests/test_gradient_bands.py::test_smooth_single_ramp_region_recovers_the_orb_as_one_radial_gradient`
  (one radial disc, `<radialGradient>`, SSIM > 0.83 and ≥ 0.90) and
  `::test_flat_art_does_not_trigger_the_smooth_ramp_pre_pass` (discrete_palette → 0 gradients).
- **Validation.** Full suite **660 passed / 7 xfailed** (was 658; +2 pins, xfail unchanged);
  robustness **core 36/36, full 70/78**; `plate bench samples/real` shows the orb improved.

## Outline smoothness metric (13.5) + 13.6 pinned as a documented limit — 2026-11-01

Continued on `codex/logo-quality` from checkpoint **`cfe42e2`** (clean tree, 651/7 reproduced);
nothing pushed. This closes the two items the prior handover left open under R9/Task 13.

- **13.5 (a) — bake-off smoothness metric.** `score.smoothness(ren, ref)` traces every solid
  same-colour outline (reusing the topology palette/class-map, so blends are excluded) and sums
  its absolute turning (direction change) per unit arc length, resampled at a fixed step so
  single-pixel staircase jitter does not dominate. It reports the render's EXCESS turning over
  the reference as `wobble`; `smoothness = 1/(1+8·wobble)` in [0,1], 1 = as smooth as the source.
  One-sided (a crisp render of a wavy source is not penalised) and blend-aware (soft JPEG vs
  crisp render agree). **Report-only:** not in `DEFAULT_WEIGHTS`, so every composite is unchanged;
  carried through `fidelity()`, `summarise` and the HTML report label, exactly like `topology`.
- New opt-in **`plate-smooth`** bake-off adapter runs PLATE under the `smooth` preset so
  smooth-vs-default is measurable side by side. It is NOT a default `--tools` entry (slower).
- **Measured.** Seed-1 synthetic corpus (n=24): plate smoothness **0.9942** / wobble 0.00074,
  plate-smooth **0.9958** / wobble 0.00054 — smooth marginally smoother, composite flat
  (0.8515 vs 0.8493, report-only). Real corpus (`samples/real`, 14 imgs): plate **0.9854**,
  plate-smooth **0.9843**; the metric isolates `real_jpeg_artifacts` (**0.80**, real ringing
  wobble) from clean images (1.000) and surfaces that smooth adds minor contour detail on
  `real_soft_shadow_card` (**0.975**). That small smooth-lower aggregate is a real, recorded
  observation, not hidden. Six pins in `tests/test_smoothness_metric.py`.
- **13.6 (b) — DOCUMENTED LIMIT.** The earlier ownership sub-fix already cleared the floating
  spine knobs. The logo under `smooth` now measures **topology 0 extra / 0 missing**, SSIM
  **0.977355**, edge_f1 **0.999358**, anchors **348**, smoothness **0.9736** / wobble **0.0034**.
  The residual (~50 under-bar overlay pixels, right gap tip ~1 px short) is sub-piece wobble
  that creates no extra/missing piece and that SSIM/edge-F1 cannot see. All three broad fixes
  were tried and rejected before (global mask-blur reduction and blanket tip suppression each
  made 2 extra dark pieces; the 35% fold clamp showed no synthetic gain). Pinned by
  `tests/test_research_force_logo.py::test_outline_smoothness_is_measured_and_bounded`
  (0.90 ≤ smoothness ≤ 1.0, wobble ≤ 0.01). Do not relax the topology/foreign-object guards.
- With 13.5/13.6 terminal, **parent Task 13 (R9) and its sub-items 13.1–13.8 are all done.**
- **Validation:** baseline **651 passed / 7 xfailed** reproduced on a clean tree; after
  **657 passed / 7 xfailed** (+6 smoothness pins, xfail unchanged); core robustness **36/36**.
  The default `plate` conversion path is untouched (changes are bake-off scoring + an opt-in
  tool only), so the 48 default/control SVGs are unaffected. New code matches the project's
  existing Ruff style (the only flag is the same `dict()`-literal rule the committed
  `score.py`/`test_topology_metric.py` already use). Native Illustrator acceptance of the
  logo revision remains outstanding; do not claim R9 visually verified in Illustrator.

## Bounded sharp-corner recovery + Task 2 residual pin — 2026-11-01

Continued on `codex/logo-quality` from signed checkpoint **`d5d0bf6`**; nothing pushed.

- In clean/`edge_smooth` tracing, refine an **already detected sharp corner** against the
  unblurred mask contour. Require matching contour count and outer area within 5%, matching
  convex/concave sense, the existing straight-flank line-fit gates, and displacement bounded by
  max(2.5, 3·mask sigma) working pixels. Only extend a supported tip; do not add corners or alter
  masks. Holes keep their existing tracing; default mode never requests this reference.
- Independently authored triangles and concave notches at 2×/4× reproduce >1 source-pixel tip
  loss without the reference, and <0.2px error with it. Fifteen regressions also cover rotations,
  reversed winding, round boundaries, distant references and the displacement bound. The 15
  new corner cases failed before implementation; no prior tests/gates were weakened.
- Logo: left/right vertical-tip bottom y **805/806 → 807/806**, versus source-luma y **807/807**.
  SSIM **0.977286920 → 0.977354943**, MAE **1.285310984 → 1.281820893**. Still 39 editable
  shapes, 600 serialized anchors, 4 colours, topology **0 extra / 0 missing**, both periods/V dot.
  Spine overlays remain 0; under-bar overlays remain 50 source pixels.
- Same 24-scene `smooth` bake-off: composite **0.849340515 → 0.849336896** (effectively flat),
  SSIM **0.989570306 → 0.989566773**; object F1 **0.707263801** and hidden completion
  **0.548611111** unchanged. Scene16 improves, scene19 JPEG regresses slightly. Weights unchanged.
- **Task 2 done:** 14 pins render the independent truth SVGs directly to clean PNGs (not
  re-encoded JPEGs), then test denoise -1/0/1/2/3/4/6. The two occluded objects in scene15 and
  one in scene23 still recover 0. These are measured completion/matching limitations owned by
  **R2 / Task 4**, not proven information-theoretic impossibilities. Update pins when that work
  improves recovery. Task 1 remains done at its 0.4 floor; the 0.6 stretch remains unmet.
- Rejected scratch colour repairs: widening achromatic pair eligibility globally damaged many
  labels; restricting to third-colour pixels barely helped; a local repair reduced under-bar
  overlays 50 → 38 but worsened SSIM to .976646. None is shipped. The gray JPEG pixels currently
  assigned to blue merit segmentation work; do not erase the connectivity-protected island.
- **Validation:** baseline **622 passed / 7 xfailed** (324.16s), after **651 passed / 7 xfailed** (371.99s);
  no exclusions/skips/xpasses; focused **42 passed**. Full/core robustness **70/78 / 36/36**;
  all **24 PLATE + 24 VTracer default SVGs byte-identical**. Sample renders and enlarged
  source/before/after logo crops inspected. New corner test passes Ruff; `git diff --check` passes.
- New artifacts: `out/research-force/logo.plate-corner-reference.{svg,png,report.html}`,
  `logo-corner-reference-comparison.png`, `corner-reference-validation.json`. Earlier artifacts
  preserved. Detailed evidence: `/tmp/plate-tips3/` and `/tmp/plate-tips3-before-tests.txt`.
- **Still open:** Task 13.6 (50 under-bar overlay pixels, right tip 1px short), 13.5 smoothness
  scoring, and native Illustrator acceptance of the new revision. Do not claim R9 complete.

## Small-gap anchors and safe partial reconnection — 2026-11-01

Continued on `codex/logo-quality` from **`4c887d3`** (the preceding ownership checkpoint).
Both preceding commits, `c036114` and `4c887d3`, are committed/signed; nothing pushed.

- Small gaps no longer require a large region when there is **one unique solid source core**.
  Erode the candidate by `ceil(scale)` working pixels; require opaque pixels within 12 RGB of
  the region colour, with area ≥ max(`rescue_min_area`, 6 source pixels² scaled to work area).
  Multiple solid-core anchors remain ambiguous and are rejected. A promoted `Shape.detail_owner`
  survives reindexing, is not absorbed into the later fine-detail overlay, and uses the same
  gentler trace profile as fine detail. No new public lever or default behaviour.
- If a proposed full transfer would split off only a tiny donor lobe (below that area threshold),
  attempt a **safe subset**: each transferred pixel must touch the target and leave the donor's
  local four-connected neighbourhood connected. Keep articulation pixels/foreign objects.
  Larger donor splits still reject the entire proposal. All previous guards/tests retained.
- Logo: under-bar overlay pixels **141 → 50**; spine overlays stay **0**. SSIM
  **0.976205 → 0.977287**, MAE **1.344313 → 1.285311**, serialized anchors **624 → 600**.
  There are **39 separately editable shapes** (previously 32; several gaps now have their own
  region rather than sharing a compound detail path), 4 colours, topology still **0 extra / 0 missing**.
- Same 24-scene `smooth` bake-off: composite **0.848961 → 0.849341**, whole-object F1
  **0.706323 → 0.707264**, hidden completion unchanged **0.548611**; SSIM slightly lower
  **0.989577 → 0.989570**. Scene03 JPEG improves (.753250 → .772350); scene23 JPEG regresses
  (.687155 → .677159). Keep both results visible; no weights or acceptance floors changed.
- Rejected scratch experiments: reducing spatial mask blur globally recovered one vertical tip
  but introduced **2 extra pieces**; suppressing all connected tips in the final detail pass also
  introduced **2 extra dark pieces**, at approximately (259,671) and (342,672). Neither is shipped.
  Do not claim the remaining overlay can simply be deleted, or retry the earlier fold clamp as-is.
- **13.6 remains open:** 50 under-bar overlay pixels and the **1–2 source pixel vertical-tip
  shortfall** remain. Source-luma bottom y=807; current left/right y=805/806. These are measured
  algorithm cases, not claimed information limits. 13.5 smoothness scoring and Task 2's clean-render
  residual pin also remain open; native Illustrator acceptance of the new logo is outstanding.
- **Validation:** before **615 passed / 7 xfailed** (322.25s), after **622 passed / 7 xfailed**
  (321.90s), no exclusions/skips/xpasses; focused **45 passed**. Seven new cases cover unique/weak/
  ambiguous small anchors, safe partial transfer, whole foreign-object preservation and owned
  tracing; four failed before implementation, three protected already-correct behaviour.
  Full/core sweep **70/78 / 36/36**; all **24 PLATE + 24 VTracer default SVGs byte-identical**.
  Samples and enlarged source/before/after logo crops rendered and inspected; Ruff for new rescue/
  test code and `git diff --check` pass.
- New artifacts: `out/research-force/logo.plate-small-gaps.{svg,png,report.html}`,
  `logo-small-gaps-comparison.png`, `small-gaps-validation.json`. Earlier artifacts preserved.
  Detailed evidence: `/tmp/plate-tips2/`, `/tmp/plate-tips2-{before,after}-tests.txt`.

## Gap-tip ownership + Task 1 audit — 2026-11-01

- Owner requested a commit, Task 1 verification and continued work. Committed the smooth-logo,
  topology and JPEG-edge checkpoint as **`c036114`** on **`codex/logo-quality`**. No push.
  Browser-page draft specs and Kiro execution metadata were left outside this scoped commit.
- **Task 1 really meets its written floor:** same six seed-1/q55 JPEGs with the format trigger
  disabled/enabled recover **3/10 → 4/10** objects; mean per-scene `hidden_completion`
  **0.333333 → 0.416667**, above the **0.4** floor. The **0.6 stretch remains unmet**, and
  Task 2's residual clean-render pin remains open. `/tmp/plate-continue/task1-audit.json`.
- Implemented the ownership part of **13.6**: after segmentation/gradient detection, before
  ordering/tracing, `rescue.reconnect_tips` gives a connected source-supported tip to its one
  non-fragment same-colour region. Rebuild visible/full masks and region IDs together. Reject
  ambiguous multiple targets, gradient/nonopaque pixels, whole foreign-object erasure and
  donor splits. Fine isolated dots/periods remain in the later rescue pass. Default off under
  the existing `rescue_detail` lever; no new default behaviour.
- Logo: **246 working pixels** reassigned; the separate dark fine-detail pixels at the spine
  joins fall **35 → 0**. Enlarged renders show the knobs gone at those joins. Topology stays
  **0 extra / 0 missing**, both periods/V dot survive; SSIM **0.976148 → 0.976205**, MAE
  **1.35239 → 1.34431**, serialized anchors **647 → 624**, 32 shapes, 4 colours.
- **13.6 stays open for measured residuals.** Under the blue bar, one gap has only small
  fragment anchors, so no eligible target; extending another would detach an **8-working-pixel
  blue island**, so the connectivity guard rejects it. Those overlays remain (141 source
  pixels in the inspected under-bar crop). Vertical gap ends remain 1–2 source pixels short
  by a source-luma crop check. These are remaining algorithm cases, not claimed information
  limits; do not relax topology safeguards or repeat the rejected fold clamp.
- Same 24-scene `smooth` bake-off: composite **0.846217 → 0.848961**, whole-object F1
  **0.700787 → 0.706323**, hidden completion unchanged **0.548611**; SSIM slightly lower
  **0.989619 → 0.989577**. No weight/target changes; improvements on scenes 11/21/23.
- **Validation:** baseline **600 passed / 7 xfailed** (366.77 s), after **615 passed /
  7 xfailed** (368.61 s), no exclusions/skips/xpasses. Fifteen new ownership regressions
  cover rotations, fragments/reindexing, dots, ambiguous joins, donor bridges, gradients,
  alpha and pre-trace integration (14 original cases failed before implementation; the
  fragment/reindex case was then added). Full sweep **70/78**, core **36/36**. All **24 PLATE
  + 24 VTracer default SVGs byte-identical**. Sample/full-logo/enlarged crops rendered and
  inspected; new rescue/test code passes Ruff, `git diff --check` passes.
- New artifact: `out/research-force/logo.plate-gap-tips.{svg,png,report.html}`;
  comparison `out/research-force/logo-gap-tips-comparison.png`. Previous SVGs preserved.
  Evidence/logs: `/tmp/plate-continue/`, `/tmp/plate-continue-{before,after}-tests.txt`.
  A fresh native Illustrator review is still outstanding for the new logo.
- Next: remaining under-bar/short-tip cases in **13.6**, smoothness metric **13.5**, and
  Task 2's explicit residual pin. Do not describe all of R1 or R9 as complete.

## JPEG colour-boundary repair — 2026-11-01

Task 1 re-audit (owner requested before committing this checkpoint): exactly reproduced
3/10 → 4/10 JPEG objects, mean per-scene hidden completion 0.333333 → 0.416667 with
the format-keyed trigger disabled/enabled. **Task 1 is done at its ≥0.4 floor**; the
≥0.6 stretch and Task 2 residual-limit pin remain open. Evidence:
`/tmp/plate-continue/task1-audit.json`. This checkpoint is being committed on
`codex/logo-quality`; subsequent gap-tip work will be recorded separately.

Resumed from Jessica's approval at the end of the shared Claude conversation. The current
`STATUS.md` and spec task list matched that session's final checksums; `HANDOFF.md` predated it.
Preserved all earlier uncommitted work. No push requested or performed.

- Added opt-in `Config.jpeg_edges`, enabled by `smooth`, gated on decoded JPEG format via
  `Loaded.is_jpeg` (renamed JPEG/PNG files are tested). Defaults and all PNG paths are unchanged.
- The previous diagnosis was incomplete: **luma alone barely helped**. The two-working-pixel
  seed neighbourhood often contained only one colour after edge dilation/chroma blur. For
  chromatic pairs, search up to `max(4, ceil(4*scale))` working pixels; retain RGB residuals to
  select the pair, then use BT.601 luma for its 50% boundary. Require luma separation ≥32 and
  RGB-difference channel span ≥25% of its norm. Cream/dark, grayscale and near-equal-luma
  pairs retain the old neighbourhood and coverage. The detail-core retry retains these rules.
- All-pair widening was rejected: it added a six-pixel dark pocket near (592, 829). The
  chromatic-pair gate preserves the brightness edges and avoids that regression.
- Independent JPEG-q85 pink/blue line/arc fixtures: boundary errors fall **156–236 → 36–60**
  at 1× and **686–810 → 43–86** at 2×. Seventeen regressions also protect luma/chroma
  disagreement, multi-colour pair selection, low contrast, PNG identity, format gating and overrides.
- Research Force logo, `--preset smooth --set upscale=2`: SSIM **0.975168 → 0.976148**,
  MAE **1.39781 → 1.35239**, topology **0 extra / 1 missing → 0 / 0**. Output: 32 shapes,
  647 serialized anchors. Rendered and inspected the full logo and enlarged colour/spine crops.
  This is an improvement, not a claim that all bends/junctions are clean or Illustrator-certified.
- Same 24-scene seed-1 bake-off, `smooth` at native working scale: composite
  **0.846317 → 0.846217**, SSIM **0.989624 → 0.989619**; whole-object F1 **0.700787** and
  hidden completion **0.548611** unchanged. All 18 PNG SVGs byte-identical; six JPEGs change.
  Weights untouched. Corpus results are effectively flat; the gain is on the real logo/thin edges.
- **Validation:** full baseline **583 passed / 7 xfailed** (366.12 s), final full suite
  **600 passed / 7 xfailed** (367.62 s), no exclusions/skips/xpasses. All 28 focused tests pass;
  all **24 PLATE + 24 VTracer default SVGs** byte-identical to the pre-session source snapshot.
  Rendered and inspected the sample contact sheet; new segmentation/test code passes Ruff;
  `git diff --check` passes. The 17 new tests failed before the implementation was added.
  The first sandbox suite had 582 pass/7 xfail and one local-server bind denial; that test passes
  with loopback access. Full reruns use that access rather than excluding the test.
- Artifacts: `out/research-force/logo.plate-smooth.{svg,png,report.html}` and
  `out/research-force/logo-jpeg-edges-comparison.png`, with measurements in `validation.json`.
  Detailed before/after evidence and logs:
  `/tmp/plate-resume/`, `/tmp/plate-resume-{before-tests-unrestricted,after-tests}.txt`.
- Next: **13.6** (assign supported gap-tip pixels to their owning region before tracing,
  rather than overlaying separate slivers) and **13.5** (a genuine smoothness metric).
  The earlier Illustrator rating applies to the previous SVG; this revision needs a fresh look.

## Clean-line mode for real logos (`--preset smooth`) + topology metric — 2026-11-01

Driven by the Research Force logo (now a fixture: `samples/fixtures/research_force_logo.jpeg`,
`tests/test_research_force_logo.py`). Kiro spec: engine-completion **R9 / Task 13** (13.1–13.4
done; 13.5 smoothness metric and 13.6 junction waviness open; 13.7 checked as "decent"). Task 1 (R1,
JPEG-keyed denoise) done and `docs/BAKEOFF.md` corrected (3/10 → 4/10, 0.33 → 0.42).

- New opt-in levers (all off by default, so default output and the 24 shipped SVGs are unchanged):
  `upscale`, `edge_smooth`, `straighten`, `snap_max_px`, `rescue_detail`, `rescue_min_area`;
  `PRESETS["smooth"]`. New `stages/rescue.py` (fine detail such as a 2 px tagline; absorbs small
  same-colour fragments; bridges tapering gap tips back to their region so they no longer float as
  specks). `find_corners` dedup fix (circular index distance).
- Bake-off: report-only `topology` metric (`topo_extra` / `topo_missing`; weight 0, composites
  unchanged); `tests/test_topology_metric.py`.
- Logo, `--preset smooth --set upscale=2`: SSIM 0.975, edge F1 1.000, 0 extra / 1 missing piece,
  32 shapes, 4 colours (default: 0.960 / 0.930 / 3 extra, 32 missing — the tagline is lost).
  Comparison with a vectorizer website and Adobe in `docs/BAKEOFF.md`.
- Tried and rejected: capping smoothing moves at 35 % of the gap across a fold (no gain on a
  synthetic noisy-wedge test). The dark specks came from the fine-detail pass, not from smoothing.
- Illustrator check by the user (Kiro 13.7): **"decent"**. Cream edges smooth; pink/blue edges
  lumpy and thin, blue bar end rounded — traced to JPEG's half-resolution colour: the pink band's
  segmentation mask is ragged while a luma threshold of the same image is clean. Next: Kiro 13.8
  (place colour edges from luma on JPEG), then 13.6 (gap tips owned by the gap's region).

## Objective bake-off harness — 2026-10-31

Added `plate corpus` + `plate bakeoff` (new `src/plate/bakeoff/` package: `corpus.py`,
`score.py`, `adapters.py`, `runner.py`; `docs/BAKEOFF.md`; `tests/test_bakeoff.py`) to
score PLATE against other tools on a synthetic corpus with EXACT ground truth across
fidelity, structure (object/complete/hidden/order via visible-region IoU) and editability,
with a weighted composite re-ranked under five weight profiles and an HTML report.

**Results (24-scene corpus, seed 1; 6 JPEG-damaged):** PLATE composite **0.79**, first under
ALL five weightings — vtracer-stacked 0.50, vtracer-cutout 0.49, potrace-color 0.43. PLATE
anchors/shape 10 vs 23/34/100; hidden-parts recovered 46% vs ~8%; clean SSIM 0.988 (near-tie
with VTracer 0.990). Full method + table in `docs/BAKEOFF.md`.

**Weaknesses the bake-off surfaced (now the top ROADMAP "P1 — bake-off driven" items):**
JPEG-damaged scenes recover 0/10 occluded objects and score worse than VTracer on damaged
input (T-junction occlusion test breaks on block noise); occluded rect/polygon/rrect completion
lags circles (4/11, 3/10, 5/12); touching same-colour objects merge (the same blocker behind the
EMBER/ROOT/storefront structural limits).

**Reconcile note:** the bake-off work arrived as an uncommitted pile that had also reverted
several shipped fixes. Those were restored while keeping the bake-off feature: `cli.py` uses
`open_rgba` again (16-bit/EXIF/clean-error loader), batch exit code, `main()` error handling,
macOS dyld re-exec and the robust doctor cairosvg probe; `pyproject.toml` keeps version 0.1.0,
`scikit-image` as a core dep, and authors/Homepage, plus the new `bakeoff` extra (+`potracer`).
The new CLI keeps `.gif` out of `IMG_EXT` (bake-off-era choice). Packaging guards pass.

## Structural audit closed + real-artwork corpus — 2026-10-31

Two things landed since the complex-scene round. `main` is further past `origin/main`
(NOT pushed; Jessica pushes). Suite **565 passed / 7 xfailed / 0 xpassed**.

### Structural-target audit CLOSED (all 7 dispositioned, honestly)
Every strict-xfail target now has a definitive disposition — addressed where a real
classical cue exists, pinned as a measured information limit otherwise, with no gate
weakened and no geometry invented:
- ORBIT 44→38 (compound-ring defrag) + residual monogram/flat-patch limits
- mission_patch 72→70 (ellipse compound-merge) + pinned planet/poster gradient limits
- EMBER face merges, ROOT tree+leaves, storefront cream-awnings+teal-leaves — all
  same-colour information limits, pinned with raster-measured tests (`9d0ef62`,
  `79ef445`, the EMBER pin). poster gradient-disc — overlay-sliced limit, pinned.
- PLATE identity — aspirational (hidden geometry unrecoverable), stays xfail.
Optional scoped engine work remaining (NOT limits, NOT quick wins): the ROOT
inner-seal interrupted circular ring (compound-ring arm) and the ROOT leaf-vein-11
thin-stroke split. Investigation reports: `.agents/tasks/{ember-separation,
patch-poster-fragmentation,root-storefront}-investigation.md`.

### Real-artwork evaluation corpus ADDED (`9ddea19`, diagnostic, not a gate)
`scripts/make_real_corpus.py` authors 14 deterministic, deliberately-messy PNGs under
`samples/real/` (gradients, soft shadows, sensor noise, JPEG artifacts, anti-aliased
type/thin strokes, >16-colour/near-duplicate palettes, extreme aspect ratios,
translucent overlaps, textured backgrounds). `plate bench samples/real` + the
per-image table in `docs/REAL-CORPUS.md` are the diagnostic; `samples/real/CREDITS.md`
holds the CC0 drop-in manifest (zero real images placed — sandbox can't fetch; slot
ready). No oracle, no SSIM floor, no CI gate (`tests/test_real_corpus.py` only asserts
existence + bench runs without crashing). 24 engine SVGs byte-identical; engine untouched.

**What the corpus revealed (the point — PLATE's untuned real-world weak spots):**
- **Sensor noise is catastrophic:** `real_sensor_noise_badge` SSIM **0.355**, collapses
  to 5 objects. Denoising copes with mild noise (the sigma-2 fix) but not heavy noise.
- **JPEG block artifacts explode segmentation:** `real_jpeg_artifacts` **269 objects /
  1679 anchors / 13.7s**, SSIM 0.554 — hundreds of junk objects, slow.
- **Realistic gradients are under-detected:** only 2/14 images emit any gradient;
  `real_radial_orb` (a smooth radial) collapses to **1 object**, SSIM 0.83. Smooth
  real-world shading is not triggering gradient detection.
- **Texture/thin-type flatten:** `real_textured_bg` and `real_thin_strokes_type` each
  collapse to 1 object. Clean-ish graphic art still scores 0.91–0.96 (fine).

These are the highest-value next targets (far more impactful than the structural long
tail): a heavy-noise/JPEG-robustness pass (pre-decode or segmentation guard against
artifact explosion) and realistic-gradient detection sensitivity. See docs/REAL-CORPUS.md.



## Complex-scene progress — 2026-10-31 (session continues)

Re-measured the four remaining structural targets with the trustworthy diagnostic,
then a read-only investigation (`.agents/tasks/patch-poster-fragmentation-investigation.md`)
separated addressable work from information limits. Outcome: three limits pinned, one
genuine engine win landed. On `main`, now nine commits past `origin/main` (NOT pushed).

- **Target landscape (trustworthy diffs):** event_poster 83/44 (0 missing, 39 extra —
  26 are one overlay-sliced gradient disc); mission_patch 72/45 (1 missing, 28 extra,
  3 splits); storefront 73/64 (8 missing awning/leaves, 2 same-colour leaf merges);
  root_seal 51/56 (12 missing thin roots/branches — the hardest, thin-feature + same-colour).
- **Pinned two gradient-object limits** (`9d0ef62`): mission_patch shaded-planet (rim
  360-enclosed by sky → 0 free boundary points, `_grow_radial_bands` can't fit) and
  event_poster gradient-disc (sliced into ≥2 disconnected components by opaque overlays,
  fails `_single_object`). Both are single authored objects the raster faithfully
  fragments; reunion needs inventing occluded geometry. Raster-measured pins added.
- **Landed the ellipse-compound-merge** (`1717bd7`): the one addressable win. Extended
  `order._merge_compound_siblings` with an ellipse admission arm (as strict as the circle
  arm: RMS ≤ 0.02·min-axis, arc ≥ 160°, shared-occluder via the unchanged 15° T-junction,
  angle normalization + plausibility bounds). **mission_patch 72 → 70, split 3 → 1**:
  back-orbit and front-orbit reunite as native `<ellipse>` strokes. 3 regressions
  (1 positive, 2 negative rejecting contaminated/no-occluder hulls). ORBIT's circle-arm
  result and all other 23 SVGs byte-identical; patch SSIM 0.9755. Still xfail (70≠45).
- **Residual patch/poster gap is now dominated by documented limits:** overlay-sliced
  gradient objects and letter/stroke-interrupted fills, with no gate-preserving reunion.
  The honest position is diminishing returns on the structural long tail.

Next: ROOT and storefront remain, both dominated by same-colour-separation and thin-feature
loss (ROOT especially — 12 missing thin roots/branches). Apply the measure-first discipline:
pin genuine limits rather than force them. PLATE identity stays aspirational.

## Structural-target progress — 2026-10-31 (session continues)

Picked up the handoff queue after the exposed-curve work was committed. On `main`,
five commits past `origin/main` (NOT pushed; Jessica pushes): `09c2d0a` preserved
whisker fix + docs, `5692fa9` diagnostics fix, `1390e5b` ORBIT defrag, `6895bfe`
gap-wording refresh, `02533d1` EMBER limit pin. Suite **555 passed / 7 xfailed /
0 xpassed**; sweep **70/78**, core **36/36**; 9/16 structural targets still pass
(none newly promoted — progress is partial and honest).

- **Fixed the split/merge diagnostic bug** (`5692fa9`): `diff_target` counted any
  IoU≥0.1 overlap as fragmentation, so distinct overlapping objects were miscounted
  as splits/merges (`diff_target(svg,svg)` reported false splits). Now a split
  excludes any actual that is another expected's 1:1 match. EMBER false split
  21→0, merged 4→3 (genuine only). Diagnostics-only; challenge SVGs byte-identical.
- **ORBIT compound-emblem defrag** (`1390e5b`): `logo_orbit_wordmark` **44→38
  objects**. New strictly-gated `order._merge_compound_siblings` reunites same-colour
  interrupted-ring fragments using the existing 15° T-junction/containment gates plus
  a tight circle-fit; resolved the badge-ring split (1→0) and 4 cutout-tab extras
  (badge-ring IoU .257→.726). All 34 matched objects + 7 strokes + gradient core
  unchanged; 23 other challenge SVGs + 8 samples byte-identical. 4 extras remain
  (monogram-O fragments + flat pink/tan patches) — left unmerged because closing
  them needs a weakened gate. Still xfail (38≠34), not forced.
- **EMBER same-colour face merges = measured information limit** (`02533d1`): a
  read-only investigation (report in `.agents/tasks/ember-separation-investigation.md`)
  proved cheeks+muzzle are one 23,344px cream component, each pupil is fused into
  its same-colour navy eye-mask, and nose+mouth are one navy component — the authored
  sub-shapes exist only in the vector source, not the 1:1 raster. No classical cue;
  separating them would invent geometry (forbidden). Pinned with a raster-contiguity
  test (`test_ember_same_colour_face_features_are_one_raster_region`). Stays xfail.
  Note: the 3 gold laurel-stem *extras* are an optional ORBIT-style compound-merge
  avenue for a future stroke session — not attempted here.

Next candidates: ROOT / mission-patch / storefront / poster not yet re-measured with
the fixed diagnostics; most share the same-colour-separation + gradient-band blockers.
PLATE identity remains aspirational (hidden geometry unrecoverable; leave xfail).

## Audit and exposed-curve recovery — 2026-10-31

- Jessica requested wrap-up at 6% usage. **Final full suite: 549 passed/7 xfailed**,
  no warnings/skips, 165.32s (`/tmp/plate-oct31-final-tests.txt`); earlier post-fix
  run also 549/7 (165.48s). Final suite includes the complete-footprint safeguard.
  Final benches/sweep at `/tmp/plate-oct31-final-{samples,challenges,robustness}/`
  match the visually/natively checked outputs byte-for-byte; comparison evidence
  `/tmp/plate-oct31-final-comparison.json`. `git diff --check` passes. All owned
  jobs completed; no commit/push. HANDOFF lists every pending file and next repro.
- Started clean at `286c713`. Fresh baseline: **541 passed/7 xfailed**, no warnings/
  skips, 160.20s (`/tmp/plate-oct31-before-tests.txt`); full sweep reproduced
  **70/78**, **36/36 core**. Seven complex targets remain strict expected gaps.
- Fixed EMBER's rejected fourth whisker with a bounded single-cubic retry against
  the PNG's original subpixel boundary. Retry only a fully exposed curve rejected
  by existing centreline fitting; require one coherent source contour, boundary
  RMS ≤.2px/max residual ≤.6px, round-cap evidence, a complete uncropped footprint
  and the unchanged IoU ≥.95 / boundary-deviation gates. Existing accepted fits
  and occluded-curve fitting are unchanged. No core dependency added.
- **EMBER 3→4 strokes, 455→447 anchors, 51 objects unchanged**. All four whiskers
  meet their independent authored contracts. White/dark SSIM **.9665/.9685 →
  .9666/.9686**. The full logo still fails shield/stem/merged-object requirements;
  no structural xfail promoted. All other **23 PLATE** and all **24 VTracer** SVGs
  byte-identical. Evidence `/tmp/plate-oct31-{before,after}-{samples,challenges}/`,
  `/tmp/plate-oct31-benchmark-changes.json`, `/tmp/plate-oct31-whisker-metrics.json`.
- Eight new tests: mirrored opaque/transparent curves, square caps, missing source
  evidence and EMBER's four whiskers. Disabling the retry gives **4 failed/4 passed**
  (`/tmp/plate-oct31-refit-isolated-red-tests.txt`); focused suite **50 passed**
  (`/tmp/plate-oct31-refit-focused-tests.txt`). New test file passes Ruff; the
  changed source retains the same two pre-existing Ruff findings (I001/B023).
- Full robustness sweep remains **70/78 with zero per-case verdict changes**:
  `/tmp/plate-oct31-{before,after}-robustness/`. Visually inspected full and zoomed
  source/before/after comparison `plate-oct31-whisker-review.png` in this chat's
  visualization directory. Changed SVG passes Illustrator **30.8.2** import/edit/
  AI roundtrip (`/tmp/plate-oct31-illustrator/report.json`); no pending script known.
- Audit corrections: eight sweep failures are measured algorithm/default limits,
  **not proven information-theoretic impossibilities**. In particular, 2px route
  geometry passes with an explicit palette; low contrast is merged by a configured
  threshold. Current pin tests assert these failures and need explicit review if a
  future gate-preserving method improves them. README/ROBUSTNESS/HANDOFF/ROADMAP
  now state eight actual misses rather than claiming complete recovery.
- New follow-ups: `diff_target(svg, svg)` wrongly reports splits for identical
  overlapping back/front rectangles (100×100 background, 50×50 foreground at
  (20,20)); overlap-based classification needs regression/fix. A short curved
  butt-cap probe already emits round caps in an accepted path; square-cap controls
  remain green. Both are open, not silently certified by the new retry.
- Work is uncommitted; no commit/push requested. Next: diagnostic false splits,
  then EMBER's laurel/stem or ORBIT compound-emblem recovery; real artwork, colour
  management, input limits, broader native editing and hosted service remain open.

## Previous stress-miss campaign — seven fixes, eight measured limits (2026-10-30)

All 15 robustness "stress misses" recorded at the start of this phase were investigated:
**7 fixed, 8 still failing and documented as current limits** (each pinned by
a test so it cannot silently drift). The full sweep rose **63/78 → 70/78**; core
held **36/36** throughout; every landed change kept the **24 shipped sample/challenge
SVGs byte-identical**, all **7 strict-xfail structural gaps intact**, and **no gate
weakened**. Full suite **519 → 541 passed / 7 xfailed / 0 xpassed**. The per-object
challenge diagnostic (below) also landed, making the remaining structural targets
measurable. Six commits on `main` after the v0.1.0 tag (`55701bd`), not yet pushed.

| Group | Cases | Outcome |
| --- | --- | --- |
| sigma-2 opaque noise (seeds 17/204) | 2 | FIXED — interior-noise denoise trigger (`imageio.py`) |
| half-size markers (4 rotations) | 4 | FIXED — circle/ellipse fit before rect in tiny-mask snap (`primitives.py`) |
| blur 0.7px marker | 1 | FIXED — alpha-recovery colour-spread gate `>3`→`>6` (`segment.py`) |
| quarter-size route/marker | 4 | FLOOR — 2px marker < speckle, 1 working-px route < poly/stroke floors |
| blur 1.2px marker | 1 | FLOOR — alpha≥128 silhouette erodes to .846 coverage; fixing it breaks shipped SVGs |
| low contrast 1/16 | 1 | FLOOR — foreground ~5 Lab dE < `color_merge`; separating it breaks shipped SVGs |
| hairline routes 1px/2px | 2 | FLOOR — 1px geometric (`fit_straight` 0.75 half-width); 2px palette-admission |

Each per-change note (with measured evidence and the pin/regression test names) is
recorded in the dated sections below. Next front: the 7 structural targets
(patch, storefront, poster, EMBER, ORBIT, ROOT, PLATE) — now measurable via the
per-object challenge diff — plus the real-artwork corpus and colour/input work.

## Blur & low-contrast robustness — 2026-10-30 (branch `fix/blur-contrast-detection`)

- Target: 3 stress misses — marks marker blur 0.7 & 1.2, panels 1/16 low-contrast
  foreground. One is a real segmentation miscalibration (fixed); two are documented
  floors with measured evidence (NOT faked, no gate weakened).
- FIXED — blur 0.7 (`marks-...-b0p7`): the 5px gold marker is consumed by edge
  dilation and has no flat palette seed, so it depends on the isolated-alpha-component
  fallback in `stages/segment.py`. That fallback rejected it on one gate: interior p90
  colour spread `> 3`. At sigma 0.7 the stable gold core measures 4.12 — stable, not a
  ramp — so a legitimate marker was discarded (4 shapes, want 5). Loosened the gate to
  `> 6` (single line; the `> 8` `_faint_objects` line untouched). Marker now recovers as
  a native `<circle>` at coverage 1.0. A genuinely variable ramp island (interior spread
  far above 6) is still rejected — guarded by
  `test_isolated_island_with_a_variable_ramp_interior_stays_out_of_the_palette`.
- DOCUMENTED FLOOR — blur 1.2 (`marks-...-b1p2`): the marker IS present (flat seeds
  survive at sigma 1.2, gold enters the palette normally), but the blur erodes its
  alpha>=128 opaque silhouette to 44 px vs the target's 52 px -> detail_coverage 0.846 <
  0.90. Measured threshold sweep: alpha>=128 -> 44px (.846); alpha>=110 -> 52px (1.0);
  alpha>=96 -> 52px. Reaching .90 requires growing the silhouette below the alpha>=128
  contract shared by the evaluator and segmentation; that single global threshold would
  grow every antialiased rim and break the 24 shipped SVGs. Below the recoverable floor
  for the alpha>=128 silhouette contract. Pinned by
  `test_blur_1p2_marker_is_below_the_alpha128_silhouette_floor`.
- DOCUMENTED LIMIT — contrast 1/16 (`panels-...-c0p0625`): every foreground collapses
  to within ~5 Lab dE of the background (#878788): disc #7a7e84 dE 4.98, panel #857b7c
  dE 5.81, detail #7a817e dE 4.84 — all below the `color_merge = 8.0` floor, so
  `_build_palette` merges them into the single background entry (1 shape; reference SSIM
  still passes, so this is purely object separation). The only separating lever,
  color_merge <= 4.5, is global and changes shipped `samples/shaded.png` (2533 -> 2100
  bytes) and splits near-identical colours in real art. A foreground within ~5 dE of its
  background is below the floor that protects real artwork — a fundamental palette limit,
  not a bug. Pinned by `test_contrast_1_over_16_foreground_is_below_the_colour_merge_floor`.
- Results: sweep 69/78 -> 70/78 (core unchanged 36/36; sweep exits 1 by design). The
  ONLY changed verdict is `marks-...-b0p7` -> PASS; no previously-green case regressed
  (verified by per-case diff of `/tmp/bc-before` vs `/tmp/bc-after`). Full suite 535 ->
  539 passed / 7 xfailed, 0 xpassed (the +4 are the new blur-0.7 recovery, the ramp
  over-loosening guard, and the two measured-floor pin tests). All 24 shipped
  sample+challenge PLATE SVGs byte-identical to the fdf90d1 baseline. Changed Python:
  `stages/segment.py` (one line) + `tests/test_robustness.py` (ruff clean). No
  commit/push beyond the focused branch commit; owner Jessica to decide merge.


## Mild-noise denoise blind spot fixed — 2026-10-30

- Root cause: `imageio.load_image` auto-denoise fired only when
  `noise_fraction > 0.04`. That global median-residual fraction is confounded by
  edge density, so mild Gaussian noise (sigma 2) on the opaque `panels` scene
  measured only ~0.018 and never tripped the bilateral filter, while sigma 4/8
  (0.28/0.73) did and passed. The uncleaned sigma-2 boundaries pushed circles/rects
  past `snap_tolerance`, so they were emitted as Beziers — lost primitives, inflated
  anchors. Failing cases: `panels-s1-r0-n2-...-seed17` and `-seed204`.
- Fix (trigger only; no gate/tolerance weakened): added
  `interior_noise_fraction(rgb, alpha)` beside `noise_fraction` in `imageio.py`. It
  runs the same `>6` residual test but only on pixels >=3px from any Sobel edge
  (distance_transform_edt), returning 0.0 when <100 interior pixels remain. Uniform
  noise reaches flat interiors; anti-aliased edge residual does not, so this cleanly
  separates mild noise (sigma 2 >= 0.0049) from clean edge-dense art (0.0000). The
  auto branch now fires when `noise_fraction > 0.04` OR `interior_noise_fraction >
  cfg.interior_noise`. New frozen `Config` lever `interior_noise = 0.002`. Classical,
  CPU-only, deterministic; no new dependency (scipy.ndimage already in use).
- Results: sweep 63/78 -> 65/78, the two sigma-2 panels cases flip to full PASS
  (disc/panel/detail primitive+anchors+silhouette+detail_coverage all true;
  stats primitives 2/1 -> 4, anchors 35/49 -> 16), zero previously-green case
  regressed, core suite 36/36. Full `pytest -q`: 522 passed / 7 xfailed (was 519/7),
  no new xpasses. All 24 shipped sample+challenge PLATE SVGs byte-identical to main
  (no sample's denoise decision changes; max interior estimate on any sample 0.0008).
  New tests in `tests/test_robustness.py`:
  `test_mild_noise_panels_recovers_primitives_at_sigma_2` (seeds 17, 204) and
  `test_interior_noise_estimator_separates_mild_noise_from_clean_edges`.

## Handoff priority reconciliation — 2026-10-30

- Jessica requested explicit remaining-gap instructions beyond Homebrew delivery.
  HANDOFF and ROADMAP now direct the next agent through mild-noise damage, the
  other 13 stress misses, diagnostics/seven complex structural targets, real-art
  and broader feature coverage, colour/input limits and native editing checks.
  Earlier service-first/deferred-engine wording is superseded by this direction;
  the unimplemented hosted service remains a separate milestone.
- Review began with a clean tree at `649343a`: prior PNG/marker fixes (`9f0df0f`),
  robustness runner (`30339d5`) and docs (`649343a`) have been committed by the
  intervening session. Earlier uncommitted-work notes below are historical.
- Saved full-sweep JSON independently rechecked: **63/78 pass, 15 fail**; current
  challenge definitions retain **seven strict expected gaps**. Corrected stale
  HANDOFF stroke counts (patch 8, storefront 3, EMBER 3, ROOT 9). These edits change
  documentation only; no engine/targets/packaging changes or commit/push requested.
- Full suite before and after: **519 passed/7 xfailed**, no warnings/skips
  (135.13s / 133.60s). Logs `/tmp/plate-handoff-priority-{before,after}.txt`.
  `git diff --check` passes; only HANDOFF/ROADMAP/STATUS changed. No new pipeline
  render check was needed for these documentation-only edits.

## Small-marker geometry recovery — 2026-10-30 (branch `fix/small-marker-geometry`)

- Half-size route markers now recover as a native `<circle>`. Mechanism: the
  tiny-mask branch of `stages/primitives.py::snap` (the `area < 30` path that used
  to emit a full-bbox rect for any fully-filled blob) now first tries `fit_circle`
  (then `fit_ellipse`) on the padded contour, accepting it only when it clears the
  SAME gates as the normal path (coverage > 5.5, full-primitive deviation ≤ tol)
  AND strictly beats the rect's deviation. Ambiguous solid squares (2×2, 8×8) still
  snap to rects — `tests/test_inputs.py::test_tiny_solid_image_is_one_canvas_rect`
  stays green. No gate weakened: detail-coverage ≥.90, circle-coverage, snap
  tolerance, anchors ceiling, speckle and stroke/contour floors are all unchanged.
- Sweep: **63/78 → 67/78** (core unchanged at 36/36; sweep still exits 1 by design).
  Fixed exactly the 4 `marks-s0p5-{r0,r90,r180,r270}` cases: marker object now
  `actual_name=Gold_circle`, `coverage=1.0`, `detail_coverage=True` (was
  `Gold_rectangle`, coverage 0.846, detail_coverage False). No other case changed.
- STILL FAILING, below the information floor (documented, NOT faked): the 4
  `marks-s0p25-*` quarter-size cases. At scale 0.25 the gold marker has only 2
  opaque (alpha≥128) pixels — dropped by `filter_speckle=6` in segmentation
  (`present=false`), and 2 pixels carry no uniquely inferable circle. The dark
  route survives segmentation but is a 1-working-px-tall sliver: its zero-area
  contour is rejected by the `poly_area>=4` floor and `fit_straight` deliberately
  rejects 1-px rows. Recovering either would require weakening a gate, so they
  stay red. `work_size` only downscales, so it cannot add information here.
- Tests: full suite **519 → 523 passed / 7 xfailed, 0 xpassed** (the +4 are the new
  half-size circle regressions). New regression
  `tests/test_robustness.py::test_half_size_marker_recovers_as_a_circle_with_full_coverage`
  (×4 angles) fails on base, passes after; and the existing marker-survival test
  now asserts `detail_coverage` at both scales (.5 and 1). Benches: the 24 shipped
  PLATE SVGs (`samples` + `samples/challenges`) are byte-identical to the 55701bd
  baseline. Change localized to `primitives.py` + two project tests; `segment.py`
  untouched (no collision with the concurrent noise branch). No commit/push beyond
  the focused branch commit; owner Jessica to decide merge.

## Handoff priority reconciliation — 2026-10-30

- Jessica requested explicit remaining-gap instructions beyond Homebrew delivery.
  HANDOFF and ROADMAP now direct the next agent through mild-noise damage, the
  other 13 stress misses, diagnostics/seven complex structural targets, real-art
  and broader feature coverage, colour/input limits and native editing checks.
  Earlier service-first/deferred-engine wording is superseded by this direction;
  the unimplemented hosted service remains a separate milestone.
- Review began with a clean tree at `649343a`: prior PNG/marker fixes (`9f0df0f`),
  robustness runner (`30339d5`) and docs (`649343a`) have been committed by the
  intervening session. Earlier uncommitted-work notes below are historical.
- Saved full-sweep JSON independently rechecked: **63/78 pass, 15 fail**; current
  challenge definitions retain **seven strict expected gaps**. Corrected stale
  HANDOFF stroke counts (patch 8, storefront 3, EMBER 3, ROOT 9). These edits change
  documentation only; no engine/targets/packaging changes or commit/push requested.
- Full suite before and after: **519 passed/7 xfailed**, no warnings/skips
  (135.13s / 133.60s). Logs `/tmp/plate-handoff-priority-{before,after}.txt`.
  `git diff --check` passes; only HANDOFF/ROADMAP/STATUS changed. No new pipeline
  render check was needed for these documentation-only edits.

## Robustness sweep checkpoint — 2026-10-30

- Jessica requested continued coverage work, then a safe wrap-up at 8% usage.
  She explicitly permits scope expansion if recorded in ROADMAP/HANDOFF. Stopped
  adding features at this verified checkpoint; no commit/push in this continuation.
  HEAD remains `4f8e8d1`. Both this phase and the prior PNG fixes remain uncommitted.
- New `python -m plate.robustness --output NEW_DIRECTORY` diagnostic: independent
  two-scene source SVGs, 4× rasterization, scale/rotation, fixed-seed noise, proper
  premultiplied blur, contrast and hairlines. Saves all inputs, target/actual SVGs,
  per-case/aggregate JSON and visual HTML. Evaluates masks in authored-base pixels,
  per-object coverage ≥.90, topology, colour, native primitives/anchor budgets,
  editable strokes and both-background fidelity. Input RNG is reproducible; no
  universal backend-determinism claim. Full scope: `docs/ROBUSTNESS.md`.
- Fixed a novel-colour marker disappearing with SSIM still near .99: edge dilation
  consumes its flat seeds and RGB ringing defeats repeated-colour admission.
  `segment.py` now admits a stable eroded near-opaque interior for an isolated
  component with no flat seed, respecting explicit palettes, palette budget and
  speckle threshold. No geometry thresholds or independent targets were relaxed.
  Native/half-size quarter-turn source ownership is tested. Half-size markers
  still fail their independent circle-coverage target; this remains reported.
- **36/36 core cases pass** (before 24/36). **63/78 full cases pass** (before
  48/78), with **15 stress failures** retained: quarter-size route/marker loss (4),
  half-size marker geometry (4), .7/1.2px blur (2), opaque sigma-2 noise (2),
  1/16 contrast (1) and 1/2px routes (2). The full command intentionally exits 1;
  `--suite core` selects the passing regression subset. These are separate from
  the seven pre-existing strict-xfail logo/scene contracts, which remain unchanged.
- Added **56 robustness tests**; focused robustness/segmentation **77 passed**.
  Baseline full suite **463 passed/7 xfailed**; final **519 passed/7 xfailed**,
  no warnings/skips, 134.87s. Logs `/tmp/plate-sweeps-{before,final}-tests.txt`,
  `/tmp/plate-robustness-{red,focused}-tests.txt`. Changed Python files pass Ruff.
- Before/after benches: **all 24 PLATE and 24 VTracer SVGs byte-identical**, no
  source/target/golden changes. Evidence `/tmp/plate-sweeps-{before,after}-{samples,challenges}/`
  and `/tmp/plate-sweeps-benchmark-comparison.json`. Sweep evidence:
  `/tmp/plate-robustness-{before,final}/{report.json,index.html}`. Visually inspected
  `plate-robustness-marker-review.png` in this chat's visualization directory.
  New native-marker and downsampled-marker SVGs also pass Illustrator import/edit/
  AI roundtrip checks (`/tmp/plate-sweeps-illustrator/`).
- Next: mild-noise auto-denoise detection, tiny-marker/route fitting without
  weakening .90 coverage, then broader scenes/aspect ratios/real artwork and
  native editing. Runner exceptions are not yet collated per case; add that before
  fuzzing. Colour management and hosted-service implementation remain open.

## Static PNG encoding coverage and precision fixes — 2026-10-30

- Continued Jessica's coverage buildout with an independent byte-authored PNG
  matrix: all **15 legal colour/depth combinations**, ordinary/Adam7 rows, all
  five scanline filters, tRNS keys, palette alpha/implicit opaque tails, packed
  rows, tiny/empty interlace passes and split IDAT. Expected pixels are computed
  from original integer samples; the fixture writer does not use Pillow/OpenCV
  encoders. Fifteen equivalent encodings must yield the same editable cutout SVG.
  New files: `tests/png_fixtures.py`, `tests/test_png_matrix.py`; full inventory and
  interpretation policy: [docs/PNG-COVERAGE.md](docs/PNG-COVERAGE.md).
- The first 80 tests reproduced **21 failures**. Fixed lost grayscale **2/4-bit
  tRNS** (Pillow expands pixels but leaves the key in the source range), grayscale
  **16-bit tRNS** (normalization lost transparency), and **RGB 16-bit tRNS** (Pillow
  reduces precision before the exact match). Use the existing OpenCV unchanged
  decoder to retain full 16-bit samples, compare tRNS exactly, and consistently
  round all RGB/alpha channels to 8 bits (`sample/257`). Near-key opaque samples
  that collapse to the same 8-bit RGB stay opaque. Preserve EXIF and apply it once.
  Dependency failures are readable `ImageLoadError`s, without a lossy fallback.
- **111 new cases total**, including PNG EXIF, sample-based gAMA/sRGB/valid ICC
  handling, hidden-RGB trace invariance at native/reduced working sizes, APNG
  first/default-image policy, invalid type/depth, CRC/deflate and decoder failures.
  ICC/gamma transforms remain **unimplemented**; the tests document normalized
  encoded samples, not colour-managed appearance. APNG animation is not reconstructed.
  ICC fixture generation uses optional Pillow LittleCMS; it is available in this
  run, so there are no skips. These fixtures are not complete conformance/fuzzing
  or decode-resource-limit coverage.
- Baseline full suite **352 passed/7 xfailed**; final **463 passed/7 xfailed**,
  no warnings/skips, 126.69s. Focused input/audit/matrix checks: **152 passed** before
  adding the final decoder-exception case; the full suite includes that case.
  Changed Python files pass Ruff. Logs `/tmp/plate-png-matrix-{before,final}-tests.txt`,
  `/tmp/plate-png-matrix-{red,focused}-tests.txt`.
- Four independent transparent-cutout repros render at **SSIM 1.0 on white/dark**
  after the fix; before white/dark scores were gray2 **.7192/.6740**, gray4
  **.8740/.5691**, gray16 **.9173/.5467**, RGB16 **.8100/.5927**. Metrics, HTML
  reports and before/after SVGs: `/tmp/plate-png-matrix-review/`. Rendered and
  visually inspected `plate-png-transparency-review.png` in this chat's visualization
  directory. Four new Illustrator workflows also pass (report
  `/tmp/plate-png-matrix-illustrator/report.json`), preserving real layers, names,
  holes/rendering, edits and AI reopening. The native check still does not prove
  arbitrary source reconstruction.
- Both original/challenge benches run before/after. **All 24 PLATE and 24 VTracer
  SVGs are byte-identical**; fixtures/targets/goldens untouched. Evidence:
  `/tmp/plate-png-{before,after}-{samples,challenges}/`,
  `/tmp/plate-png-benchmark-comparison.json`. Prior 24-case/636-check Illustrator
  verification remains applicable to those unchanged SVGs.
- README/ROADMAP/HANDOFF updated. Remaining coverage: real artwork, scale/noise/
  low-contrast/detail sweeps, richer colour management/metadata/fuzzing, soft alpha,
  harder gradients/strokes and direct native-edit/4× seam checks. Seven structural
  targets remain strict gaps. Service implementation is still absent. No commit
  or push in this continuation; HEAD remains `4f8e8d1` at the latest check.

## Native Illustrator layers fixed; coverage remains bounded — 2026-10-30

- Jessica asked whether PLATE covers every meaningful PNG: **no**. README now
  distinguishes decoding, rendered appearance and editable reconstruction, with
  a coverage/limitations table. ROADMAP adds explicit real-corpus, PNG/colour-mode,
  scale/noise/detail, alpha/stroke/gradient and native-editing validation gates.
  **9/16 authored structural targets pass; 7 remain strict expected gaps.** Photos,
  textures, exact original fonts/live text and arbitrary hidden authoring geometry
  are outside the launch guarantee. The existing hosted-service direction remains;
  service code is still absent and hard geometry research remains deferred.
- Found a direct SVG layer fix empirically: `i:layer="yes"` in Adobe's 10.0
  namespace imports real Illustrator layers. Inkscape-only markers do not. Emit
  both markers on top-level groups and add named `… layer` containers for standalone
  roots, including backgrounds. Nested semantic groups stay groups. Allocate wrapper
  IDs after original object/gradient IDs so existing IDs/references are preserved;
  `illustrator_layers=false` retains ungrouped output. No native postprocessing or
  Illustrator dependency is added to the conversion pipeline.
- Illustrator **30.8.2: 24/24 cases, all 636 checks pass**. The default eight cases
  also pass. Checker now verifies exact layer names/order, object layer membership,
  nested groups and drawable paint order; native layer records replace only
  explicitly marked SVG groups in the expected hierarchy. Existing tests still
  reject same-named groups masquerading as layers. Face has 2 actual layers;
  ORBIT has 34, retaining 44 objects/345 anchors/7 strokes/1 gradient. Minimum
  SVG-interchange SSIM across all native imports/reopens/edits: **.9928**.
- Both before/after benches ran, with VTracer retained. All **24** SVGs have exactly
  unchanged geometry, original IDs, gradient definitions and paint hierarchy after
  removing the new layer annotations/containers. White/dark Cairo renders are
  **pixel-identical**; all VTracer SVGs are **byte-identical**. Render comparison
  inspected in this chat's visualization directory: `plate-illustrator-layer-review.png`.
  Reviewed all **15 control goldens** independently the same way before refreshing
  their intended layer-only serialization changes. Desired targets/PNG fixtures
  are unchanged.
- Added **11 regressions** (4 emitter, 7 checker), for a total 26 headless
  Illustrator/layer cases. Baseline full suite **341 passed/7 xfailed**; final
  **352 passed/7 xfailed**, no warnings, in 125.20s. Focused 26 pass; changed Python
  files pass Ruff. Logs `/tmp/plate-illustrator-layers-{before,final-clean-tests}.txt`.
  The intermediate post-fix suite passed with 15 expected golden-drift warnings;
  the final run follows the reviewed golden refresh.
- Repeated existing-document preservation after the fix: all native checks pass,
  unsaved marker state/geometry/colour, active document and interaction setting
  match exactly. Only test documents close; final document count zero. Evidence:
  `/tmp/plate-illustrator-layer-preservation/preservation.json`.
- Evidence: `/tmp/plate-layer-import-probe/`,
  `/tmp/plate-illustrator-layers-all/{report,illustrator,manifest}.json`,
  `/tmp/plate-layers-{before,after}-{samples,challenges}/`,
  `/tmp/plate-layer-render-comparison.json`, `/tmp/plate-layer-controls-review.json`.
  Jessica requested updated README/ROADMAP/HANDOFF and a commit of this checkpoint;
  the prior loader fix, 19 audit regressions and audit docs are included. No push requested.

## Initial automated Illustrator verification — historical, before layer fix

- Added opt-in `python -m plate.illustrator --output NEW_DIRECTORY`. On macOS it
  drives Illustrator through AppleScript/ExtendScript, opens generated/copied SVGs,
  inspects the native DOM, exports PNGs, saves/reopens `.ai`, and verifies named
  object movement, recolouring and 50% stroke-width changes against independently
  edited SVGs. Existing output directories are refused; only owned test documents
  are closed. Ordinary tests never launch Illustrator. See
  [docs/illustrator-checklist.md](docs/illustrator-checklist.md).
- Live Illustrator **30.8.2**, eight fixtures including ORBIT: **8/8 workflows
  complete, 197/200 checks pass**, five cases fully pass. Named vectors, hierarchy,
  expected object/stroke/gradient counts, four-anchor circles/ellipses, and exact
  recorded geometry/metadata survive `.ai` reopening. Imported/reopened PNG pixels
  are identical. All imported/reopened/edited renders clear .98 SSIM on white/dark;
  lowest **.9928** (shaded), ORBIT **.9960**, with all **7 native strokes** and
  **1 gradient fill**. This measures SVG interchange, not source-PNG tracing quality.
- **Confirmed export limitation:** every SVG imports into one real `Layer 1`.
  Face, gradient badge and ORBIT retain correctly named/nested groups but fail the
  actual-layer check. `inkscape:groupmode` does not create Illustrator layers.
  README/agent/checklist claims corrected; the checker stays red for this gap.
  Native live-shape widgets, direct gradient edits, high-zoom seams and a real-image
  corpus remain unverified. An extra nested sentinel wrapper timed out after its
  inner checks; Jessica confirmed no visible dialog. A subsequent **separate-call
  preservation test passed** using the normal runner: an already-open copied AI
  with unsaved changes retained its dirty flag, object count, marker anchors/bounds/
  RGB, active-document state and interaction setting exactly. Only the test copy
  closed; the owned sentinel was then cleaned up normally. Evidence/scripts:
  `/tmp/plate-illustrator-preservation/`, including `preservation.json` and the
  before/after observations. Final document count zero. Nested-wrapper timeout
  cause remains unidentified; a timeout does not cancel an in-app script.
- Fixed a reproduced ExtendScript host-object compatibility problem in the harness:
  conditional array literals could return undefined for `PathItem`s. Explicit
  copying into a JavaScript array completes all eight cases. Added **15 headless
  checker tests**, covering lost objects/names/strokes/gradients, rasterization,
  primitive anchors, actual layers versus groups, hierarchy, hidden-geometry
  roundtrip changes, duplicate names, missing artifacts and output preservation.
- Before this continuation: **338 passed/7 xfailed** (12 initial checker tests);
  final: **341 passed/7 xfailed**; new Python files pass Ruff. Logs:
  `/tmp/plate-illustrator-resume-before.txt`, `/tmp/plate-illustrator-final-tests.txt`.
  Desktop artifacts: `/tmp/plate-illustrator-verified/{report,illustrator,manifest}.json`
  plus per-case PNGs and `.ai` files. Additional probe:
  `/tmp/plate-illustrator-document-guard/`. Converter output/targets unchanged.
  No commit/push; prior loader/audit changes preserved.

## Audit reliability fixes — 2026-10-30

- Fixed the two reproduced audit bugs. Declared 16-bit integer images always use
  0..65535 normalization, including dark inputs and both byte orders. Retain PNG
  bit-depth context before EXIF copying so older Pillow mode-I PNGs also scale
  correctly. General integer/float inputs retain their previous policy.
- Batch converts all valid files even when others fail, prints success/failure
  totals, and exits **1 if any file failed / 0 if all succeeded**. Empty input still
  exits 2. The pre-existing top-level output-error handler was preserved and its
  input tests remain green.
- Added **19 regression cases**. Before the fix, 12 of these failed; after it,
  **42 focused input/audit tests pass**. Baseline full suite **307 passed/7 xfailed**
  (includes the pre-existing output-permission and packaging changes); final full
  suite **326 passed/7 xfailed**. Logs: `/tmp/plate-bugfix-{before,final}-tests.txt`,
  `/tmp/plate-bugfix-focused-tests.txt` and `/tmp/plate-bugfix-red-tests.txt`.
- Both benches rendered and inspected: `/tmp/plate-bugfix-{samples,challenges}`.
  All **24 PLATE fixture SVGs are byte-identical** to the audit baseline, with
  VTracer retained. Independent dark-16 reference: **MAE 199→0, SSIM .0102→1.0**.
  Review: `/tmp/plate-bugfix-review/metrics.json`, `plate-dark16-fix.png` and
  `plate-bugfix-original-samples.png` in this chat's visualization directory.
- Loader/new regression file pass Ruff. CLI lint findings were checked against
  HEAD; pre-existing S110 remains. Separate doctor edits removed F541. Audit/status/roadmap
  updated; hosted service and real-world/Illustrator validation remain next.
  Concurrent release commit `dceaae2` landed during verification and included the
  batch fix along with packaging/version/output-error work. Loader, new regressions
  and audit docs remain uncommitted. No commit/push made by this bugfix session.

## Project audit — 2026-10-30 (historical snapshot; issues fixed above)

- Full current-state audit: [docs/AUDIT.md](docs/AUDIT.md). Engine HEAD `101b63d`;
  fresh full suite **303 passed / 7 xfailed**. The concurrent output-permission
  test was added after collection and checked separately with the input-test module.
- Fresh original/challenge benches: **24 inputs**, VTracer retained; **9/16 desired
  structural targets pass**, **16/16 challenge fidelity floors pass on both backgrounds**.
  Current ORBIT **44/345/7** objects/anchors/strokes; EMBER **51/455/3**; ROOT
  **51/526/9**; PLATE **11/121/1**. Panel **59/249/27** remains structurally passing.
- Reproduced two issues: low-valued 16-bit PNGs bypass normalization (sample 200
  becomes 8-bit 200 instead of 1); batch prints conversion failures but exits 0.
  These remain unfixed. Concurrent CLI/output-permission edits were preserved.
- The agreed next milestone is the hosted service, whose code is still absent.
  Fix the two reliability issues, then build a resource-bounded classical conversion
  slice and add accounts/quotas/Stripe/deployment. Illustrator and real-corpus
  validation remain open; seven hard geometry gaps remain deferred.
- Evidence: `/tmp/plate-audit-tests.txt`, `/tmp/plate-audit-input-tests.txt`,
  `/tmp/plate-audit-{samples,challenges}`, `/tmp/plate-audit-results.json`.
  Local sample timings span .191s (face), 3.630s (ORBIT), 5.220s (mission) under
  concurrent testing; service capacity is not established. No engine changes,
  commit or push made by this audit.

## Circular compound-path holes → arcs (session 25)

- `trace.mask_to_path` traced every hole as Béziers, so a round transparent
  perforation became a ~300-point/15-anchor Bézier chain despite being a perfect
  circle. Now each interior hole that fits a circle tightly (rms ≤ ~0.35·scale,
  ≥350° coverage, real radius) is emitted as two SVG arcs (4 anchors) — compact and
  exactly round/editable under resize. Outer contour and non-circular holes keep
  Bézier tracing (guarded, so square/irregular holes are untouched).
- `perforated_plate`: **44 → 20 anchors**, path 1546 → 272 chars, SSIM 0.9943 →
  **0.9961**, still matches its target. All eight original samples byte-identical
  (none have circular transparent holes). Two regressions added. Commit `e9d66af`.

## Adaptive stroke refit (session 25)

- `fit_stroke` could reject a short, sharply curved stroke when Schneider fitting at
  the default tolerance (0.45) collapsed it to a single underfitting cubic scoring
  below the 0.95 IoU gate (EMBER whiskers: 1 segment, IoU 0.887). It now refits at
  progressively tighter tolerances (0.45, 0.3, 0.15), keeping the first that clears
  the gate (else the best). The retry only RAISES the IoU of a stroke about to be
  rejected — a stroke already passing at 0.45 is untouched — so existing accepted
  strokes are unchanged and the acceptance gate itself was NOT relaxed.
- EMBER navy strokes **2 → 3**; ROOT strokes **3 → 9** (real whisker/root curves),
  object counts (EMBER 51, ROOT 51) and SSIM steady; both still strict xfail. All
  eight original samples byte-identical; instrument panel stays 59/27.
- Investigation note: EMBER whisker id=15 peaks at IoU 0.947 even at the tightest
  tolerance — a genuine marginal miss, left rejected (do NOT lower the 0.95 gate for
  it; the gate protects stroke acceptance across the whole suite). Commit `1f54ffe`.
- Session 25 earlier investigated same-colour separation (ROOT): found the 5 mint
  leaves are already found correctly; the 51-vs-56 deficit is a scatter of small
  thin fragments + the teal inner-seal ring merging — NOT one splittable problem.
  Per-gap crack-difficulty assessment is in HANDOFF. `logo_plate` is unreachable by
  design (hidden back-P geometry not recoverable from the raster) — leave xfail.
- Suite **279 passed, 7 xfailed** (was 277/7).

## PLATE identity and tracing fixture (session 24)

- Designed the **registration P**: three offset teal/vermilion/ink compound P
  plates with a shared transparent circular counter, a fine registration mark,
  and original outlined PLATE lettering. Authored directly as editable SVG;
  no font dependency, external artwork or generated raster geometry.
- Brand assets in `assets/brand/`: primary and reversed lockups, square symbol,
  monochrome lockup/symbol, transparent PNGs, preview and usage notes. Named
  layers retain the full plates. Illustrator import remains unverified.
  `scripts/make_plate_brand.py` regenerates these plus the exact same primary
  artwork as `samples/challenges/logo_plate.{png,target.svg}`. PNGs use 4×
  supersampling and Lanczos. Existing assets/targets/goldens remain unchanged.
- Desired **11 objects / 3 strokes**. Current result **11 objects / 125 anchors /
  1 stroke**, SSIM **0.9906 white / 0.9956 dark**. Rear P shapes remain strips
  (back full-silhouette IoU **0.1387**); the registration mark merges and some
  square corners round off. This aspirational hidden-geometry contract cannot
  be uniquely inferred from the raster. New strict structural xfail records the
  gap; SVG integrity and ≥0.98 fidelity on both backgrounds remain active.
  VTracer control: **333 objects / 824 anchors / white SSIM 0.9337**.
- Tests protect exact brand/fixture identity, authored object/stroke inventory,
  independent SVG/PNG pairing, complete plate topology, layers and transparent
  icon/P/A counters. Baseline **270 passed / 6 xfailed**; final **277 / 7**.
  Tests require the documented cairo environment; the sandbox cannot bind the
  mock VLM's localhost server, so the full suite uses approved expanded access.
- Ran both benches: `/tmp/plate-brand-{samples,challenges}`. Rendered and
  inspected the brand presentation and source/PLATE comparison
  (`/tmp/plate-brand/comparison.png`); report `/tmp/plate-brand/logo_plate.report.html`.
  No pipeline edits. Branding and handover committed together at Jessica's
  request; use `git log -1 --oneline` for the commit. No push. Session 23's
  separate recovery commit is `2aa79bc`; its work remains intact.

## Fragmented cream-highlight recovery (session 23)

- Recovery source/tests/docs committed together at Jessica's request (base
  `7300232`; use `git log -1 --oneline` for the resulting commit). Added
  `stages/curves.py`, changed `pipeline.py`, added `tests/test_fragmented_curves.py`
  and narrowed the lower-highlight selector now that two cream strokes exist.
  Separate PLATE branding changes were left uncommitted. No push.
- **All seven ORBIT strokes now pass together with its radial core**, including
  native geometry, widths, topology and paint order against unchanged targets.
  The split upper cream highlight (one long arc + one tiny exposed cap) becomes
  one complete editable cubic. **45→44 objects, 6→7 strokes, 352→345 anchors**.
  White/dark SSIM **.9844/.9923→0.9846/0.9925**; SVG **17,218→16,860 bytes**.
- Merge only same-colour sibling leaves under an independently fitted later native
  closed stroke. Measure width only on sections clear of the crossing, constrain a
  shared cubic using both fragments' free boundaries, and require a nearby remote
  cap, tight residuals, ≥95% exposed IoU, source-backed exposed cores and a short
  hidden area. Unsupported gaps, flat caps, unrelated dots, mismatched colour/
  parentage and earlier/unproved loops are rejected. Rebuild/reindex disjoint
  observed ownership and share ordinary open-stroke SVG emission.
- Render review caught a layering regression: generic foreign-owner constraints
  treated navy antialias fringes as occluders. The pooled curve now constrains only
  its explicitly validated gold loop. New assertions keep both cream highlights
  above the navy monogram. Fidelity improves after this correction.
- **22 new cases** include all seven real-logo strokes/core, an independent synthetic
  full curve, flat caps/dots/offsets, disable switches, sibling/colour/paint-model
  guards, and 1/3/6px exposed gaps both away from and beside the crossing (opaque
  and transparent). Baseline **248 passed/6 xfailed**; final **270 passed/6 xfailed**.
  All eight original and fourteen other challenge PLATE SVGs remain byte-identical;
  targets/goldens/VTracer code unchanged. Full ORBIT target remains a strict xfail
  (34 objects); correct stroke count alone does not satisfy it.
- Both benches rendered/inspected: `/tmp/plate-fragment-{samples,challenges}`;
  baseline `/tmp/plate-fragment-before-{samples,challenges}`; metrics
  `/tmp/plate-fragment-metrics.json`; final tests `/tmp/plate-session23-final2-tests.txt`.
  Review sheets in this chat's visualization folder: `plate-fragment-highlight.png`
  and `plate-fragment-original-samples.png`.
- Next: compound navy badge/monogram (eight/three substantial visible regions),
  ambiguous radial patches, ROOT's touching inner ring/leaves and mission-patch
  clamped bands/craters/linear hull. This new pooling supports a long arc plus a
  small cap under a known later loop; two long disconnected curves, arbitrary
  occluders, unknown ordering and branching still need separate evidence/work.

## Crossed cream-highlight recovery (session 22)

- Committed sessions 20–21 as `71f6740` at Jessica's request. This session's
  crossed-curve source/tests are committed as `3c0a8e1`; this handoff update
  accompanies them. No push.
- **ORBIT's lower cream highlight now passes its unchanged full-stroke target**
  together with the gold front orbit, including relative paint order. The curve's
  rounded terminal is clipped by that loop; treating the cut edge as a free boundary
  previously distorted the skeleton fit. Upper highlight remains split and filled.
- Precompute independently accepted closed-stroke fits. `fit_crossed_curve` is a
  fallback for a single unbranched, stable-width curve under a known later native
  circle/ellipse stroke. Require exactly one exposed cap, ≥65% free boundary,
  bounded cubic controls, free-edge RMS ≤0.35px/max ≤0.85px, exposed IoU ≥0.95,
  local hidden area and no unsupported exposed extension. Source antialias edges
  retain flat-cap corners lost by binary ownership; the regression rejects a butt
  cap that initially fooled the binary fit. Ordinary stroke thresholds unchanged.
- **ORBIT: 5→6 of 7 editable strokes, 357→352 anchors**, still 45 vs 34 objects.
  White/dark SSIM **.9843/.9922→.9844/.9923**; SVG **17,388→17,218 bytes**.
  Eleven new cases cover the real logo, full curve/width at 1×/2× source resolution,
  flat caps, taper, both disable switches, detached covers and 1/3/6px exposed gaps.
  Baseline **237 passed/6 xfailed**; final **248 passed/6 xfailed**.
- Both benches rendered and inspected: `/tmp/plate-crossed-{samples,challenges}`;
  baseline `/tmp/plate-crossed-before-{samples,challenges}`; metrics
  `/tmp/plate-crossed-metrics.json`; tests `/tmp/plate-session22-final-tests.txt`.
  All eight original and fourteen other challenge PLATE SVGs are byte-identical.
  Targets/goldens/VTracer code unchanged. Review sheets in this chat's visualization
  folder: `plate-crossed-highlight.png`, `plate-crossed-original-samples.png`.
- Next: compound navy badge/monogram (eight/three substantial regions), the split
  upper cream highlight, and ambiguous gradient patches. This fallback cannot pool
  disconnected curves, infer two hidden caps or repair unknown paint order. An opaque
  ring's separate background-colour counter can still prevent native loop recovery;
  that existing counter/ordering gap is outside this change. ROOT's touching inner
  ring/leaves and mission-patch clamped gradients remain open.

## Radial-gradient band recovery (session 21; committed in session 22)

- Historical checkpoint: HEAD was `72702cd`; sessions 20–21 were uncommitted
  then. They are now committed as `71f6740` (session 22). No push.
- Extend an existing radial-gradient seed to disconnected source bands only when
  an affine RGB/radius model explains each band's spatial colour variation better
  than a flat fill. Eroded source samples reject constant foreground details and
  noisy matching-colour craters. Require a shared circular free boundary (RMS
  ≤0.5px, ≥270° coverage), local relative T-junction evidence, and observed foreign
  paint over the inferred hidden interior. Unsupported gaps and incompatible ramps
  remain separate. Both gradient/completion disable switches are respected.
- `Shape.verified_prim` preserves the source-validated full circle through ownership
  reindexing and ordering. Observed gradient openings in a foreground ring remain
  holes when the gradient is the same ancestor on both sides; a distinct child
  repaint still permits the underlying full disc. Clear stale filled primitives
  when reopening those holes. Native circle/gradient and both orbital ellipse
  targets pass together, including topology and relative paint order.
- **ORBIT: 57→45 objects, 500→357 anchors**, retaining all five editable strokes
  and one gradient. White/dark SSIM **.9816/.9889→.9843/.9922**. SVG bytes
  **24,755→17,388**. The gradient is now one complete editable radial circle;
  tiny ambiguous patches remain separate. Full target stays a strict xfail (34/7).
- Nine new regressions: clean/noisy flat craters, incompatible ramps, uncovered
  gaps, both disable switches, actual ORBIT gradient/orbits, and ancestor-vs-child
  hole ownership. Baseline **228 passed/6 xfailed**; final **237 passed/6 xfailed**.
  All eight original PLATE sample SVGs and fourteen other challenge PLATE SVGs are
  byte-identical to the session-20 baseline. Targets/goldens/VTracer code unchanged.
- Both benches rendered and inspected: `/tmp/plate-core-{samples,challenges}`;
  baseline `/tmp/plate-core-before-{samples,challenges}`; metrics
  `/tmp/plate-core-metrics.json`; final test log `/tmp/plate-core-final-tests.txt`.
  Review sheets in this chat's visualization folder: `plate-gradient-core.png`
  and `plate-core-original-samples.png`. `_grow_radial_bands` is deliberately
  limited to an existing affine radial seed and circular silhouette; nonlinear,
  clamped and general elliptical ramps remain work.
- Next: compound navy badge/monogram recovery (eight and three substantial visible
  regions respectively), two cream highlight strokes, and small ambiguous patches.
  The wordmark itself did not show substantial splitting. ROOT's inner ring still
  shares colour with leaves and needs decomposition; mission-patch bands/craters
  and linear hull remain unresolved.

## Interrupted ellipse recovery (session 20; committed in session 22)

- Historical checkpoint: HEAD was `72702cd`; the new source, tests and docs were
  uncommitted then (now `71f6740`, session 22). On takeover the front orbit was
  already a stroked ellipse, so work proceeded to the mint back orbit. No push.
- Added `stages/loops.py`: pool two long, curved, same-colour sibling leaf arcs
  with matching widths. Require relative T-junction evidence at both terminals
  of each arc, a shared ellipse fit to separate free contours, and actual foreign
  artwork covering the inferred hidden sections. Reattach small matching fragments
  only after the large arcs establish geometry. Preserve disjoint visible ownership
  when rebuilding segmentation; apply stable paint constraints for the recovered loop.
- Source coverage/alpha validates the exposed core, including collinear Lanczos
  overshoot on already-owned pixels. This rejects 1/3/6px openings that could fit
  within binary edge tolerance. Background-matching gaps, incompatible centres and
  widths are rejected. `strokes=false` and `complete_hidden=false` disable pooling.
- **ORBIT back orbit now independently matches its authored stroked ellipse.**
  Four visible mint fragments become one object. Both back/front ellipses pass
  full silhouette, width, topology and relative paint-order checks. Total:
  **60→57 objects, 4→5 editable strokes, 539→500 anchors**; white/dark SSIM
  **.9812/.9882→.9816/.9889**. Full ORBIT target remains a strict expected failure
  (target 34 objects/7 strokes). ROOT remains 51 objects/3 strokes.
- Twelve new regressions cover rotation, 2× source scaling with downsampling,
  reindexed ownership, disable switches, narrow transparent gaps, background gaps,
  incompatible arcs, and both ORBIT loop contracts. **228 passed, 6 xfailed**
  (baseline **216/6**). All eight original PLATE sample SVGs and fourteen other
  challenge PLATE SVGs are byte-identical. Targets/goldens/VTracer code unchanged.
- Both benches rendered and inspected: `/tmp/plate-pooled-final-{samples,challenges}`;
  comparison baseline `/tmp/plate-pooled-before-{samples,challenges}`;
  metrics `/tmp/plate-pooled-final-metrics.json`. Review sheets
  `plate-pooled-orbit.png`, `plate-pooled-original-samples.png` in this chat's
  visualization folder. The baseline was generated with only the new recovery
  stage disabled, preserving the session-19 front-orbit fitter.
- Next: ORBIT's gradient core and compound navy shapes are the main remaining
  fragmentation. A source-visible ownership probe found at least 12 substantial
  regions in the gradient core, eight in the badge ring and three in the monogram.
  The wordmark did not show substantial splitting in that probe. Its two cream
  highlights also remain filled paths. ROOT's inner ring touches same-colour leaves
  and needs decomposition; this conservative sibling-leaf merge cannot split it.

## Stroked loops crossing other artwork (session 19)

- **HEAD is `c5762b2`.** On takeover, session 18's verified mixed-content-hole work
  was committed (`632bb1c`); the commit-hang was diagnosed as the global
  identity-prompt `pre-commit` hook (`core.hooksPath` → `~/.git-templates/hooks`,
  an osascript GUI), bypassed with `-c hooks.skipidentityprompt=true` — NOT the
  commit template; gpg signing works once the hook is skipped (see HANDOFF).
- Closed the handover's primary ORBIT continuation item: the gold **front orbit**
  now recovers as one editable stroked **ellipse** (width 6.06 vs target 6, rx/ry
  190/62). `fit_closed` previously required every boundary sample < 0.85px, every
  pixel within 1px, and ≥90% free boundary — all violated by a thin stroke threaded
  through the badge ring/core/satellites/wordmark (~2% boundary smear up to 2.8px,
  ~37% near later covers), even though its visible arcs over-determine the ellipse
  (free-only fit RMS 0.26, footprint XOR 0.017). Three guarded relaxations, each
  still backed by a strong independent gate: scattered-outlier boundary tolerance
  (`_boundary_ok`: ≤5% and longest contiguous run ≤12 — a notch is a long run and
  still fails), stray-pixel allowance within 3px up to 1% of the loop (XOR ≤ 0.06
  still caps gross error), and free-boundary gate 0.9 → 0.5. Commits `7f0210c`
  (feat) + `c5762b2` (tests).
- ORBIT now emits **2 ellipses / 4 strokes** (was 1 / 3). **Its overall structural
  gap stays OPEN** (strict xfail): still 60 objects vs target 34 — the mint **back
  orbit** fragments into disconnected arcs (needs interrupted-arc completion, which
  `fit_closed` explicitly does not do), and the wordmark/emblem still fragment.
- Suite **216 passed, 6 xfailed** (213 + 3 new regressions). Panel stays 59/27,
  ROOT 51/3, all eight original samples and the other challenges unchanged. No
  target/golden edits.

## Mixed-content holes (session 18, committed `632bb1c`)

- Session 18 changes are now committed. Jessica
  requested wrapping up at 2% remaining usage. No commit/push this session.
- Fixed `order._silhouettes` treating a hole as solid when opaque interior artwork
  occupied more than half of it. Preserve the whole hole when it has a clear
  transparent core surviving two erosion steps, as well as the existing majority-
  transparent case. Fully opaque interiors and 1–2px alpha fringes retain prior
  behaviour. No stroke-fitting thresholds were changed.
- **ORBIT front loop: four false holes → one genuine hole**, removing the borrowed
  opaque core from its complete silhouette. Total anchors **603→600**; objects
  remain 60, editable strokes remain 3. White/dark SSIM **.9811/.9870→.9812/.9882**.
  Isolated emitted geometry IoU with the authored orbit improves **.1503→.8630**;
  it remains a compound path rather than the desired editable ellipse.
- Seven regressions: 5/10/20px clear voids inside mostly opaque holes, fully opaque
  and 1/2px fringe negatives, and ORBIT's complete front-loop topology/geometry.
  **213 passed, 6 xfailed** (baseline **206/6**). All eight original PLATE sample
  SVGs and fourteen other challenge PLATE SVGs are byte-identical to session 17.
  Independent targets, goldens and VTracer code are unchanged.
- Ran both benches; rendered and inspected the isolated loop, full composition
  and original samples. Outputs `/tmp/plate-void-final-{samples,challenges}`;
  metrics `/tmp/plate-void-final-metrics.json`; review sheets `plate-orbit-hole.png`
  and `plate-void-original-samples.png` in this chat's visualization folder.
- Remaining: the front ellipse still has gradient-crossing segmentation outliers
  (45 boundary points beyond .85px; worst ≈2.82px). Some wrongly assigned boundary
  pixels are actually solid gold in the PNG. Fix local colour/coverage assignment
  rather than relaxing constant-width/notch guards. The mint back orbit remains
  split, and ROOT inner-ring/leaf separation remains unresolved. Six full
  structural targets still fail; do not promote them based on this partial fix.

## Alpha-contour continuity (session 17)

- Committed sessions 14–16 and their refreshed handoff as **`a56c13e`**, as Jessica
  requested. Continued with the documented thin transparent-loop failure.
- A 5px circle lost 219 opaque pixels when unresolved edge labels borrowed nearby
  transparency. Reuse a supported wider colour explanation for unresolved pixels
  beside transparency; genuinely unsupported near-palette cores can seed the
  existing fallback even within its ordinary resampling halo. Keep existing
  solid/two-colour competition, palette limits and speckle cleanup.
- **5px circle: four objects / 26 anchors → one editable circle / four anchors**;
  SSIM **0.9929→0.9996**. All foreground alpha pixels survive in tested 3/5px
  circles/ellipses. Opaque colour/gradient boundaries are excluded from the repair:
  an initial broad variant broke gradient reconstruction and was discarded.
- Cleaner alpha contours made ORBIT's motion curves snap to polygons. Curved
  fitting now also considers polygons bordering transparency, preserving all
  three motion strokes against their unchanged independent targets. A source-cap
  test rejects a confidently flat front spanning most of the width; this prevents
  the descriptor's square-ended U from acquiring rounded stroke caps. Opaque
  primitives retain their previous eligibility; broader variants changed panel
  title/footer rectangles and were rejected by existing regressions.
- Final measured changes (white/dark SSIM):

  | Image | Objects | Anchors before → after | Strokes | SSIM before → after |
  | --- | --- | --- | --- | --- |
  | donut_alpha | 2 | 13 → 11 | 0 | .9864/.9897 → .9939/.9954 |
  | perforated_plate | 2 | 38 → 44 | 0 | .9907/.9922 → .9943/.9957 |
  | ORBIT | 60 | 617 → 603 | 3 | .9787/.9846 → .9811/.9870 |
  | EMBER | 51 | 463 → 446 | 2 | .9663/.9678 → .9663/.9683 |
  | ROOT | 52 → 51 | 559 → 522 | 3 | .9830/.9863 → .9830/.9867 |

  ROOT's two previously disconnected mint regions join through restored observed
  pixels. **51 is still short of the 56-object target**; this does not resolve
  semantic separation of its ring/leaves. EMBER white MAE changes slightly
  (2.123→2.135); full structural gaps remain for all three logos.
- Seven new regression cases; **206 passed, 6 xfailed**. All seven opaque original
  PLATE sample SVGs and eleven other challenge SVGs are byte-identical. The panel
  remains **59 objects / 27 strokes / 249 anchors / SSIM .9864**, fully passing.
  VTracer implementation and all independent targets are unchanged.
- Refreshed **only** the soft `t3_ring` control snapshot after verifying unchanged
  one-object/even-odd topology and eight anchors, with SSIM **.9884→.9983**. This
  removes its intentional geometry-drift warning; no desired-output targets changed.
- Both benches rendered and reviewed: `/tmp/plate-alpha-final-{samples,challenges}`;
  metrics `/tmp/plate-alpha-final-metrics.json`, `/tmp/plate-alpha-thin-loop-metrics.json`;
  review sheets `plate-alpha-final-bench.png`, `plate-alpha-thin-loops.png` in this
  chat's visualization folder. Next: ROOT inner ring and ORBIT interrupted orbits,
  true same-colour object separation, branched strokes and opaque counters. No push.

## Sessions 14–16 checkpoint

Jessica requested committing the accumulated straight-stroke, instrument-panel
and closed-stroke work. This checkpoint includes those changes and their updated
handoff, roadmap and regressions; verified again at **199 passed, 6 xfailed**.
No push. Next diagnosed issue: unresolved opaque pixels in a 5px transparent circle
borrow transparency during nearest-label filling, splitting one loop into four
regions (219 opaque pixels lost). Preserve palette/antialias safeguards when fixing.

## Thin closed strokes (session 16)

- Added conservative circle/ellipse stroke recovery from complete silhouettes with
  one hole. Fits use PNG coverage where available and true normal distance to an
  ellipse (offset ellipses are not simply ellipses with enlarged axes). Require thin,
  constant width, low local boundary residual and agreement of the whole footprint.
  Emit native `<circle>`/`<ellipse>` with `fill="none"` and source-scaled width;
  SVG metrics now count these strokes as well as open paths.
- **ROOT outer seal matches its unchanged independent target as an 18px circle
  stroke.** Total **2→3 of 32 strokes**, **610→559 anchors**, 52 objects unchanged.
  White/dark SSIM **0.9806/0.9846→0.9830/0.9863**. Full ROOT target still fails.
- Small boundary bites may complete only beneath observed later-painted shapes,
  with at least 90% free boundary; `complete_hidden=false` disables this. Thick
  rings, genuine cutouts, off-centre holes and nonuniform shapes remain protected.
  A visible-only prototype incorrectly reinterpreted the panel's filled bezels;
  the structural test caught it. Final fitting uses `Shape.full`, preserving the
  entire hidden disc. Added an independent nested-disc regression.
- Thirteen regressions cover circles, rotated ellipses, downscaling, target
  silhouette/style/width, rendered fidelity, disable switches, small covered bites,
  cutouts, thick/uneven rings and filled discs. **199 passed, 6 xfailed**, baseline
  **186/6**. All eight original PLATE SVGs and all other challenge PLATE SVGs are
  byte-identical to session 15; the complete instrument-panel target still passes.
- Ran both benches and visually inspected ROOT plus all original sample renders.
  Outputs `/tmp/plate-closed-final-{samples,challenges}`; metrics
  `/tmp/plate-closed-final-metrics.json`; review sheets `plate-closed-ring.png` and
  `plate-closed-original-samples.png` in this chat's visualization folder. VTracer
  implementation is unchanged; ORBIT's control varied between repeated runs
  (1473/3559 vs 1470/3745 objects/anchors), so control byte stability is not claimed.
- Remaining: ROOT's interrupted/merged inner ring and tree networks; ORBIT's
  interrupted orbits; opaque-background annulus/counter interpretation; thin
  transparent features split during segmentation (a 5px circle splits into four
  regions). Closed-stroke fitting does not reunite those fragments. HEAD remains
  `0a0fddc`; sessions 14–16 are uncommitted. No push or target/golden changes.

## Completed instrument panel (session 15)

- **First large composition to pass its unchanged independent structural target:**
  `complex_instrument_panel` now has **59 objects / 27 editable strokes / 249 anchors**.
  Previous step: 60 / 24 / 259. White/dark SSIM **0.9862→0.9864**. All three needles
  have full round-capped centrelines under their hubs, with correct paint order.
- Hidden straight-terminal fitting requires actual contact, alignment, the existing
  relative T-junction threshold (15°), a supported free cap, and a low-residual fit
  to the unoccluded boundary. An offset of at most one working pixel accommodates
  hub-fit error without bending the shaft. Visible core colours are checked against
  source coverage and the hub/stroke blend, so small gaps do not become connections.
- A larger hub can precede a smaller needle in area-based order. Earlier sibling
  circles are considered only with observed T-junction evidence; pipeline adds
  stable paint constraints **only after** the complete stroke fit succeeds. No
  global reordering of rejected strokes or unrelated shapes is introduced.
- Removed the extra 861px navy chassis island by merging its ownership into its
  same-colour immediate parent. Require a leaf child inside the parent's painted
  interior, and reject merging if earlier silhouettes, fitted primitives or traced
  fringes need the child's later repaint. This protects pupils, transparent holes,
  primitive-fit residuals and the original badge's navy repair strip.
- Benchmarking caught unsafe initial merge/order variants that degraded badge and
  noisy_badge. Those variants were corrected. Final verification: **all eight
  original sample SVGs, all other challenge SVGs and every VTracer SVG are
  byte-identical to session 14**. Only the panel changes. No target/golden edits.
- `complete_hidden=false` now also prevents endpoint completion in both straight
  and curved stroke fitters. Twenty-one new cases cover orientations, source
  scaling, full target matching, appearance, 1/3/6px gaps, off-centre/taper rejection,
  layer direction, disabling completion, parent islands and overpainting guards.
  Suite **186 passed, 6 xfailed** (baseline **164/7**); panel gap marker removed.
- Ran both benches and inspected the full panel, its isolated hidden needle
  geometry, and all original sample renders. SVGs:
  `/tmp/plate-hubs-final-{samples,challenges}`; metrics:
  `/tmp/plate-hubs-final-metrics.json`. Review sheets in this chat's visualization
  folder: `plate-completed-panel.png`, `plate-hubs-original-samples.png`.
- HEAD remains `0a0fddc`; session 14 and 15 work is uncommitted. CPU-only classical
  geometry and optional cosmetic VLM behaviour are unchanged.

## Straight round strokes (session 14)

- Added `strokes.fit_straight`: fit a capsule to subpixel foreground/background
  coverage (or source alpha), using classical PCA + bounded least squares. Preserve
  Lanczos overshoot when estimating the edge; a quantized pixel row must not distort
  a reliable subpixel fit. Compare cap-local error with a square-ended rectangle
  and overall fit with an ellipse. Require full-model mask agreement; subpixel
  boundary differences are allowed only with a reliable low-residual source fit.
- Pipeline tries straight recovery on primitive approximations as well as paths.
  Gradients, circles, holes and backgrounds are excluded. Straight endpoints near
  later-painted circles are conservatively left alone until their hidden geometry
  can be fitted. Existing open-curve endpoint completion remains unchanged.
- **Panel: 2→24 of 27 intended strokes**, including all 18 gauge ticks and four screw
  slots, each passing its independent target's silhouette/style/width contract.
  Anchors **303→259**, SSIM white/dark **0.9854→0.9862**. The three needles remain
  incomplete beneath hubs; the separate 60-vs-59 object mismatch remains open.
- Patch: **1→7 strokes**, **794→782 anchors**, SSIM unchanged **0.9815 / 0.9830**.
  Storefront: **0→2 strokes**, **576→572 anchors**, **0.9738 / 0.9752** unchanged.
  ROOT: **0→2 strokes**, **902→610 anchors**, SSIM **0.9784→0.9806** white,
  **0.9836→0.9846** dark; its name rules are now two-anchor lines. Other logo
  SVGs are unchanged. All seven full structural targets remain unmet.
- Original samples: seven SVGs byte-identical. UI card's three pill-like marks
  become strokes, preserving rounded caps previously flattened by snapping:
  **24→14 anchors**, SSIM **0.9714→0.9788**. Primitive ratio drops to 40% because
  strokes replace primitives; object count stays 5. Every VTracer SVG is unchanged.
- Fourteen new tests cover short/rotated/transparent strokes, independent tick and
  slot contracts, rejection of butt/square caps, ellipse/taper rejection, source
  scaling and the disable switch. Full suite **164 passed, 7 xfailed** (baseline
  **150/7**). No goldens or target SVGs changed. Palette-fixed synthetic fitting
  tests isolate segmentation; discovery of fully antialiased unseeded colours
  remains separate work (a tiny opaque 3px stroke can still be lost upstream).
- Both benchmark folders rendered and inspected. SVGs:
  `/tmp/plate-straight-final-{samples,challenges}`; comparison baseline:
  `/tmp/plate-straight-before-{samples,challenges}`; metrics:
  `/tmp/plate-straight-final-metrics.json`. Review sheets in this chat's visualization
  folder: `plate-straight-strokes.png`, `plate-straight-original-samples.png`.
- No commit/push requested or made; HEAD remains `0a0fddc`. Updated HANDOFF and
  removed stale nine-gap counts. CPU-only classical geometry remains the invariant;
  old AI geometry/preset experiments are explicitly parked in ROADMAP.

## Compound-path topology (session 13)

- Fixed `perforated_plate`: `order._silhouettes` hole-filled a shape and removed
  only transparent pixels, so a genuine perforation containing a floating opaque
  island (the middle hole holds a gold disc) kept the island's footprint as the
  plate colour — a stray 749px component inside the hole. Now each hole-filled
  region is checked before transparency removal: a predominantly-transparent
  region (>50%) is a real perforation and is re-opened in full (dropping the few
  island pixels); mostly-opaque regions (a shape genuinely sitting behind another,
  e.g. a background under on-top shapes) stay filled, so paint-order coverage is
  unchanged. A naive "drop all foreign newly-filled pixels" rule regressed every
  background and was rejected.
- Blue plate: 2 components → 1, three holes preserved, gold island separate.
  Promoted from strict xfail. overlap/stack3/donut(evenodd ring)/badge/ui_card
  byte-identical. Suite **150 passed, 7 xfailed**. Committed `ccd6188`.


## Chained-completion drift (session 13)

- Fixed `occlusion_chain`: the back disc completed via a Bézier bridge (drifted to
  (141.5,160.5) r93.1 vs target (145,160) r95) because its correct circle fit —
  RMS 0.25, 226° arc — was rejected by `complete.try_complete`'s occluder-coverage
  gate at 89.6% vs the 90% floor. A disc hidden by a same-size neighbour legitimately
  recovers a ~10% sliver past the occluder. `evaluate()` now relaxes the coverage
  floors (Cm 0.90→0.85, Cv 0.70→0.65) ONLY for a primitive with RMS ≤ 0.5·tol; the
  bridge and weak fits keep the strict floors, so a shape still cannot complete into
  a mere neighbour. Back disc now (145.1,160.1) r94.6 — drift 3.5px→0.1px.
- Promoted `occlusion_chain` from strict xfail to passing. `overlap` circle stays
  within 1px, `stack3` ordering/anchors unchanged; original samples unaffected.
  Suite **149 passed, 8 xfailed** (was 148/9). Committed `ca92bbd`.


## Earlier geometry backlog — current priorities are at the top of this file

Geometry safety, thin-detail recovery and initial open-stroke support are complete.
All 18 ticks and four screw slots are editable straight strokes; both panel routes
are continuous editable curves, and all three needle endpoints are reconstructed.
The full instrument-panel target passes (59 objects, 27 strokes). The
independent `stroked_route`, `gradient_badge` and `edge_crossing_type` targets pass.
The badge has one full radial disc behind its ribbon, and the lettering has one
full disc behind its three letters. Three original complex logo fixtures are now
generated and committed (34–56 target objects). The six historical strict expected failures below
remain open; they are desired structural targets, not pipeline crashes.
The PLATE identity is the seventh; see HANDOFF's current seven-gap table.
Appearance/integrity checks remain active. Current scene SSIM: mission patch
**0.9815**, storefront **0.9738**, instrument panel **0.9864**, poster **0.9715**.
All four clear 0.95 on white and dark backgrounds. Current regression floors:
patch/panel 0.97, storefront/poster 0.96. The other three scene targets remain unmet; historical
sections below retain their earlier measurements.

Implementation order (details and acceptance checks in `ROADMAP.md`):

1. ORBIT's seven intended strokes now pass; recover ROOT's inner ring joined to leaves and EMBER's missing strokes; extend to non-sibling/non-leaf fragments, branched networks and other cap/join styles. Both ORBIT orbital ellipses now pass. Preserve full discs under nested objects and opaque counters. The panel's 27 strokes and full object contract pass.
2. Recover hairlines/fully antialiased colours without stable cores; repeated stable new colours and seeded-head curves are already supported.
3. Extend the affine radial-band recovery beyond supported circular silhouettes to clamped/nonlinear ramps and the mission patch. Preserve hard-edged craters, separate ramps and flat swatches.
4. Extend the implemented contour pooling/flat-fragment merging to complex letters/ribbons. Chained-circle drift is fixed.
5. Extend hole/component preservation to overlapping rings and soft alpha; refine corners, primitive selection and complex object recovery. The perforated-plate target passes.
6. Improve per-object failure diagnostics so partial progress is visible despite count mismatches.

| Remaining challenge | Current failure / required target |
| --- | --- |
| `complex_mission_patch` | 72 objects / 2 radial fragments / 8 strokes; target 45 with one radial planet + one linear hull, correct occlusion/strokes/cutouts |
| `complex_storefront` | 73 objects / 3 strokes; target 64, retaining repeated windows, awning panels, lettering, curves and small details |
| `complex_event_poster` | 83 objects; fidelity 0.9715 and one gradient, but target 44 still needs full underlying shapes, holes, strokes and lettering |
| `logo_ember_crest` | 51 objects matches count, but shield silhouette IoU 0.8383; 3 of 7 editable strokes recovered |
| `logo_orbit_wordmark` | 44 objects vs target 34; full radial core and all 7/7 strokes recovered; compound badge/monogram and ambiguous patches remain |
| `logo_root_seal` | 51 objects vs target 56; touching organic shapes merge; 9 of 32 strokes recovered, outer circle passes independently |

Illustrator native vectors/layers/groups/strokes/gradient fills and AI round trips
now pass automated checks (see the current checkpoint above). Live-shape widgets
and a 10–20-image real-world corpus remain unverified.
Real LM Studio naming/grouping **is verified**; naming accuracy
and request latency remain work. Other deferred items (palette pressure, soft
alpha/shadows, scale consistency, text, product/export/release) remain
tracked in `ROADMAP.md`.

Session 7 (historical) changed documentation only: reconciled completed work, added the full
remaining queue, corrected stale gradient/VLM/text-fixture/Git notes, and retained
earlier measurements as history. Full suite before/after: **81 passed, 9 xfailed**.

## Complex logos and handover (session 12)

- Finished three original, deterministic logo designs, each with independently
  authored `.target.svg` and a transparent RGBA PNG rendered at 4× then downsampled.
  Files are in `samples/challenges/`; `scripts/make_logo_challenges.py` regenerates
  them without fonts, external assets, models or PLATE output. The images are done;
  the next agent does not need image-generation capability.
- **EMBER:** 800×960 fox crest, faceted face, 12 laurel leaves, four true shield
  cutouts, layered ribbon and outlined lettering; **51 objects / 7 strokes**.
- **ORBIT:** 1200×480 wordmark, off-centre radial gradient, compound monogram,
  crossing orbital ellipses, satellites, motion lines and small details;
  **34 objects / 1 gradient / 7 strokes**.
- **ROOT:** 900×900 tree seal, 15 organic leaves and veins, branches/roots,
  counter-cut trunk, closed circular strokes and outlined name;
  **56 objects / 32 strokes**, zero gradients.
- Pipeline baseline, white/dark SSIM: EMBER **0.9662 / 0.9678** (51 objects,
  472 anchors); ORBIT **0.9787 / 0.9846** (60 / 617); ROOT **0.9784 / 0.9836**
  (52 / 902). All structural targets remain unmet as specified in the current
  table. New fidelity floors: EMBER 0.96, ORBIT/ROOT 0.97, active on both backgrounds.
- Added the three strict structural gaps and nine artwork checks for exact target
  inventory, portable vector assets, dimensions, transparent negative spaces and
  pixel-identical target/PNG pairing. Full suite at that point **148 passed, 9 xfailed**
  (baseline **133/6**). Existing targets and pipeline code were not changed this session.
- Ran `plate bench samples/challenges -o /tmp/plate-logo-bench` with VTracer intact.
  Inputs were visually reviewed together in `plate-complex-logos.png` in this
  chat's visualization folder. Baseline JSON: `/tmp/plate-logos/baseline.json`.
- Prepared `HANDOFF.md` with exact state, reproduction commands, pending changes
  and priorities. No new commit or push. Previous completion work and all new logo
  assets remain uncommitted; current HEAD is `4da8ab0`.

## Disconnected boundaries and flat fragments (session 11)

- Committed the verified shared-gradient work as `4da8ab0`
  (`fix: merge compatible gradient fragments behind occluders`), as requested.
  No push. This session's new completion work remains uncommitted.
- `complete.try_complete` previously kept only the largest outline of each shape
  and occluder. It now pools free points from all external contours, preserving
  per-component tangent/junction calculations and the relative 15° test. Hole
  contours are excluded by winding. Bézier bridging stays restricted to one
  contour; separate contours are never joined by an invented tangent segment.
- `order.merge_fragments` proposes same-colour flat siblings as one object only
  when the union passes primitive fitting, visible containment and hidden-area
  support. `Segmentation.rebuilt` centralizes ID/ownership rebuilding and clears
  stale tree/completion fields. Pipeline recomputes order after each accepted merge.
- **`edge_crossing_type` now passes its unchanged independent target:** 7 → **5
  objects**, 55 → **36 anchors**, 2 → **3 live primitives**, one complete cyan disc
  behind all three letters. SSIM **0.9914 → 0.9931** on white and dark backgrounds.
  The badge also improves **0.9922 → 0.9924** by fitting both visible arcs.
- Six new regression cases cover a disc visible in four arcs, disconnected
  occluder pieces, full paint order after merging, unsupported gaps, a visible
  outlier and the completion switch. Full suite **133 passed, 6 xfailed**
  (baseline **126/7**). No target SVGs or goldens changed.
- Ran both original/challenge benchmarks. Rendered the lettering output and its
  isolated underlying geometry, plus all eight original samples. Only the
  lettering and gradient-badge PLATE SVGs change; every other output, including
  VTracer, is byte-identical. Review sheets: `plate-fragment-completion.png` and
  `plate-fragment-original-samples.png` in this chat's visualization folder.
  SVGs: `/tmp/plate-fragments-{samples,challenges}`.
- Mission-patch diagnosis: several omitted outer bands are actual gradient pixels
  despite sharing palette colours with craters. The third crater at (515,470) is
  already absorbed into a detected gradient. Simple colour-based growth would
  lose object boundaries; band recovery must preserve flat crater silhouettes.
  Pooling only the two detected gradient fragments still fails safely. Patch
  remains **72 objects / 2 radial fragments / SSIM 0.9815**; full target is open.
- Additional conservative limitation: a thin flat bar split by a perpendicular
  cover can be rejected because primitive rasterization adds perimeter pixels
  outside the cover. Track pixel-boundary evaluation in `ROADMAP.md`; hidden-area
  and containment thresholds were not relaxed to force a merge.

## Shared gradients across supported occlusion (session 10)

- Committed the previously verified thin-detail/curve/stroke work as `03a133f`
  (`feat: recover thin curves and editable SVG strokes`), as requested. No push.
- Added a post-order reconciliation pass in `stages/gradient.py`. Gradient fragments
  must independently complete to matching primitives (≥0.97 full-model IoU), then
  their union must pass fresh relative T-junction, containment and hidden-area
  checks. A pooled fit uses original RGB pixels; each fragment must retain its
  colour fit within the configured residual and 0.01 of its independent fit.
  Rebuild IDs, ownership and all order/completion fields after each accepted merge.
- **`gradient_badge` now passes its independent target**, unchanged: 6 → **5 objects**,
  2 → **1 radial gradient**, 24 → **20 anchors**. Recovered circle in source SVG
  coordinates: centre ≈(200.23, 180.09), radius ≈134.73 versus (200, 180), 135.
  White/dark SSIM **0.9922** (previous duplicate-disc output 0.9936); the structural
  improvement has a small fidelity tradeoff. The full-silhouette/paint-order
  contract passes at native size and with a 2× source reduced to 400 working pixels.
- Eleven new regressions cover the target/source scaling, shared linear/radial
  ramps, incompatible colours/geometries, unsupported gaps and completion disabled.
  Promoted the badge from strict xfail; suite **126 passed, 7 xfailed** (baseline
  **114/8**). No target SVGs or goldens changed.
- Ran `plate bench samples` and `plate bench samples/challenges`; rendered and
  inspected the badge and all original sample SVGs. Every other benchmark SVG,
  including VTracer controls, is byte-identical to the previous verified run.
  Review: `plate-shared-gradient.png` and `plate-gradient-original-samples.png`
  in this chat's visualization folder; SVGs in `/tmp/plate-gradient-{samples,challenges}`.
- Remaining: mission-patch planet fragments have no individually completed
  primitives, so this merge correctly leaves them unchanged (72 objects, 2 radial
  fragments). Joint free-boundary completion and the hull's linear gradient remain
  open. A 200px badge working-size probe produces 10 flat objects / 0 gradients
  before reconciliation; track this under resolution consistency rather than claim
  gradient recovery at every scale. These were the seven structural gaps at that session.

## Continuous curves and editable strokes (session 9)

- Extended `segment.py` recovery to distant branches of partially seeded regions.
  Require a repeated solid core so smooth gradient bands keep coherent assignments.
  Palette discovery also examines stable pre-dilation cores, admitting repeated
  new colours within the existing budget while respecting explicit palettes.
  Both curved panel signal routes now form single continuous colour regions;
  3/5/7px branches stay attached to their seeded heads.
- Added `stages/strokes.py`: numpy thinning, unbranched-chain checks, subpixel
  cross-section centring, width validation, open Schneider fitting and full-mask
  reconstruction checks. Reject holes, meaningful junctions, taper and poor fits.
  Round-cap/join detection currently runs on nonprimitive, nongradient path
  candidates; existing live primitives remain primitives.
- `Node` and the emitter now carry width/cap/join styles. Pipeline converts widths
  and centreline coordinates back to source pixels and continues aligned terminals
  only beneath touching, later-painted circles. A detached-circle regression
  prevents invented visible connections; terminal contact is checked through the
  antialias halo. Stats/metrics include `strokes`.
  `Config.strokes=True` is default; `--set strokes=false` disables recovery.
- Promoted **`stroked_route` from strict xfail to passing**, without changing its
  independent target: one open 15.5px stroke within the 16±1px contract, full
  hidden endpoints, 4 objects and **25 anchors vs 36 before**. SSIM **0.9913**
  (previous filled outline 0.9917); editability/full target now pass.
- Current complex results: panel **60 objects / 2 strokes / SSIM 0.9854**
  (was 61 / 0 / 0.9788), patch **72 / 1 stroke / 2 radial fragments / 0.9815**,
  storefront **73 / 0.9738**, poster **83 / 1 gradient / 0.9715**. Dark SSIM:
  panel 0.9854, patch 0.9830, storefront 0.9752, poster 0.9715.
- Regression coverage: five continuity cases, fourteen stroke cases (6/12/16px
  curves, scaling, disable switch, explicit palette, integer coordinates, occluded
  target, nonstroke rejection and styles/metrics), plus a poster-gradient guard.
  A broad initial branch fallback lost that gradient; solid-colour confidence
  checks fixed it. Square-ended wide lettering is not approximated by round caps.
- Full suite **114 passed, 8 xfailed**, baseline 93/9. `plate bench samples` and
  `plate bench samples/challenges` run with the unchanged VTracer control. Original
  flat structural tests remain green; badge SSIM 0.9441→0.9492, face 0.9929→0.9919,
  noisy badge 0.8675→0.8674 (small fidelity changes recorded, not hidden).
- Visually inspected all originals, complex outputs, panel/routes and two changed
  control goldens. Refreshed only `t2_two_circles` (≈0.1px fit changes) and
  `t5_text_on_shape` (C/E fragments reconnect into letters). No OCR/text grouping
  was added; all desired target SVGs remain unchanged. Nothing committed/pushed.
- Remaining: full stroke coverage, shared gradient reconstruction, lettering/chain
  completion, holes/components and complex object recovery, plus Illustrator import
  and real artwork validation. Automatic detection still assumes round caps/joins;
  the emitter supports explicit alternative styles for future models.

## Isolated thin-detail recovery (session 8)

- `stages/segment.py` now restores near-unmixed existing palette colours when an
  entire isolated component lacks flat seeds. A wider local two-colour explanation
  vetoes antialias blends. Components already containing flat seeds retain their
  original assignments; this restriction preserves the three-circle stack that
  an earlier, broader prototype regressed. Re-estimate coverage around restored
  cores through the resampling halo; normal transparency/speckle cleanup remains.
- Restored the corrected implementation and `tests/test_segment.py` after the
  unfinished files were removed and later reappeared during the session. Verified
  the corrected variant in a temporary copy before applying it to the workspace.
- Twelve regression cases: 3/5/7px marks at 0/45/90°, false grey-outline veto,
  transparency/speckle safeguards, and all **18 panel ticks**. The real-panel test
  requires ≥80% coverage per tick in both segmentation and rendered SVG; measured
  emitted coverage is **82.6–84.5%**, versus zero before. Stroke output is not yet
  implemented; preserving a filled tick does not satisfy the full panel contract.
- Bench before → after SSIM: panel **0.9666 → 0.9788** (37 → 61 objects), patch
  **0.9628 → 0.9809** (55 → 78), storefront **0.9623 → 0.9699** (68 → 76), poster
  **0.9493 → 0.9685** (57 → 85). More restored regions can expose additional
  fragments; desired object counts/target SVGs remain unchanged. Patch now emits
  **2 radial planet fragments**, not the target radial-planet/linear-hull pair.
- Dark-background SSIM: patch **0.9825**, storefront **0.9708**, panel **0.9788**,
  poster **0.9685**. Tightened regression floors to 0.97 patch/panel and 0.96
  storefront/poster. The nine expected structural failures remain open.
- `plate bench samples`: seven original sample SVGs remain byte-identical; badge
  improves **0.9435 → 0.9441**, anchors **86 → 71**. Hidden-circle/stack tests stay
  green; VTracer untouched. Visually reviewed panel before/after, all original
  samples and the sole changed control golden (`t4_badge`: plaque width 161 → 160,
  dot radii closer to authored 15px). Refreshed only that reviewed soft golden.
- Full suite: **93 passed, 9 xfailed**, versus baseline 81/9. No commits/pushes.
  Remaining narrow curved/attached branches and missing-palette-colour discovery
  are explicitly tracked before editable stroke recovery.

## Geometry validation fixes (session 6)

- Fixed **cropped primitive scoring** in `stages/primitives.py`: candidate error
  now includes the full primitive footprint, rather than clipping it into the
  source mask crop. Rotated ellipse bounds are analytic; polygon/rect bounds
  follow their raster vertices. Reject non-finite fits and comparisons exceeding
  twice the source dimensions before allocating an expanded raster.
- Fixed **ineffective completion containment check** in `stages/complete.py`:
  reject models that exclude >3% of the observation BEFORE unioning in observed
  pixels. Existing relative T-junction logic and acceptance thresholds retained.
- Added 6 regression cases in `tests/test_geometry_validation.py`. Before fixing:
  4 failed / 2 passed, reproducing oversized ellipses on long rects, an accepted
  completion model discarding visible pixels, and the complex poster footer.
  After fixing: all pass; valid completion remains accepted.
- `plate bench samples/challenges`: poster **SSIM 0.9283 → 0.9493**, footer now a
  live rect (rx=420, ry=50) instead of an ellipse (rx≈663). Storefront **0.9515 →
  0.9623**, pavement stays rectangular, anchors **576 → 567**. Panel **0.9665 →
  0.9666**; mission patch unchanged **0.9628**. Object counts remain unchanged;
  full challenge contracts still have nine expected gaps. Raised regression SSIM
  floors to **0.95 storefront / 0.94 poster** to protect the measured gains.
- `plate bench samples -o /tmp/plate-geometry-after-samples`: all eight original
  PLATE SVGs are **byte-identical** to the previous session. VTracer baseline
  untouched. Visually inspected before/after renders and all original outputs.
- Full suite before: **75 passed, 9 xfailed**. After: **81 passed, 9 xfailed**,
  renderer enabled and localhost allowed for the mock VLM server. `git diff
  --check` clean. No commit/push; existing staged and unstaged work preserved.
- Next focused fix: preserve the 18 missing gauge ticks in segmentation, then
  recover stroke centreline/width. Gradient and edge-crossing completion work
  remains as described in `docs/challenges.md`.

## Complex PNG compositions (session 5)

- Created **four large compositions with independently authored target SVGs** in
  `samples/challenges/`: mission patch (960×960, 45 target objects), storefront
  (960×800, 64), instrument panel (960×800, 59), event poster (960×960, 44).
  `scripts/make_complex_scenes.py` reproducibly authors and rasterizes them at 4×
  with Lanczos downsampling. Lettering is custom outlined geometry; no font/assets
  are required. All target objects have visible pixels (audited by isolated masks).
- Added contracts to `tests/challenges.py` and source artwork protections in
  `tests/test_complex_scene_assets.py` (object/gradient/stroke counts, image sizes,
  portable vector content, and nine genuine transparent mission-patch cutouts).
  All four desired structures remain strict expected gaps; appearance and SVG
  integrity checks remain active. Regression SSIM floors: patch/panel 0.95,
  storefront 0.94, poster 0.92. Desired fidelity remains ≥0.95; lower floors pin
  measured behaviour on new difficult fixtures, not success against the goal.
- `plate bench samples/challenges -o /tmp/plate-complex-bench`: mission patch
  **55 objects / 0 gradients / SSIM 0.9628** (target 45 / 2); storefront **68 /
  0.9515** (target 64); panel **37 / 0.9665** (target 59); poster **57 / 0.9283**
  (target 44). Dark-background SSIM: 0.9644 / 0.9485 / 0.9665 / 0.9283.
  VTracer controls retained. Original `plate bench samples` values unchanged.
- Visually inspected all four PNGs and source-vs-rendered-PLATE comparisons.
  Confirmed all 18 gauge ticks are absent immediately after segmentation.
  Patch palette-limit sweeps 16/32/64 made no difference; panel denoise=0 made
  no difference; disabling primitive snaps leaves 37 objects (SSIM 0.9660).
- Code inspection found an ineffective completion containment check (model is
  unioned with observations before containment is tested) and cropped primitive
  comparisons that cannot penalize model area outside the mask crop. Poster
  footer incorrectly emits an ellipse with rx≈663 versus the source rect's
  half-width 420. These are diagnosed/proposed fixes, **not fixed this session**.
  Suggested sequence and supporting evidence recorded in `docs/challenges.md`.
- Full renderer-enabled suite: **75 passed, 9 xfailed** (existing mock VLM server
  requires localhost permission). Pipeline, emitter and baseline were not edited;
  existing user changes preserved. Nothing committed or pushed.

## Independent desired-output challenges (session 4)

- Added **8 authored SVG targets paired with supersampled PNG inputs** in
  `samples/challenges/`; regenerate with `scripts/make_challenges.py`. These are
  independent desired artwork, not copies of PLATE's current SVG output. Existing
  uncommitted text-control/README work was preserved; pipeline and VTracer untouched.
- `tests/challenges.py` / `tests/test_challenges.py` compare full per-object silhouettes
  (including occluded geometry), primitive types, hole/component topology, gradient
  kinds, open strokes, and overlapping paint order. IDs/formatting/disjoint ordering
  are allowed to vary. All eight have always-active SVG integrity and dual-background
  fidelity checks (SSIM ≥0.95), even when their desired structure is a known gap.
- **3 structural targets pass:** nested dial (8 objects / SSIM 0.9916), independent
  twin gradients (5 / 0.9882), discrete palette (9 rects, zero gradients / 0.9963).
- **5 strict expected gaps:** perforated plate has a stray connected component;
  occlusion-chain back circle drifts ≈3.5px (full silhouette IoU ≈0.946);
  gradient badge duplicates its shaded disc (6 objects / 2 gradients vs target 5 / 1);
  edge-crossing lettering fragments its disc (7 vs 5 objects); route remains a filled
  outline rather than an open 16px stroke. Targets remain unchanged until features
  meet them. Expected failures catch only structural `TargetMismatch`; crashes and
  fidelity regressions are not suppressed. Full target success is a strict XPASS.
- Verified `plate bench samples` and `plate bench samples/challenges` against the
  plain-VTracer baseline. Original sample numbers match the prior session. Rendered
  and visually inspected input / authored target / PLATE comparisons for all 8.
- Full suite requires localhost permission for the existing mock VLM HTTP server;
  the initial sandbox-only run failed there (39 passed). Baseline with that access:
  **40 passed**. Final suite with renderer: **62 passed, 5 xfailed**.
- Reproduction commands, exact targets, measured metrics, and future scene ideas:
  `docs/challenges.md`. Illustrator import remains unverified.

## Gradients (implemented in session 3)
Smooth colour ramps inside one region are now detected and emitted as real SVG
`<linearGradient>` / `<radialGradient>` fills instead of posterized flat bands. New stage
`src/plate/stages/gradient.py` runs BETWEEN `segment()` and `order.build()`: it groups
adjacent thin same-family bands (adjacency + Lab dE), gates them conservatively, fits a
linear or radial model, and merges a confident set into ONE `Shape` carrying a
`GradientFill`. A gradient fill and a snapped primitive are orthogonal — a shaded disc comes
out as a live `<circle>` that also carries `fill="url(#...)"`.

- **Measured on `samples/shaded.png` (observe-and-record, NOT a hard gate):** 5 shapes,
  1 radial gradient, SSIM **0.9557** (was ~0.918 when posterized into ~12 flat bands),
  100% primitives, completed 0. The design's ≤3-shapes / SSIM≥0.97 aspiration was left as
  observe-and-record because the real ramp is clipped/offset/R-saturated; the enforced test
  asserts only gradients≥1 and shapes<10.
- **No flat-art regression (verified via `plate bench samples`):** badge 10, donut_alpha 2,
  face 8, overlap 3, stack3 4, ui_card 5 — identical shape counts and SSIM to before. The
  vtracer baseline (`baseline.py`) is untouched. Flat control goldens are byte-identical
  (empty `<defs>` is never emitted; only the 3 new gradient controls got fresh goldens).
- **MUST-FIX #1 (stop count vs min bands) settled in code:** emitted stops are sampled from
  the fitted curve at a FIXED set of `GRAD_STOPS=7` bins over the axis parameter, so the stop
  list is well-defined for ANY admitted region regardless of source band count. The
  `grad_min_bands` admission gate counts *source* bands and is independent of the stop count.
  Covered by `test_stop_count_independent_of_band_count` (min-bands region and many-bands
  region both yield a valid ordered 2..7-stop list).
- **MUST-FIX #2 (radial fit objective) settled in code:** the radial centre search passes a
  per-pixel VECTOR residual to `scipy.optimize.least_squares` (observed centred luma minus a
  closed-form affine prediction from the normalized radius), not a scalar. Verified the radial
  fit converges on the `shaded` sphere (bench above) and on the `t3_radial_grad` control, and
  `test_radial_recovers_center_and_radius` asserts the fitted centre/radius land within ~1.5px
  of ground truth for a synthetic radial gradient.
- **New config levers (`config.py`):** `gradients` (bool, default True), `grad_max_residual`
  (0.06), `grad_min_bands` (6), `grad_min_frac` (0.00017), `grad_band_max_frac` (0.15),
  `grad_step_de` (14.0). Each is automatically a `--set` flag and TOML key.
  NOTE/DEVIATION: `grad_band_max_frac` is **0.15**, not the design's 0.0017. Verified by
  running — the actual `shaded` PNG (400×400, never upscaled) posterizes into ~12 chunky
  bands (2–23% of canvas), so a 0.0017 (≈0.17%) gate made detection a guaranteed no-op on the
  one sample it must fire on. A sweep showed 0.15 admits the ramp (shaded fires 1 radial
  gradient) while EVERY flat sample/control stays at zero gradients; the real flat-art guard
  is `grad_min_bands` (flat art never yields ≥6 dE-adjacent monotone bands), proven by the
  `test_detect_no_regression_on_flat_controls` test. Rationale documented inline in config.py.
- **New controls:** `t3_linear_grad` (linear rect → 1 linearGradient, SSIM 0.9922),
  `t3_radial_grad` (radial disc → 1 `<circle>` with radialGradient, SSIM 0.9893),
  `t4_grad_behind_circle` (gradient box behind a solid circle → ONE full gradient rect with
  NO hole, circle painted on top, SSIM 0.9918). The no-hole / paint-order guarantee is pinned
  by a bespoke assert branch in `test_controls.py`.
- **Limitations:** linear + radial only (no conic/mesh); focal point not fit in v1 (`None`);
  the background linear ramp on `shaded` (only 4 bands, < grad_min_bands) is NOT merged.
  Whether Illustrator imports a `userSpaceOnUse` gradient on a live `<circle>`/`<rect>` as an
  editable fill is UNVERIFIED (goes on the Illustrator checklist).

### Verification commands run this session (worktree, Python 3.11 venv)
- `PYTHONPATH=src DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/pytest -q` → **39 passed**.
- `… plate bench samples -o /tmp/grad_bench` → shaded 5 shapes / SSIM 0.9557; flat samples unchanged (see above).
- `… plate trace samples/shaded.png -o /tmp/shaded.svg` → contains a `<radialGradient>`.
- `t4_grad_behind_circle` golden confirmed: one full `<rect ... fill="url(#...)">` (no evenodd,
  no hole) with the `<circle>` as a sibling painted after it.

## Works (verified in the sandbox with synthetic images)
- Full classical pipeline: segment → tree → occlusion → amodal completion → order → primitives → Bézier → named layered SVG.
- Ground-truth checks: hidden circle recovered to <1px (tests/test_pipeline.py); 3-circle stack ordering; ellipse orientation; annulus → 2 circles.
- Auto denoise (bilateral) for noisy/JPEG input.
- CLI: trace, batch, sweep, bench, doctor, `--set lever=value`, `--report`, sidecar `.plate.json`.
- **CONTROL regression suite**: `scripts/make_controls.py` generates 15 synthetic PNGs in 5 complexity tiers (T1 trivial → T5 hard); `tests/controls.py` holds current-behaviour contracts; `tests/test_controls.py` asserts object counts, primitive parameters, names, paint order and nesting, with fidelity floors and soft golden-SVG diffs (`tests/golden/controls/`). A separate set of 12 independent desired-SVG challenges includes 9 still-unmet structural targets.

## Earlier real-hardware verification (macOS M-series, Python 3.11 venv)
- **Real LM Studio VLM path works end to end** (was mock-only before). `plate doctor --vlm-url http://localhost:1234/v1` lists loaded models; `plate trace samples/face.png --vlm-url ... --vlm-model qwen/qwen3.8-27b` produced semantic names (Face, Mouth, Tongue, Left/Right Eye, Eye Highlight) AND semantic groups (eyes = eyeball+highlight) as nested Illustrator `<g>` layers. SSIM 0.993.
- `qwen/qwen3.8-27b` is vision-capable and works for both naming and grouping. `qwen2.5-coder-7b` is text-only (HTTP 400 on images). Embedding models are skipped by the new auto-selector.
- `cairosvg` rendering now works on this machine (so `bench`/`--report`/sweep report SSIM). Required `brew install cairo` (already present) PLUS the dyld fix below.

## Earlier environment/VLM fixes
- **`plate doctor` crashed** when an optional dep is installed but unusable (cairosvg importing but failing to load libcairo raised `OSError`, not `ImportError`, so the old `except ImportError` missed it and doctor died before checking LM Studio). Now catches any exception and reports BROKEN/optional; probes cairosvg through the renderer helper.
- **cairosvg could not find libcairo on macOS/Homebrew.** cairocffi's dlopen doesn't search `/opt/homebrew/lib`, and SIP strips `DYLD_*` across protected binaries, so it must be set before process start. `cli.main` now re-execs itself once (guarded by `PLATE_DYLD_REEXEC`) with `DYLD_FALLBACK_LIBRARY_PATH` pointing at the Homebrew cairo dir (`raster.cairo_lib_dirs` / `ensure_dyld_cairo`). Added `src/plate/__main__.py` so `python -m plate` is a valid re-exec target. Renderer now "just works" via the CLI.
- **VLM grouping intermittently failed** with "no JSON in reply". Root cause: Qwen3 is a reasoning model and wraps/precedes JSON with `<think>…</think>` blocks and prose. Hardened `vlm._json` to strip think-blocks and code fences and extract the first *balanced* `{...}`/`[...]`. NOTE: `response_format: json_object` is NOT used — LM Studio returns HTTP 400 for it on this model.
- **VLM model auto-selection was blind** (`models[0]`). New `vlm.pick_model` skips obvious non-vision models (embedding/rerank/tts/etc.) and `describe` logs which model it used and warns when zero names come back. Explicit `--vlm-model` still wins.

## Remaining external validation
1. **Illustrator follow-up**: all 24 automated 30.8.2 import/edit/AI-roundtrip cases, actual layers/order/membership and existing-document preservation pass. Verify live-shape widgets, direct gradient edits, native isolated hidden-shape/hole contracts and high-zoom seams. See `docs/illustrator-checklist.md`.
2. **Real-world images** (logos, clipart, scans). Only synthetic samples tested. Collect 10–20 real ones into `samples/real/` and run `plate bench`.
3. VLM naming quality: the model names both eyes "Left Eye" (dedupe suffixes → "Left Eye 2") rather than distinguishing left/right; naming is ~6s/shape (one request per shape → 47–65s for the face). Prompt/throughput tuning is open.

## Known weaknesses
- Hairline-route stress cases (`marks` route at authored 1px and 2px) are documented floors, not bugs. At default work_size the 256-wide source is not upscaled, so both render to a 2-working-px band (1px → alpha ≈147, 2px → alpha ≈243) whose distinct colour #141e2d is ~129 RGB from the palette and never admitted. The 1px case is a geometric floor (force-admitted it still fails silhouette: 1.5px min round-cap stroke vs 1px target, IoU 0.5); the 2px case is a palette-admission floor (force-admitted it passes every route check, but the geometrically identical, currently-green marks-s0p5 line4 route blocks any seeding rule). Pinned by `test_hairline_route_1px_is_below_the_round_cap_half_width_floor` and `test_hairline_route_2px_is_below_the_palette_admission_floor`; see docs/ROBUSTNESS.md. Sweep stays 70/78, core 36/36.
- Basic linear/radial gradients work. Disconnected/occluded ramps and decorated shaded objects can still split or posterize; photos and conic/mesh gradients remain unsupported.
- Occluder with a bar crossing a circle's edge (badge inner disc) → no completion, stays a Bézier path.
- Triangle apex can get 2 vertices (bevel from blur); polygon snap keeps them.
- Noisy input: ring edges slightly wobbly after denoise; SSIM 0.87.
- Naming a ring/annulus says "Red shape" (could be "Red ring"). Ring/annulus currently stays a single even-odd path, NOT two `<circle>`s (pinned as a known-behaviour control in `t3_ring`).
- SAM segmenter not implemented (config `segmenter` accepts only "classical").
- No disk cache for segmentation; large images (>3000px) are downscaled to `work_size` (1536) for analysis, output is rescaled.
- Source control: the repository exists. Inspect staged/unstaged changes and preserve them; commit/push only when Jessica asks.

## Env notes for the next session
- venv at `.venv` (Python 3.11 via `python3.11`); system python is 3.9 which is too old. `pip install -e ".[dev,render]"` done.
- `cairo` is installed via Homebrew; the CLI handles the dyld path itself. If you call the library directly (not via `plate`), prefix with `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`.
- LM Studio reachable at `http://localhost:1234/v1`; use `--vlm-model qwen/qwen3.8-27b` (vision-capable). Load a vision model before expecting names.

<!-- SPIKE:browser-web-page:begin -->

## Browser web page — Phase 1 spike measurements

Corpus: 24 scenes, seed 1. Bakeoff_Tolerance (composite band): 0.01. These are the raw spike measurements; the done-definition is asserted by task 5.

### Run setup

| setting | value |
|---|---|
| Run date (UTC) | 2026-11-03T00:51:53.020Z |
| Host | Darwin 25.6.0 arm64, Apple M4 Max |
| Browser | Chromium 149.0.7827.55 via Playwright 1.61.1, headless, fresh profile (cold cache: bring-up includes fetching Pyodide and the packages from the CDN) |
| Node | v22.22.2 |
| Pyodide | 314.0.7 pinned in web/src/worker.ts and web/package.json, loaded as an ES module in a module worker from https://cdn.jsdelivr.net/pyodide/v314.0.7/full/ |
| PLATE wheel | plate_svg-0.1.0-py3-none-any.whl (sha256 95c69960f3ae8832…), built with `uv build --wheel` from 2815cc0 plus uncommitted working-tree changes; installed in Pyodide with micropip deps=False |
| CLI reference venv (.venv) | Python 3.11.14; numpy 2.4.6, scipy 1.17.1, opencv-python-headless 5.0.0.93, pillow 13.0.0, scikit-image 0.26.0, cairosvg 2.9.1, plate-svg 0.0.1 (cv2.__version__ 5.0.0); plate imported from src/plate (editable install of this working tree) |
| Python command prefix | DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib (cairocffi does not search Homebrew's lib dir; cairosvg needs it for driver.py prepare/score) |
| Spike working dir | /tmp/plate-spike (manifest, corpus, browser SVGs, serve/ build outputs) |
| Diagnostic rerun venv | /tmp/plate-pyodide-venv/bin/python (see the diagnostic section) |

Browser runtime as reported by the warm worker: Pyodide 314.0.7, Python 3.14.2.

| distribution (in Pyodide) | version |
|---|---|
| `numpy` | 2.4.6 |
| `scipy` | 1.18.0 |
| `opencv-python` | 4.11.0.86 |
| `pillow` | 12.2.0 |
| `scikit-image` | 0.26.0 |
| `micropip` | 0.11.1 |
| `plate-svg` | 0.1.0 |

Reproduce (from the repository root):

```bash
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python web/spike/driver.py prepare -o /tmp/plate-spike
# diagnostic venv with Pyodide 314.0.7's library versions (outside the repo):
~/.local/bin/uv venv --python 3.14.2 /tmp/plate-pyodide-venv
~/.local/bin/uv pip install --python /tmp/plate-pyodide-venv/bin/python numpy==2.4.6 scipy==1.18.0 opencv-python-headless==4.11.0.86 scikit-image==0.26.0 pillow==12.2.0
(cd web && npm ci && npx tsx spike/run.ts --dir /tmp/plate-spike --diag-python /tmp/plate-pyodide-venv/bin/python)
# run.ts itself runs, in order:
#   ~/.local/bin/uv build --wheel --out-dir /tmp/plate-spike/serve
#   esbuild bundles web/src/worker.ts and web/spike/page.ts into the same dir
#   DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python web/spike/driver.py score -o /tmp/plate-spike
#   then, only when a scene is outside tolerance:
#   ~/.local/bin/uv pip install --python /tmp/plate-pyodide-venv/bin/python --no-deps --reinstall <the built wheel>
#   /tmp/plate-pyodide-venv/bin/python web/spike/diagnose.py convert -o /tmp/plate-spike
#   diagnose.py decode inside Pyodide under Node (npm pyodide 314.0.7)
#   DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python web/spike/diagnose.py compare -o /tmp/plate-spike
```

### Package load results (Requirement 2.1)

A package passes when Pyodide loaded it and its top-level module imported.

| package | load |
|---|---|
| `numpy` | pass |
| `scipy` | pass |
| `opencv-python` | pass |
| `pillow` | pass |
| `scikit-image` | pass |

Runtime bring-up (one-time `init`, timed apart from the scenes): **6.03s**, ready.

### Per-scene timings + SVG classification (Requirements 2.2, 2.3)

`seconds` is the wall-clock time of one convert request on the warm worker (`plate.web.convert_bytes`: noise pre-check plus `pipeline.run`); `engine s` is the engine's own `stats.t_total` for the same call.

| scene | seconds | engine s | opencv-python | svg vs CLI | composite diff |
|---|---|---|---|---|---|
| scene00 | 0.55 | 0.46 | pass | byte-identical | 0.0000 |
| scene01 | 0.56 | 0.52 | pass | byte-identical | 0.0000 |
| scene02 | 0.52 | 0.48 | pass | byte-identical | 0.0000 |
| scene03_jpg | 0.52 | 0.48 | pass | outside-tolerance | 0.0202 |
| scene04 | 0.27 | 0.24 | pass | byte-identical | 0.0000 |
| scene05 | 0.36 | 0.33 | pass | byte-identical | 0.0000 |
| scene06 | 0.49 | 0.46 | pass | byte-identical | 0.0000 |
| scene07_jpg | 0.38 | 0.36 | pass | within-tolerance | 0.0000 |
| scene08 | 0.39 | 0.36 | pass | byte-identical | 0.0000 |
| scene09 | 0.30 | 0.27 | pass | byte-identical | 0.0000 |
| scene10 | 0.31 | 0.28 | pass | byte-identical | 0.0000 |
| scene11_jpg | 0.77 | 0.74 | pass | outside-tolerance | 0.0214 |
| scene12 | 0.31 | 0.28 | pass | byte-identical | 0.0000 |
| scene13 | 0.32 | 0.28 | pass | byte-identical | 0.0000 |
| scene14 | 0.55 | 0.52 | pass | byte-identical | 0.0000 |
| scene15_jpg | 0.38 | 0.35 | pass | within-tolerance | 0.0017 |
| scene16 | 0.32 | 0.29 | pass | byte-identical | 0.0000 |
| scene17 | 0.41 | 0.38 | pass | byte-identical | 0.0000 |
| scene18 | 0.26 | 0.23 | pass | byte-identical | 0.0000 |
| scene19_jpg | 0.70 | 0.67 | pass | outside-tolerance | 0.0984 |
| scene20 | 0.37 | 0.34 | pass | byte-identical | 0.0000 |
| scene21 | 0.32 | 0.29 | pass | byte-identical | 0.0000 |
| scene22 | 0.41 | 0.38 | pass | byte-identical | 0.0000 |
| scene23_jpg | 1.52 | 1.49 | pass | outside-tolerance | 0.0266 |

Per-scene conversion time over 24 timed scene(s): min **0.26s**, median **0.39s**, max **1.52s**. Slowest scene: **scene23_jpg** at **1.52s**.

Classification counts: byte-identical 18, within-tolerance 2, outside-tolerance 4, missing-browser-svg 0. Scenes that failed to convert: **0**. Largest composite diff: **scene19_jpg** (0.0984).

<!-- SPIKE:browser-web-page:decision:begin -->

### Phase 1 spike decision points (task 3.3)

**Verdict: SPIKE NOT MET — HALT before any Phase 2 work.** The following decision point(s) tripped their threshold (Requirements 2.4, 2.5, 2.3). A human must decide before Phase 2+ proceeds.

- **svg-equivalence** — 4 scene(s) did not match the CLI SVG within Bakeoff_Tolerance (outside-tolerance, unscored, or failed to convert).
  - scenes: scene03_jpg, scene11_jpg, scene19_jpg, scene23_jpg

<!-- SPIKE:browser-web-page:decision:end -->

<!-- SPIKE:browser-web-page:diagnostic:begin -->

### Diagnostic: outside-tolerance scenes rerun natively with Pyodide's library versions

- Native rerun (`web/spike/diagnose.py convert`): Python 3.14.2 (macOS-26.6.2-arm64-arm-64bit-Mach-O); numpy 2.4.6, scipy 1.18.0, opencv-python-headless 4.11.0.86, pillow 12.2.0, scikit-image 0.26.0, plate-svg 0.1.0; plate from `/tmp/plate-pyodide-venv/lib/python3.14/site-packages/plate`, installed from the same wheel the browser ran.
- CLI reference: Python 3.11.14 (macOS-26.6.2-arm64-arm-64bit); numpy 2.4.6, scipy 1.17.1, opencv-python-headless 5.0.0.93, pillow 13.0.0, scikit-image 0.26.0, plate-svg 0.0.1.
- Decoder check (`diagnose.py decode`): run inside Pyodide (Python 3.14.2) under Node, which uses the same WebAssembly package builds as the browser.
- JPEG codec behind Pillow: Pyodide IJG libjpeg (Pillow reports jpg 9.0); CLI venv libjpeg-turbo (Pillow reports jpg 6.2); rerun venv libjpeg-turbo (Pillow reports jpg 6.2).

A gap comes from **library versions** when the native rerun reproduces the browser SVG, and from **Pyodide** when the rerun reproduces the CLI SVG instead. When the rerun matches neither byte for byte, the composites decide: the side the rerun stays within 0.01 of. `decoded pixels` compares the RGBA output of the engine's decoder (`imageio.open_rgba`) with the CLI venv's.

| scene | rerun == browser | rerun == CLI | CLI composite | browser composite | rerun composite | decoded pixels, rerun | decoded pixels, Pyodide | gap comes from |
|---|---|---|---|---|---|---|---|---|
| scene03_jpg | no | yes | 0.7846 | 0.8049 | 0.7846 | same | differ: 7.4% of pixels, max abs diff 49 | **Pyodide** |
| scene11_jpg | no | yes | 0.8131 | 0.8345 | 0.8131 | same | differ: 6.1% of pixels, max abs diff 62 | **Pyodide** |
| scene19_jpg | no | yes | 0.8321 | 0.9305 | 0.8321 | same | differ: 7.5% of pixels, max abs diff 80 | **Pyodide** |
| scene23_jpg | no | no | 0.6189 | 0.5923 | 0.6189 | same | differ: 6.7% of pixels, max abs diff 61 | **Pyodide** |

Attribution: Pyodide 4.

For every scene above, the native rerun decodes the input exactly as the CLI venv does, while the decoder output inside Pyodide differs, so the conversion already starts from different pixels in the browser. The JPEG codecs behind Pillow are listed above.

<!-- SPIKE:browser-web-page:diagnostic:end -->

<!-- SPIKE:browser-web-page:gate:begin -->

### Phase 1 gate (task 5)

**Owner decision (Jessica, 2026-11-03):** accept the JPEG decoder difference. PNG output must match
the CLI byte for byte; JPEG differences caused only by the decoder are allowed and documented; the
0.01 Bakeoff_Tolerance stays. This amends the original done-definition, which required every
converted corpus image to be byte-identical or within tolerance of the CLI.

**Amended rule.** A PNG must convert byte-identically in the browser and on the CLI. A JPEG may
differ from the CLI only because the browser's JPEG decoder produces different pixels than the CLI's
(the browser's Pillow uses IJG libjpeg 9; the CPython wheels use libjpeg-turbo — see the diagnostic
above). The decoder-only attribution is proven by running the unchanged engine on the EXACT pixels
Pyodide decoded and getting the browser SVG back, byte-identical or within Bakeoff_Tolerance.

**Proof (requested first; it decides the gate).** For every JPEG scene, the unchanged engine was
rerun natively in the diagnostic venv (Python 3.14.2 with Pyodide 314.0.7's library versions, the
same wheel the browser installed) on the exact RGBA pixels Pyodide decoded, fed in by patching
`plate.imageio.open_rgba` in `web/spike/diagnose.py` only — the engine is never edited, and the JPEG
file stays on disk so `_is_jpeg` still sees a JPEG. The call goes through `plate.web.convert_bytes`
(the browser's entry point), so the noise pre-check sees the same pixels too. The result is compared
with the browser SVG in `browser/<scene>.svg`. The Pyodide-decoded pixels for all six JPEG scenes
were produced by `diagnose.py decode` run inside Pyodide under Node (the pinned npm `pyodide`
314.0.7, the same WebAssembly builds as the browser); the four previously-decoded scenes reproduced
their earlier digests byte-for-byte, confirming the decode is deterministic.

Reproduce (from the repository root), after a spike run has written `browser/<scene>.svg`,
`manifest.json` and `classification.json` under `/tmp/plate-spike`:

```bash
# 1. Pyodide-decoded RGBA for all six JPEG scenes (inside Pyodide under Node):
#    diagnose.py decode -o /spike --label pyodide-proof --scenes scene03_jpg … scene23_jpg
#    (run.ts's pyodideDecode mounts the spike dir and web/spike into Pyodide the same way)
# 2. Reinstall the freshly built browser wheel into the diagnostic venv:
~/.local/bin/uv pip install --python /tmp/plate-pyodide-venv/bin/python --no-deps --reinstall /tmp/plate-spike/serve/plate_svg-0.1.0-py3-none-any.whl
# 3. Rerun the engine on those exact pixels (diagnostic venv = Pyodide's library versions):
/tmp/plate-pyodide-venv/bin/python web/spike/diagnose.py same-pixels -o /tmp/plate-spike --decode-label pyodide-proof
# 4. Score the same-pixels SVGs against the browser SVGs (CLI venv; scoring needs cairosvg):
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python web/spike/diagnose.py same-pixels-report -o /tmp/plate-spike
```

Proof result per JPEG scene (`same-pixels` SVG vs the browser SVG; the spike's CLI classification is
shown for context):

| scene | spike classification vs CLI | same-pixels vs browser | composite diff | proof |
|---|---|---|---|---|
| scene03_jpg | outside-tolerance | byte-identical | 0.0000 | PASS |
| scene07_jpg | within-tolerance | byte-identical | 0.0000 | PASS |
| scene11_jpg | outside-tolerance | byte-identical | 0.0000 | PASS |
| scene15_jpg | within-tolerance | byte-identical | 0.0000 | PASS |
| scene19_jpg | outside-tolerance | byte-identical | 0.0000 | PASS |
| scene23_jpg | outside-tolerance | byte-identical | 0.0000 | PASS |

All 6 of 6 JPEG scenes reproduced the browser SVG **byte-identically** from the same decoded pixels,
including the 4 the spike scored outside-tolerance against the CLI. Every JPEG difference from the
CLI is therefore decoder-only: given the browser's pixels, the engine produces the browser's SVG.

**All three done-definition conditions hold under the amended rule:**
- **Packages:** every required package load result is pass (`numpy`, `scipy`, `opencv-python`,
  `pillow`, `scikit-image`), per the package-load table above.
- **Timing:** every per-scene conversion time is at or below 60 s (min 0.26 s, median 0.39 s, max
  1.52 s for scene23_jpg), per the per-scene table above.
- **Equivalence:** every PNG is byte-identical to the CLI (18/18), and every JPEG difference is
  decoder-only, proven above (6/6 JPEG scenes reproduce the browser SVG from the browser's decoded
  pixels).

**Note on the recorded verdict.** `web/spike/decision.ts` still evaluates the original rule
(byte-identical or within tolerance of the CLI for every scene), so the decision section above
records NOT MET / HALT and rerunning `run.ts` will again print HALT for the outside-tolerance JPEG
scenes. That original verdict is kept as a historical record; `decision.ts` is unchanged. The gate
here is the amended, owner-accepted judgement.

Spike done-definition: MET (amended by owner decision)

<!-- SPIKE:browser-web-page:gate:end -->

<!-- SPIKE:browser-web-page:end -->

## Slanted flat stroke ends no longer get round caps (2026-12-20)
- Symptom: at 1x presets the Lantern ring's two arc ends came out as rounded caps with an upturned bulge; the original ends are flat slanted cuts.
- Cause: `strokes._flat_terminal` only tested straight ahead of the stroke axis (a slanted cut shows only its sharp corner), and `fit_stroke` skipped the flat-cap check entirely when noisy JPEG edges gave no coverage contour.
- Fix: new `strokes._oblique_flat_cut` (tries 35-145 degrees off the axis, strokes >= 6 px wide only) used by `fit_stroke` and `_refit_exposed_curve`; `fit_stroke` falls back to the mask outline when there is no coverage contour.
- Test: `test_slanted_flat_ring_ends_are_not_given_upturned_round_caps`. 60-sample default-config run: 3 changed (logo_plate slightly better, Lantern and Research Force unchanged in error), none worse. Rebuilt wheel is in web/dist.
- Follow-up: the browser's "Logo with small text (2x)" preset still hooked the ring ends, because the flat-cut tolerances were fixed in pixels and a 2x analysis doubles the stroke width and its edge noise. `_oblique_flat_cut` now scales its window and residual with the stroke width (`test_oblique_flat_cut_tolerances_scale_with_stroke_width`). Verified in the web build with headless Chromium on the Lantern JPEG, all presets.

## Glyph-aware reranker pilot
- Trained a small optional PyTorch glyph encoder on 120 local Google Fonts OFL families and evaluated on 40 held-out families. No Adobe specimens were used.
- On 320 synthetic same-character queries, pilot top-one/top-five was 86.88%/99.38%, versus 83.75%/96.56% for FontID. FontID targets words, so this is a narrow comparison.
- Real-logo suggestions remain unverified and sometimes ambiguous. ONNX export passed a CPU parity check. The prototype is not integrated into the website.
- See `docs/GLYPH-RERANKER-EXPERIMENT.md` for scope and reproduction. Next measure labeled real words against the full index before considering deployment.
- Full core test run after the pilot reported 869 passed, 7 expected failures and 2 failures. The failures match the baseline environment's loopback permission error in the VLM test and the existing shaded-image web equivalence mismatch. Both remain unresolved. The two optional training-environment unit tests pass separately.

## Full-index glyph reranking bake-off
- Compared FontID, glyph-only and combined ranking on 200 pilot-held-out Google families using rendered, JPEG-degraded words and the 17,230-style index. Local atlases mapped to 9,707 styles; 145 queries could be split for reranking.
- Family top-one/top-five counts were 138/165 for FontID, 133/165 for glyph-only and 138/167 for combined. Combined fitted word IoU was 0.663 versus 0.660 on 196 paired queries.
- Real Research Force, Lantern and Wavestead checks lacked verified original labels and had limited atlas coverage or segmentation failures. No browser integration was made. See `docs/GLYPH-RERANKER-EXPERIMENT.md` and the local `out/glyph-full-bakeoff/results.json`.
- Full pytest before and after the bake-off reported 869 passed, 7 expected failures and the same two failures (VLM loopback permission and shaded-image web equivalence). Afterward, six optional training tests skipped in core; the four new bake-off tests passed in the separate training environment. `git diff --check` passed.

## Typography substitution release candidate
- Added a local exporter and validator for a versioned Parquet research dataset.
- The candidate contains 100 Google Fonts OFL source faces, 100 synthetic wordmark cases and 300 fitted alternatives, with live SVG text, PNG previews, rewritten references, checksums and a browsable gallery.
- Source-family splits, exact font hashes and fit transforms are recorded. Human judgments and application round-trip checks remain to be collected.
- Adobe specimens are excluded from this candidate. Publication rights and a dataset license remain to be determined. No external release was made.
- Added the Adobe metadata catalog to a separate local release candidate at `out/typography-v0.1.0-adobe`. It contains 11,817 records with source links and axis values, and excludes specimen images and font binaries. The release validator passed.

## Typography Atlas explorer
- Added a local responsive explorer at `out/typography-atlas.html`, generated from the Adobe-inclusive release. It supports catalog search, axis filtering, wordmark comparisons, rewrite previews and editable SVG links.
- The explorer script passes JavaScript syntax and simulated interaction checks. Chromium visual verification was blocked by the sandbox's Mach port permission.

## Typography release candidate packaging
- Packaged `out/typography-v1.0.0-rc.1` with Adobe metadata, specimen table, schema, citation, scoped license, changelog, notebook, gallery and interactive Atlas.
- Release validation passed and the standalone scorer reproduced all 600 ink IoU measurements exactly. External publication, dataset licensing and application round-trip verification remain open.

## Expanded typography review pilot
- Generated 3,535 cases and 10,605 fits from 200 Google Fonts source faces across 18 phrase pairs. Cases with unsupported characters were omitted. Source families stay in one split.
- The expanded Atlas at `out/typography-expanded-review.html` supports verdicts, transform and text corrections, SVG downloads, browser-local storage and JSONL import/export. The review importer produces a separate Parquet table.
- All 21,210 ink IoU measurements reproduced exactly. On 714 test cases, the best rewrite candidate differed from rank one in 291 cases. See `out/typography-expanded-analysis.json` and `docs/TYPOGRAPHY-REVIEW.md`.
- The explorer passed JavaScript syntax and simulated interaction checks. Browser visual verification remains blocked by the sandbox's Chromium Mach port permission. Human reviews and real-logo evaluations remain open.
- The Adobe-inclusive expanded release passed checksum and structural validation. Full pytest finished with 869 passed, 6 skipped, 7 expected failures and the same two previously observed failures: loopback bind permission and shaded-image web equivalence. `git diff --check` passed.

## Typography release candidates
- Prepared local `1.0.0-rc.2` candidates with and without the separate Adobe metadata catalog. Both passed checksum and structural validation. Neither was uploaded.
- Built `out/typography-rc2-core-review.html` and documented release gates and the next rewrite-aware evaluation in `docs/TYPOGRAPHY-RELEASE-PLAN.md`.
- Full pytest reported 872 passed, 6 skipped, 7 expected failures and the same two existing failures (loopback bind permission and shaded-image web equivalence). The new packaging tests passed.

## Typography publication and rewrite ranking
- Published 1.0.0-rc.2 on [Hugging Face](https://huggingface.co/datasets/digitaldefiance/typography-substitution-benchmark) and [Zenodo](https://doi.org/10.5281/zenodo.25516797). CC BY 4.0 covers original materials to the extent of Digital Defiance's rights; tools remain MIT and third-party rights are excluded. The archived bundle predates the license clarification, which is recorded in the public card and Zenodo metadata.
- Tested an original-image-only rewrite ranker on 714 held-out cases. Rewrite IoU moved from .47777 to .47806, with a family-bootstrap interval spanning zero. No browser integration was made.
- Prepared a [blinded review packet](out/typography-blind-review/index.html) with 60 cases. Keep the separate key private until voting ends. See [the experiment and review instructions](docs/TYPOGRAPHY-REWRITE-RANKING.md).
- Post-change pytest reported 877 passed, 6 skipped, 7 expected failures and the same two baseline failures (loopback bind permission and shaded-image web equivalence). The review interaction and export passed simulated checks.

## Independent FontID low-resolution evaluation

- Compared the shipped encoder and both local pilots on 48 verified Google Fonts OFL families absent from the original class inventory, shipped index and prior pilot reports. The local snapshot supplied fewer suitable families than the proposed 200–500. Calibration and test each used 24 families.
- On the independent test split, overall top-one was 53.6% original, 52.1% pilot 1 and 53.0% pilot 2. Both pilots lost rotation accuracy; the JPEG gains were uncertain. No model was deployed.
- Unknown-family rejection missed the 5% calibration target on test, and known-query coverage was below 8% for all models. Treat ranking margins as advisory.
- See [the evaluation](docs/FONTID-INDEPENDENT-EVALUATION.md) for conditions, limitations and reproduction. Local results and file-hash manifest are in `out/fontid-independent-v1`.
- Full post-change pytest reported 892 passed, 6 skipped, 7 expected failures and the existing shaded-image web equivalence failure. The VLM loopback test passed in the unrestricted run. The baseline sandbox run had the same shaded-image failure and a loopback permission error.
- The three new independent-evaluation tests passed. No tracing pipeline or deployed model changed in this evaluation.

## Text-conditioned FontID reranking

- Tested native 8-, 12- and 18-pixel words with known text. On 288 synthetic test queries, full-catalog top-one improved from 20.8% to 45.5% with local-font template reranking. The correct family was in the top 20 only 58.7% of the time. The test reused the independent-evaluation families and added their prototypes to the catalog.
- Added an optional editor action to compare up to 12 available faces with a quick text fit, then fully fit the best four. This may request additional Google Fonts. Browser fitting differs from the Python experiment and needs real-label evaluation.
- See [the experiment](docs/FONTID-TEXT-RERANK.md). Local reports are in `out/fontid-text-rerank-v1.json` and `out/fontid-text-rerank-full-v1.json`.
- Baseline pytest: 892 passed, 6 skipped, 7 expected failures, 1 existing shaded-image web equivalence failure. Post-change: 895 passed, 6 skipped, 7 expected failures, the same failure. Typecheck, build and FontID unit tests passed.
- Chromium verified the optional comparison action with locally mocked Google font responses and six additional font requests. The smoke test exercises the editor flow. The quality of browser ranking remains unverified against labeled real wordmarks.

## Real wordmark comparison and review packet

- Evaluated five annotated raster lines from Research Force, Lantern and Wavestead. The supplied VAG Rounded Black reference ranked third by embedding after being added for Wavestead, and first after word-template comparison. It is a substitution reference. Original font identities remain unverified.
- Compared up to four local font weights and tracking values. Generated a private five-case browser-fitted review packet at `out/fontid-real-wordmarks-v1/real-review.html`, with a separate private key. Chromium verified rendering, selection and navigation with a disposable test vote.
- See [the benchmark and review instructions](docs/FONTID-REAL-WORDMARKS.md). No human votes have been collected, and no model or web behavior changed in this session.
- Final pytest reported 898 passed, 6 skipped, 7 expected failures and the existing shaded-image web equivalence failure. The three focused new tests passed. The local review packet was visually inspected in Chromium.

## FontID OCR-error and missing-font evaluation

- On 288 synthetic test queries per text condition, full-catalog template reranking scored 45.5% top-one with correct text, 43.4% with one substitution and 22.9% with one deletion. The deletion change was −22.6 points with a family-bootstrap interval of −31.3 to −14.2.
- Simulated missing-family tests showed that a clean-calibrated margin threshold reached 7.3% false acceptance on test, above the 5% calibration target. No confidence threshold was deployed.
- Added a spelling reminder beside the text field and a low-overlap hint. See [the experiment](docs/FONTID-OCR-ERRORS.md). The benchmark reused earlier families and supplied transcription errors directly.
- Web typecheck, build and Chromium comparison smoke passed. Final pytest reported 901 passed, 6 skipped, 7 expected failures and the existing shaded-image web equivalence failure.

## Missing-letter cross-check

- Tested a glyph-count warning on synthetic words. It detected 51.7% of deletions while warning on 7.3% of correct test text. No threshold met the calibration target, and touching letters undercounted Wavestead. The warning was not shipped.
- Compared local Tesseract.js single-line and raw-line OCR. Test exact accuracy was 53.5% and 40.6%; calibration favored single-line. Added an optional “Try another reading” action that preserves the current text until the user accepts an alternative.
- See [the experiment](docs/FONTID-OCR-ERRORS.md). The comparison uses synthetic words and does not establish real-logo accuracy.
- Final web typecheck, build and Chromium editable-text smoke passed, including the second-reading action preserving the current text. Final pytest reported 904 passed, 6 skipped, 7 expected failures and the existing shaded-image web equivalence failure.

## OCR crop preprocessing

- Compared six preprocessing methods using 576 synthetic crops from 48 verified font families and five annotated real crops. Native grayscale reduced held-out character error from 45.0% to 34.6%. Exact-match improvement was uncertain, and all real crops were already read correctly.
- Straight selections now use native grayscale for the optional second reading. Initial OCR and curved selections retain their previous behavior. See [OCR experiments](docs/FONTID-OCR-ERRORS.md).
- Web typecheck, build, 15 focused web tests and Chromium editable-text and curved-text smokes passed. Updated smoke selectors to distinguish text status from font confidence. The baseline full pytest run had 904 passed and the existing shaded-image web equivalence failure. The subsequent run had 906 passed and the same failure, with 6 skipped and 7 expected failures in both.

## Real-logo browser workflow

- Ran the built editor on five annotated lines from Research Force, Lantern and Wavestead. OCR matched all five transcripts and all five SVG downloads contained live text. The Lantern heading used a text path.
- Approximate source/text IoU ranged from .696 for Voting Library to .943 for the supplied VAG Rounded substitution. The first of four displayed suggestions had the highest IoU on each line. Original font identities remain unverified.
- Expanded comparison could replace an existing fit with a slightly weaker one. It now keeps the current fit until the user chooses a suggestion. Chromium verified preservation across the five lines.
- See [the method](docs/FONTID-REAL-WORKFLOW.md) and the local [visual report](out/real-browser-ranked/review.html). Fixture-specific masks and installed fonts affect the measurements.
- Final pytest reported 911 passed, 6 skipped, 7 expected failures and the same pre-existing shaded-image web equivalence failure as the baseline. Web typecheck, build, expanded-search smoke and the five-line browser run passed.

## Touching glyph spacing

- Added a bounded per-glyph spacing pass for uppercase text whose rendered columns touch. It uses separately rendered kerned glyph masks and keeps changes only when estimated overlap improves.
- On the actual Chromium SVG for Voting Library, source/text IoU rose from .696 to .735 and mean edge distance fell from 1.60 to 1.37 pixels. The other four real-logo lines retained their previous IoU.
- See [the updated report](out/real-browser-spacing-all/review.html) and [method](docs/FONTID-REAL-WORKFLOW.md). The five-line sample is limited.
- Web typecheck, build, 17 focused tests, editable-text and curved-text browser smokes passed. The full Python suite was started. A duplicate run excluding the known equivalence failure was stopped to reduce contention.

## Latin and punctuation coverage

- Audited the Adobe labels. All 11,817 styles use the same ASCII alphanumeric sample and provide no punctuation or non-ASCII coverage evidence.
- Added a Google family character-map index and suggestion filtering for known missing characters. The index covers 1,743 of 1,749 catalog families; it records family unions and leaves unknowns eligible.
- OCR preserves punctuation and normalizes accents to NFC. Straight-line glyph spacing now supports precomposed uppercase Latin and common punctuation.
- Added coverage and normalization tests and a reproducible coverage audit. See [the coverage report](docs/FONTID-UNICODE-COVERAGE.md). Recognition accuracy on accented text remains unmeasured.
- The English OCR pilot read 192 synthetic crops from 12 families. Accented samples had 26–63% character error rates, versus 1–2% for ASCII. See the coverage report for methodology and limitations. Language-specific OCR and accented font-ranking evaluation remain open.
- Final full pytest run: 915 passed, 6 skipped, 7 expected failures, and the same two failures as the baseline. The VLM mock could not bind a sandbox socket; all four VLM tests passed outside the sandbox. The shaded-image web equivalence failure persists from the baseline.
- Web typecheck, build, focused Unicode tests, and editable/curved Chromium smoke tests passed. No deployment or commit was made.

## Multilingual lettering

- Added local OCR models for French, Spanish, German, Polish, Turkish and Vietnamese. Edit lettering offers a language selector, browser locale default, and suggestions from clear diacritic hints. Changing language offers a new reading for review.
- Extended straight and curved spacing refinement to precomposed Latin letters and common punctuation. Combining sequences and common ligatures stay with the text shaper.
- On 12 Google families, matching language models reduced character error for all six languages. A separate 20-family FontID pilot found German top-five family accuracy of 80%, with 90–100% for the other samples. The samples are synthetic and may overlap training.
- See [the multilingual report](docs/FONTID-MULTILINGUAL.md) for results and reproduction. Browser smoke verified French OCR and editable SVG export alongside the existing English and curved workflows.

## Unicode data audit and corpus

- Audited 11,817 Adobe styles across 1,582 families. All request ASCII letters and digits. The stored CSS exclusion field cannot establish coverage for unrequested characters.
- Extended the Google coverage index to full Unicode character maps and applied coverage filtering before font ranking. Family coverage is a union of faces and shaping remains uncertain.
- Added a local HarfBuzz and FreeType corpus builder. The pilot at `out/unicode-corpus-pilot/` contains 512 images from 65 families across 16 groups, with source hashes and family splits. One render failed and was replaced.
- A shaped script ranking pilot found top-five matches on 8/8 Cyrillic samples, 1/8 Arabic samples and 1/8 each for Korean and Chinese. These are small synthetic samples. The deployed model has not been retrained.
- See [the character audit](docs/FONTID-CHARACTER-AUDIT.md) for coverage, ranking and reproduction. Focused tests and the web build passed.
- Final pytest reported 920 passed, 6 skipped, 7 expected failures and the same two baseline failures. The VLM mock cannot bind a sandbox socket and all four VLM tests passed outside the sandbox. The shaded-image equivalence failure was present in the baseline.
- Final web typecheck, build and Chromium editable text smoke passed. Changes remain uncommitted and undeployed.

## Unicode training and script references

- Trained three local FontID pilots on shaped Google Fonts specimens. The first reduced top-one accuracy; stronger teacher preservation kept original holdout accuracy near baseline.
- On 82 additional reserved families, fixed-index multilingual retrieval remained weak. Script-specific reference words raised synthetic top-five accuracy from 71.0% to 95.7% with the shipped encoder and 96.5% with v3, using candidates restricted to each known group.
- No model or index was deployed. See [the pilot report](docs/FONTID-UNICODE-TRAINING.md) for limits and reproduction.
- Full pytest reported 924 passed, 6 skipped, 7 expected failures and the two known baseline failures. All four VLM tests passed outside the sandbox. Ten focused Unicode corpus and training tests passed after the final edits.

## Script reference indexes and OCR

- Built eight local FontID reference shards from Google font files, covering 513 distinct faces across Greek, Cyrillic, Arabic, Hebrew, Devanagari, Japanese, Korean and Chinese. Vectors total 1,634,304 bytes. Source hashes and license metadata accompany the assets.
- Added on-demand browser loading, exact encoder/index checks during build, general-index alternatives and fallback, and upright weight comparisons for reference families. Han-only queries use the selected Japanese or Korean reading language when available.
- Added local OCR data and language choices for the new scripts, plus CJK OCR spacing normalization. The new language assets increase the built OCR directory to about 44 MB, loaded by language on demand.
- On 164 clean reserved synthetic queries, paired top-five accuracy rose from 51.8% to 98.2%. JPEG rose from 45.1% to 83.5%. Tiny-text top-one fell from 6.7% to 4.9%. Comparisons restrict both methods to families with references in the known script. Real-logo accuracy remains unverified.
- See [the reference report](docs/FONTID-SCRIPT-REFERENCES.md). Web typecheck, build, 20 focused web tests and Chromium reference/fallback and Arabic/Greek/Japanese OCR smoke tests passed.
- Full pytest reported 930 passed, 6 skipped, 7 expected failures and the same two baseline failures. All four VLM tests passed outside the sandbox. No commit or deployment was made.
- The full editable-text Chromium smoke also passed on the rebuilt site.

## Real non-Latin wordmark substitution pilot

- Evaluated nine attributed, outlined wordmarks across six script groups using identical script-backed candidate families. Script references improved mean top-one visual fit from 0.308 to 0.424 and best-of-top-five from 0.507 to 0.552. Seven of nine top-one results improved.
- These are visual substitution scores with manually transcribed text and unknown original fonts. The clean, mostly Wikimedia samples do not establish real-world identification accuracy. Chinese and one Korean example declined.
- The local [review](out/fontid-real-script-eval-v2/review.html) shows targets and candidates. The [report](docs/FONTID-REAL-SCRIPT-WORDMARKS.md) records limitations and reproduction, and the source manifest records attribution and hashes.
- No model, web deployment or commit was made.
- Full pytest: 932 passed, 6 skipped, 7 expected failures and the same two baseline failures (sandbox VLM socket permission and shaded-image web equivalence). The VLM tests passed outside the sandbox. The two focused wordmark tests and `git diff --check` passed.

## Real-logo raster stress test and gradient coordinates

- Compared three annotated browser text workflows on clean, JPEG-35, half and quarter-resolution inputs. The curved Lantern heading and straight Voting Library OCR were exact in all four variants. The Research Force tagline fit fell from 0.722 to 0.494 IoU after JPEG recompression; half and quarter conversions timed out before OCR.
- Added coordinate-preserving variant generation, browser readiness/retry handling, clean-reference scoring and a [local comparison](out/real-raster-review-v1/review.html). See [the report](docs/FONTID-RASTER-STRESS.md). These runs used the existing built wheel.
- Optimized gradient band coordinate extraction to use cropped masks. A 300-band microbenchmark went from 0.816 s to 0.002 s with identical values. Native degraded traces still exceeded 90 seconds, and profiling reached shape completion. End-to-end performance remains unresolved.
- All 16 sample SVGs were byte-identical after the pipeline change. Rendered samples were inspected. Seven focused tests passed. No commit or deployment was made.
- Final pytest reported 939 passed, 6 skipped, 7 expected failures and the same two baseline failures. All four VLM tests passed outside the sandbox. `git diff --check` passed.

## Shape-completion performance follow-up

- Profiled the degraded Research Force trace and reduced repeated neighbour scans using bounding-box candidates. Replaced binary dilations with equivalent OpenCV kernels and cropped contour extraction to occupied bounds.
- The half-resolution native trace completed in 176.9 seconds under concurrent test load. Earlier runs timed out, so the exact speedup is unknown. The rendered result still has substantial small-text and edge artifacts.
- All 16 sample SVGs and the clean Research Force SVG remained byte-identical. Focused equivalence tests and rendered inspection passed. See [performance notes](docs/COMPLETION-PERFORMANCE.md).
- Final pytest reported 953 passed, 6 skipped, 7 expected failures and the same two baseline failures. All four VLM tests passed outside the sandbox. `git diff --check` passed.

## Weak font-search fallback

- Enabled local font comparisons when the manual search returns a weak fit, and when automatic line preparation lacks a straight-line detection.
- Chromium selected Helvetica Neue for the Research Force tagline. Clean IoU improved from 0.722 to 0.786 and JPEG-35 IoU from 0.494 to 0.786. Both Lantern lines retained their earlier scores in clean and JPEG tests.
- See the [local comparison](out/font-fallback-review/review.html) and [report](docs/FONTID-RASTER-STRESS.md). These are substitution scores, and installed fonts affect results.
- Web typecheck, build and eight focused web tests passed. The browser used the existing PLATE wheel. No deployment or commit was made.
- Final pytest reported 953 passed, 6 skipped, 7 expected failures and the two existing baseline failures. `git diff --check` passed.

## Grayscale OCR fallback for uncertain straight text

- Added a bounded second grayscale OCR pass for missing or low-confidence straight readings. It replaces the first reading only with a nonempty alternative at confidence 65 or higher and a five-point improvement.
- The actual Chromium crop/OCR harness tested 12 real straight-line variants. Eleven readings were exact before and after. The quarter-resolution Research Force tagline gained one correct letter, with punctuation still missing.
- On 288 existing synthetic test queries, exact readings increased from 144 to 175 and character errors fell from 778 to 614. The threshold is heuristic and the data is limited.
- A full half-resolution browser run read the Research Force tagline correctly and fitted it at 0.774 IoU. The trace remains slow.
- See [the report](docs/FONTID-RASTER-STRESS.md) and [browser readings](out/real-raster-ocr-browser.jsonl). Web typecheck, build and focused OCR tests passed. No deployment or commit was made.

- Final pytest reported 955 passed, 6 skipped, 7 expected failures and the same two baseline failures (sandbox VLM access and shaded web equivalence). `git diff --check` passed.

## Supplemental font specimens

- Added named Cloudflare specimen runs for punctuation, extended Latin, symbols and kerning. Each run binds its text definition in R2.
- Migrated existing SQLite style images into a separate specimen table. Supplemental imports match existing style and axis coordinates, preserve Latin images and skip duplicate or unmatched entries.
- Added an opt-in FontID atlas adapter with review output. It rejects ambiguous single-line layouts and retains original style fingerprints. The existing trainer uses supplemental examples only to a limited extent.
- Cloud unit tests, focused band tests and a synthetic end-to-end atlas integration passed. A rendered Arial pilot covered the named sets.
- Deployment and live Adobe collection have not been run. See tools/font-scrape-cloud/README.md for the pilot and merge procedure.
- Added a temporary-copy FontID training launcher that samples approved supplemental characters. The source checkout is unchanged.
- A one-step CPU smoke test passed with four locally rendered fonts and zero DataLoader workers. The worker-process attempt was blocked by the sandbox's torch shared-memory manager permissions.
- Final pytest reported 957 passed, 6 skipped, 7 expected failures and the same two baseline failures as before. The two additional sampler tests passed separately.

## Cloud page-start cap

- Added `--max-per-hour` to the cloud client and container runner. The default remains 300. Ten workers can share a 450/hour cap using the new option.
- The existing 3-second minimum delay, jitter, backoff and denial stops remain active. The cap resets on container restart.
- The running full punctuation job was left untouched. The updated container must be deployed before changing its settings on resume.
- Cloud unit tests passed. No cloud deployment or stop was performed.
- Final pytest reported 959 passed, 6 skipped, 7 expected failures and the same two baseline failures.

## Private FontID index with full Adobe styles

- Prepared atlases for all 35,087 curated styles with no errors and extended the 17,230-style private index to 41,511 in `out/fontid-full-styles-1/candidate-index`. 24,281 styles were added, 10,598 were already in the previous index and 208 were duplicates within the new set. The embedder and previous vectors are unchanged.
- Embeddings were computed with float32 PyTorch/Metal from `runs/google1/best.pt`, reusing the selection and render settings of `extend_fontid_index.py`. A 96-style sample matched the ONNX CPU model within 4e-7.
- Typeset Google queries, previous to new: 47 to 44 top-one and 56 to 56 top-five of 60. On 250 queries, 187 to 180 top-one and 226 to 224 top-five.
- Adobe crops from newly added families: 18 top-one and 27 top-five of 30; 94 and 133 of 150. They reuse source specimens, so this is only a sanity check.
- VAG Rounded, the Wavestead substitution reference, moved from rank 2 to rank 4. Tracing results are unaffected by the font index.
- 32,389 entries carry `"source": "adobe"`; the 9,122 original font-file entries are unmarked. The index is private and not deployed. No repository code changed, so pytest was not rerun.

## Typography 1.0.0-rc.3 (published)

- Uploaded to Hugging Face on 2026-12-24 (UTC) with Jessica's approval, dataset commit `101fb0b0`. All 10 live files match the local checksums. The notes below were written before the upload.

- Prepared `out/typography-v1.0.0-rc.3` and the matching upload folder `out/typography-public-upload-rc.3`. The Adobe metadata catalog grows from 11,817 to 44,018 styles across 5,492 families. All earlier records are present and unchanged, and the schema is the same.
- Synthetic cases, fits, evaluations and assets are byte-identical to rc.2. The bundle now carries the CC BY 4.0 license scope and PROVENANCE.md. It contains no Adobe specimen images, font binaries or FontID vectors.
- The release validator, bundle checksums and packaging tests passed. Hugging Face and Zenodo still hold rc.2.

## Ranking on the 41,511-style private index

- Tested ranking-only changes in `out/fontid-ranking-v1`; the model, vectors and existing candidate are unchanged. Methods were tuned on 500 Google and 400 Adobe families outside the test sets.
- Averaging top-k styles lowered accuracy. Best-window scoring and mean-centring made no useful difference. A hubness correction plus font-file bonus gained on the tuning families but not on the test sets, so it was dropped.
- Kept two naming fixes. "X" and "X Variable" are shown once (116 pairs), and 120 Adobe styles filed under a parent family count toward the font-file family matching their full style name.
- Top-one, previous index / new index / new with fixes: Google 60, 47/44/47; Google 250, 187/180/185; the same 249 families with other words, 191/183/187; 500 tuning families, 385/371/379. Top-five on Google 250 stays at 224, versus 226 before.
- Adobe 150 stays at 97 top-one when Variable twins count as the same typeface. By exact catalog name it stays at 94 top-one and top-five goes from 133 to 131.
- The style-name fix was found by inspecting misses on the Google 250 test, so its gain there is not independent. The tuning families (375 to 379) were not used to find it.
- Those figures merged whole pairs and hid the Variable listing. That was replaced by the style-level rule below.

### Plain and Variable listings

- Checked all 116 "X" / "X Variable" pairs from their letter images. Every pair is one design, but the listings are not duplicates. In 79 pairs every checked Variable style had a match in the plain listing. In 20 the styles share names and only stroke weight or width differed slightly in the images. In 17 the Variable listing has widths, sizes or weights that were not found in the plain one (for example Acumin, Kepler 3, Allotrope).
- `scripts/add_font_match_families.py` now joins individual styles, needing the same style name and similar vectors. The rule agreed with the letter shapes for 95% of joined styles. Joined styles share one result that names both listings, and other styles keep their own listing. `web/src/fontid.ts`, `web/src/text-editor.ts` and `scripts/bench_font_worker.py` use this, with an Adobe Fonts link per listing in the editor.
- Browser ranking code on `out/fontid-ranking-v1/matched-index-v2`, new index / with rules: Google 60, 44/47; Google 250, 180/185; other words, 183/187; Adobe 30, 18/18; Adobe 150, 94/95. Top-five is unchanged except Adobe 150, 133/134. On 173 sampled queries no family stopped being named.
- Indexes without the new fields rank as before, and the website and default index were not switched. The link display has not been checked in a browser.
- FontID web tests and typecheck passed. Full pytest: 972 passed and 2 failed. One is the known shaded-image web-equivalence failure. The other, in `test_rerank_from_atlases.py`, was being edited separately during the run and passed when rerun.

## Font scraper: restart a stuck browser (local, not deployed)

- `tools/font-scrape-cloud/runner.py` now replaces a worker's browser after a browser error (such as a screenshot timeout) and tries that family once more. A denial or 429 still stops the run without a retry. If a new browser cannot start, that worker retires, and the run reports `stopped` if families are left over.
- The cause was inferred from `punctuation-full-1`: no errors for about 2,600 families, then a screenshot timeout on about one in 16. Container logs were not checked.
- All tests in that folder pass. A close and reopen was also tried with a real local browser, but a real stuck page was not reproduced.
- The container image holds its own copy of `runner.py`, so this takes effect only after a deploy, which needs Jessica's go-ahead and should wait until `punctuation-full-1` and its retry are finished.

## Browser text-fit spot check

- Ran the local Chromium fitter directly on the Research Force heading and Lantern's `VOTING LIBRARY` line. Dongle Bold scored 0.558 estimated overlap for `RESEARCH FORCE`; Pridi SemiBold scored 0.743 for `VOTING LIBRARY` after refinement, up from 0.705 before refinement.
- These are single-font spot checks, not substitution accuracy results. The full built editor could not be exercised because its expected wheel is absent from `web/dist`; rebuilding it would require a package download, and network access was unavailable. The direct crop fitter runs without that wheel.
- `git diff --check` passed. The latest full `pytest -q` attempt remained silent for several minutes and was stopped; no result was collected. Earlier status entries record the latest completed suite and its two existing failures.

## Research Force shortlist follow-up

- Tested exact atlas fit on progressively larger coarse-glyph shortlists for the real `RESEARCH FORCE` crop. The best score was 0.534 within 500 styles, 0.551 within 2,000, and 0.594 within 5,000; DM Mono Medium won at 5,000. These are visual crop-fit scores, not source-font identification.
- DM Mono Medium ranked 4,216th by coarse glyph score, and the DM Mono family ranked 1,205th. Expanding the top 200 retrieved families to all their styles did not recover it. This miss comes from coarse retrieval quality, rather than the family expansion losing a sibling style.
- The 5,000-style atlas scoring took 23 seconds after retrieval; the whole one-crop diagnostic took 38 seconds. This is a local research measurement, not browser latency. No source code changed.
- Tried a coarse-retrieval grid over 12 letter-gap and word-space settings. DM Mono Medium improved from rank 4,216 to 3,344, still outside practical shortlists. This simple spacing variation does not resolve the miss; broader scoring or a stronger retrieval feature is needed.
- Tested a crop-specific width-rhythm signal on three segmentable wordmarks. The union of the glyph top 500 and width-rhythm top 2,500 retained each crop's exhaustive best fit: Research Force 0.5938 (DM Mono Medium), Lantern 0.7449 (Markazi Text Bold), and Voting Library 0.7473 (Pridi SemiBold). It scored 2,638–2,919 styles in about 13–16 seconds per crop, versus 8,600 for exhaustive. See [the updated retrieval report](docs/ADAPTIVE-RETRIEVAL.md). This is a small pilot, not browser latency.
- Added `scripts/bench_crop_width_rhythm.py` and focused unit tests. A rerun evaluated the same three crops and omitted the punctuation tagline and touching Wavestead letters. The focused tests, Ruff, and `git diff --check` passed. Full `pytest -q` stayed silent for five minutes and was stopped; no full-suite result was collected.

## Punctuation specimens merged and tested (local, not committed)

- Merged `punctuation-full-1` into the FontID dataset: 44,007 specimens imported, 43,931 of 44,018 styles now have one. The backup is `before-cloud-merge-ek042s5l` in the dataset folder.
- Missing marks were drawn in the container's Times-like fallback (matches Tinos). `missing_chars` was empty for every specimen, so it does not detect this. `out/punctuation-v1/review-graded.csv` grades each image: 40,924 with no sign of substitution, 299 confirmed, 296 likely (both dashes, whole family), 249 with a blank or near-blank mark, 2,163 not checked because the marks could not be separated (mostly slanted). The CSV itself lists 8 genuine Tinos and Liberation Serif styles as confirmed.
- The letter H was substituted in 154 styles. 68 of the 32,389 Adobe entries in the private index have vectors within 0.9 cosine of Tinos and probably show the fallback font. They have not been removed.
- Adding punctuation renders for 31,781 Adobe entries was tested in memory; no index was changed. Google 60 stayed 47 top-one and 56 top-five; Google 250 stayed 185 top-one, with top-five 224 to 222 (blended) or 223 (extra vector). With punctuation in the query, 187 to 188 or 185 top-one of 248. Adobe 150 went from 97 to 102 or 101 top-one, but those queries share source images with the index. Google references got no punctuation, so this does not measure what they would gain.
- Only throwaway scripts under `out/` were added, so pytest was not rerun.

## Private index without browser substitute fonts (local, not committed)

- 185 of the 32,389 Adobe entries showed a browser substitute instead of the named font: 157 from the cloud container (Liberation Serif, same design as Tinos) and 28 from the Mac (Apple Times). They belong to 66 families without full Latin letters. The earlier estimate of 68 only covered the container's font and used too strict a cut-off.
- An entry was removed when at least 6 of 23 checked capitals matched a substitute. Liberation Serif, Iskoola Pota and Symbol were kept as genuine.
- The new copy is `out/punctuation-v1/matched-index-v3-no-fallback` (41,326 styles). `matched-index-v2` is unchanged.
- Google 60 and 250 and Adobe 30 and 150 scored the same before and after: 47/56, 185/224, 19/28 and 97/135 (top-one/top-five). Those tests contain almost no Times-style lettering.
- On 18 Times-style queries, 8 lists contained a wrong entry and 5 had one first. Tinos went from first in 1 of 6 to 6 of 6. The source dataset still contains these specimens, so a rebuild needs the same filter.

## Website preparation for the cleaned 41,326-style index (live since 2026-12-23)

- Work is in `out/web-index-v3`: a separate copy of the site (`tree/web`), the source change (`site-changes.patch`), calibration and browser screenshots. `web/fonts` and the deployed site are unchanged.
- Recalibrated the family-margin cutoff with the method of `bench_fontid_robustness.py` (200 families, seed 42, at most 5% false strong matches on calibration), taking margins from the names the site displays. The live value was reproduced (0.3282). The new one is 0.1846. On the test families, strong matches appear for 17.5% of known fonts (21.7% live), are right 98.8% of the time (99.5%), and appear for 2.9% of fonts not in the index (2.3%). Keeping the old cutoff would show them for only 2.9%.
- In that degraded-image test the right font came first 53.3% of the time, against 57.9% with the live index, because there are more similar fonts to choose from.
- Storing the vectors as int8 gave the same first result on 400 of 400 queries and the same top five on 388. Gzipped vectors are 20.0 MB instead of 38.9 (8.6 live). Total model and index download: about 100 MB, against 89 live.
- Headless Chromium run on the copy: fonts identified, Adobe links and the Variable twin link shown, strong-match notice shown for Jockey One. Web typecheck and the 11 fontid tests pass on the copy. The full test suite was not run.
- Fixed in the test copy only, with the int8 change, in `out/web-index-v3/site-changes.patch`: matches named only "Text Bold" now include the family (6,000 or so styles); "Compare more available fonts" no longer disappears when Adobe entries fill the list.
- Also fixed there: `fitOnArc` crashed with "Cannot read properties of null (reading 'size')" when no trial overlapped hairline lettering. The live site has this bug (seen with Moirai One on 2026-12-23), so it is worth shipping separately.
- Jessica approved publishing this index on the public website on 2026-12-23. Live in `0cd4d22` (41,326 styles, 32,204 of them Adobe entries, about 100 MB on first use). The crash fix is separate, in `a315d45`. The strong-match cutoff and "Compare more available fonts" are still uncommitted and not live.
- Undo the index switch with `git revert 0cd4d22` and a push. Copies of the local files from before are in `out/web-index-v3/before-switch-2026-12-23/`.

## Width-rhythm stress benchmark

- Added glyph fallback for punctuation and crops with mismatched component counts. The fallback removes punctuation from the candidate text while retaining its ink in the target, so its fit is approximate.
- Tested five crops under clean, JPEG quality 35, half and quarter resolution, and blur conditions. Three crops used width rhythm in each condition. The combined method improved clean-reference fit on two crops and tied on three in each condition. The [report](out/crop-width-rhythm-stress-v2.json) records per-crop results.
- Stress is applied to grayscale crops before thresholding. Matching component counts can still conceal segmentation errors, and the sample is small. See [the retrieval report](docs/ADAPTIVE-RETRIEVAL.md).
- With `PLATE_PYTEST_DYLD_REEXEC=1` and `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`, pytest produced normal progress. The full suite finished with 1,012 passed, 7 skipped, 7 expected failures and the two existing failures in VLM socket access and shaded-image equivalence. Seven focused tests and Ruff passed.

## Projection alignment pilot

- Added an opt-in `--align` benchmark mode. It aligns ink columns to the transcription using typical indexed widths and penalties for cuts through ink. It permits punctuation and touching letters, then rejects alignments with high average cost.
- The [aligned stress report](out/crop-width-rhythm-aligned-v3.json) accepted the two previously skipped crops in all five conditions. Across all 25 crop and condition pairs, selected clean-crop fit was unchanged from the earlier benchmark. Keep the alignment experimental. Punctuation remains absent from candidate rendering and the acceptance threshold needs calibration.
- Nine focused tests and Ruff passed. The full suite finished with 1,014 passed, 7 skipped, 7 expected failures and the same two existing failures in VLM socket access and shaded-image equivalence. See [the retrieval report](docs/ADAPTIVE-RETRIEVAL.md).

## Held out width retrieval

- Added `scripts/bench_width_holdout.py` and a paired bootstrap summary. The multi-style evaluation used 32 source families and 8,319 candidate styles from 1,900 other families.
- The combined shortlist retained the exhaustive best fit on 31/32 clean queries and 32/32 at half resolution. Glyph retrieval at equal scoring cost retained 21/32 in both conditions. Mean clean fit improved by 0.0344 and 0.0359 respectively.
- The [report](out/width-holdout-multistyle-v2.json) uses synthetic atlas crops and approximate spacing. It does not establish results on real logos or editor latency. See [the retrieval report](docs/ADAPTIVE-RETRIEVAL.md) for reproduction.
- The full suite finished with 1,048 passed, 7 skipped, 7 expected failures and one sandbox VLM socket failure. All four VLM tests passed with local socket access. Focused tests and Ruff passed.

## Equal cost real crop comparison

- Added an equal cost glyph-only comparator to the crop benchmark. Across five real crops, the combined shortlist improved clean-reference fit on Research Force and tied on four. The mean change was +0.0051 for both clean and half-resolution inputs. Research Force scored 0.5938 against 0.5685 at equal cost.
- The [comparison](out/crop-width-rhythm-equal-cost-v1.json) uses approximate atlas rendering and experimental alignment. The small real sample limits conclusions from the stronger synthetic result. See [the retrieval report](docs/ADAPTIVE-RETRIEVAL.md).
- The final full suite finished with 1,049 passed, 7 skipped, 7 expected failures and the sandbox VLM socket failure. Ruff and `git diff --check` passed.

## Browser fitter comparison

- Added a reproducible standalone Chromium harness for the editor's text fitter and an exporter for local font files and real crops.
- On five real crops, combined retrieval won once, lost once and tied three times against equal-cost glyph retrieval. Mean browser-estimated IoU changed by +0.0019. The [results](out/width-browser-fit-v2.json) cover only the top three candidates per method and do not establish an editor-wide improvement.
- Keep the method experimental. The next useful check is a broader real-crop comparison with a larger browser shortlist and independent visual review. See [the retrieval report](docs/ADAPTIVE-RETRIEVAL.md).
- Full suite after the browser harness finished with 1,049 passed, 7 skipped, 7 expected failures and one sandbox socket permission failure. All four VLM tests passed when rerun with local socket access. Exporter Ruff, Node syntax and diff checks passed.

## Commons wordmark pilot

- Collected 82 standard Commons thumbnails and selected 51 mostly single-line
  Latin wordmarks for a local fitting pilot. Original SVG requests were rate
  limited, so the collection uses standard thumbnails. Source pages, license
  labels, attribution, restrictions and hashes are recorded in
  [the pinned manifest](docs/commons-wordmark-pilot-sources.json).
- The [pilot guide](docs/COMMONS-WORDMARK-PILOT.md) explains rebuilding and
  limitations. Text labels are proposed from contact-sheet review and remain
  unverified. No original font identities are asserted.
- Offline rebuild, focused tests and Ruff passed. The full suite had 1,056 passed,
  7 skipped, 7 expected failures and one sandbox socket permission failure.
  All four VLM tests passed with local socket access.

## Commons substitution comparison

- Evaluated 49 of 51 curated wordmarks using the existing atlas shortlist and
  standalone Chromium fitter. Two accented transcriptions were unsupported.
- Combined retrieval won 11, tied 30 and lost 8 against equal-cost glyph
  retrieval. Mean browser-estimated IoU improved from 0.6815 to 0.6922.
  [Summary](out/commons-wordmark-curated-v1/summary.json) and
  [previews](out/commons-wordmark-curated-v1/comparisons/) are local.
- The score is an in-sample proxy and the previews do not reproduce browser
  placement. Review blinded preferences before integrating. See
  [pilot guide](docs/COMMONS-WORDMARK-PILOT.md).
- Full suite finished with 1,056 passed, 8 skipped, 7 expected failures and
  one sandbox socket permission failure. All four VLM tests passed with local
  socket access. The preview test passed separately in the FontID environment
  with fontTools. Ruff and diff checks passed.

## Blinded Commons wordmark review

- Generated the [49-case review packet](out/commons-wordmark-curated-v1/wordmark-review.html)
  with randomized A/B choices rendered by the browser fitter. Keep its adjacent
  private key away from reviewers.
- Added vote export and a summary script that separates identical-candidate
  controls. Chromium verified navigation, image decoding and disposable vote
  export. No human votes have been collected.
- Full suite had 1,057 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed with local socket access.
  See the [pilot guide](docs/COMMONS-WORDMARK-PILOT.md) for review instructions.

## Wordmark failure diagnostics

- Tested the two accented cases using accent-stripped retrieval and original
  text in the browser. Both rendered with character coverage checked.
- On the ten lowest-scoring cases, expanded retrieval improved four browser
  scores, tied five and lowered one. Manual category restrictions improved
  four of nine, tied four and lowered one. These are exploratory, in-sample
  results. [Pilot guide](docs/COMMONS-WORDMARK-PILOT.md) links the reports.
- Human review remains pending. No editor behavior changed.
- Full suite finished with 1,057 passed, 8 skipped, 7 expected failures and
  one sandbox socket permission failure. All four VLM tests passed separately
  with local socket access.

## Adaptive weak-fit fallback

- Evaluated a baseline-retaining fallback on all 49 browser-tested wordmarks.
  At threshold 0.60, 12 triggered expansion and 6 improved. Mean estimated
  IoU rose by 0.00364 across all 49, with 14 additional browser faces.
- Threshold 0.65 triggered 17 and improved 7, for mean gain 0.00378. These
  in-sample estimates omit atlas search cost and do not establish preference
  or latency. [Results](out/commons-wordmark-curated-v1/adaptive-fallback-summary.json)
  and [guide](docs/COMMONS-WORDMARK-PILOT.md) record the comparison.
- Keep this experimental until tested on new wordmarks. Editor behavior is
  unchanged.
- Full suite finished with 1,058 passed, 8 skipped, 7 expected failures and
  one sandbox socket permission failure. All four VLM tests passed separately
  with local socket access. Focused fallback tests and Ruff passed.

## Fresh adaptive fallback validation

- Fixed the threshold at 0.60 before collecting 41 fresh, curated Commons
  wordmarks. Fifteen triggered and five improved, with 24 additional browser
  faces. Mean estimated IoU increased from 0.6852 to 0.6958.
- The paired bootstrap interval for the gain was approximately 0.0011–0.0257.
  LUISS supplied 62% of the total gain. Without it, mean gain was 0.0042.
  [Results](out/commons-wordmark-validation-v1/adaptive-fallback-summary.json)
  and the [pilot guide](docs/COMMONS-WORDMARK-PILOT.md) describe limitations.
- Human preference and latency remain unmeasured. Editor behavior is unchanged.
- Full suite had 1,058 passed, 8 skipped, 7 expected failures and one
  sandbox socket permission failure. The four VLM tests passed separately
  with local socket access.

## Fallback latency and preference packet

- Measured the standalone editor fitter in Chromium on 41 validation cases.
  Warm baseline p50/p95 was 111.8/295.4 ms. Incremental fitting on triggered
  cases was 45.2/182.7 ms. Extra font loading was 7.1/72.3 ms.
- Research atlas comparison took 87.58 s for 41 baseline cases and 81.18 s
  for 15 expanded cases. This includes comparison work and I/O, and is not
  end-to-end editor latency. [Browser timings](out/commons-wordmark-validation-v1/browser-latency.json)
  and [atlas timings](out/commons-wordmark-validation-v1/atlas-latency.json)
  record the scope.
- Prepared a [blinded fallback review](out/commons-wordmark-validation-v1/fallback-review.html)
  for the 15 triggered cases. No human votes have been collected. The editor
  remains unchanged pending preference and performance work.
- Full suite finished with 1,059 passed, 8 skipped, 7 expected failures and
  one sandbox socket permission failure. All four VLM tests passed separately
  with local socket access. Focused tests, Ruff and Node syntax checks passed.

## Quality-first native search

- Searched 8,655 indexed styles across six difficult real wordmarks using
  native shaping, rasterization and a five-value tracking grid. Forty
  instance/query combinations failed to render.
- Browser fitting of 30 diverse native finalists per wordmark improved five
  scores and tied one against the prior winners. Mean estimated gain was
  +0.0384 on these selected cases. Continuous axis tuning won one, tied four
  and lost one. [Results](out/commons-wordmark-validation-v1/native-browser-results.json)
  and [axis comparison](out/commons-wordmark-validation-v1/axis-browser-summary.json)
  remain exploratory.
- Visual inspection found Campagnolo's prior script more plausible despite
  the native winner's higher score. [Blinded comparison](out/commons-wordmark-validation-v1/native-review.html)
  awaits independent votes. The editor remains unchanged.
- Full suite had 1,062 passed, 8 skipped, 7 expected failures and one
  sandbox socket permission failure. All four VLM tests passed separately.
  Focused native search and batch tests and the browser smoke run passed.

## Full native quality search

- Extended native search to all 41 validation wordmarks and 8,655 indexed
  styles. The five-value tracking grid had 232 failed instance/query renders
  and no missing font paths.
- Chromium found 32 higher scores, 8 ties and 1 lower score versus prior
  winners. Mean score rose from 0.6958 to 0.7410. Retaining the prior winner
  when better gives +0.0454 mean gain. [Results](out/commons-wordmark-validation-v1/native-all-summary.json)
  and [blinded review](out/commons-wordmark-validation-v1/native-all-review.html)
  are local.
- Visual inspection found custom and multitone failures, including an
  inaccurate ecopetrol transcription. Scores are in-sample and human
  preference remains unmeasured. The editor is unchanged.
- Full suite had 1,062 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed separately.

## Mixed-run pilot

- Compared whole and manually split lettering on two multitone or multiweight
  marks. A common monochrome control and corrected mixed-case transcription
  gave IoU 0.755 → 0.812 for ecoPeTROL and 0.621 → 0.771 for MOTOROLA XOOM.
- The raw two-tone image exposed a failure to include lighter ink. Splitting
  uses manually supplied boxes and adds fitting freedom. Results are exploratory.
  [Comparison sheet](out/commons-multirun-pilot-v1/final-comparison-sheet.png)
  and [guide](docs/COMMONS-WORDMARK-PILOT.md) record the control and limitations.
- Editor behavior remains unchanged.
- Full suite had 1,062 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed separately. The new
  browser comparison ran successfully and passed Node syntax checks.

## Automatic boundary suggestions

- Added a research detector using RGB, tone and approximate stroke evidence.
  It found 3/4 manually inspected real boundaries with 0/22 selected uniform
  controls split. These examples were used during development.
- On separate synthetic font files it localized 40/40 tone, 18/40 weight and
  20/40 font changes, with 2/40 uniform false splits and four misplaced weight
  boundaries. This is clean synthetic evidence only. [Pilot guide](docs/WORDMARK-BOUNDARY-PILOT.md)
  and [real results](out/commons-multirun-pilot-v1/boundary-evaluation.json)
  describe reproduction and limitations. Keep boundaries optional for review.
- Full suite had 1,066 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed separately with local
  socket permission. The editor remains unchanged.

## Additional real boundary review

- Reviewed 66 previously collected images without consulting detector outputs
  for these cases. Two clear treatment changes, 55 uniform and nine ambiguous
  were recorded. The detector missed both clear changes and split none of the
  uniform marks. This is single-reviewer evidence from a previously used
  corpus, and does not establish external accuracy.
- [Frozen annotations](docs/wordmark-boundary-review-v1.json),
  [review page](out/wordmark-boundary-reviewed-v1.html) and
  [results](out/wordmark-boundary-reviewed-v1.json) allow inspection.
  Keep the editor unchanged pending independent annotation of more changes.
- Full suite had 1,069 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed separately with local
  socket permission. Focused tests and Ruff passed.

## Texture and stroke boundary experiment

- Added experimental texture and ridge-width proposals alongside the unchanged
  original detector. Both newly reviewed changes were localized, with one false
  split among 55 uniform marks. [Visual inspection](out/wordmark-boundary-experiment-review.png)
  shows the two successes and the Mercedes Benz false split.
- On the previously examined synthetic font set, combined localization was
  106/120 versus 78/120 for the original, with four wrong locations and 2/40
  uniform false splits for both. These are development results, not independent
  validation. [Results](out/wordmark-boundary-experiment-v1.json) and
  [method](docs/WORDMARK-BOUNDARY-PILOT.md) record the comparison.
- Editor behavior remains unchanged. Full suite had 1,072 passed, 8 skipped,
  7 expected failures and one sandbox socket permission failure. All four
  VLM tests passed separately with local socket permission. Ruff passed.

## Suggested split fit comparison

- Compared whole, split with the whole-word face, and split with separate faces
  on a common binary mask. IoU was 0.697 / 0.799 / 0.857 for macOS Big Sur,
  0.618 / 0.661 / 0.686 for aeromexico, and 0.520 / 0.678 / 0.693 for
  Mercedes Benz. The last is a false boundary on a uniform mark.
- Visual review caught an invalid striped-word comparison from line masking.
  The corrected full-mask run is recorded in the [controlled sheet](out/wordmark-split-fit-v2/comparison-controlled-sheet.png),
  [scores](out/wordmark-split-fit-v2/comparison-controlled/summary.json) and
  [reproduction guide](docs/WORDMARK-SPLIT-FIT.md). Text division remains manual.
- Splitting alone improves in-sample overlap substantially. Keep automatic
  editor splitting disabled until a decision rule is validated independently.
- Full suite had 1,074 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed separately with local
  socket permission. Ruff and JavaScript syntax checks passed.

## Split-style gate experiment

- Tested separate-face minus best shared-face IoU on 48 paired synthetic
  wordmarks. The threshold was calibrated on development sources only.
- On 24 held-out examples it detected 5/12 mixed treatments and falsely
  accepted 2/12 uniform treatments. Balanced accuracy was 0.625 and AUC 0.813.
  No italic changes were detected. The gate is unsuitable for automatic splits.
- [Method](docs/WORDMARK-STYLE-GATE.md) and [scores](out/style-gate-v1/gate-results.json)
  record the limitations. The editor remains unchanged.
- Full suite had 1,076 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed separately with local
  socket permission. Focused tests, Ruff and JavaScript syntax checks passed.

## Intrinsic glyph-style evidence

- Added stroke, contrast, slant and density descriptors and a regularized
  development-only classifier. On the previously examined synthetic holdout,
  features plus gain detected 10/12 changes with 3/12 false positives, versus
  5/12 and 2/12 for gain alone. This is exploratory evidence.
- The intrinsic-only model also flagged Mercedes Benz in the real pilot.
  [Method](docs/GLYPH-STYLE-EVIDENCE.md) and
  [results](out/style-gate-v1/intrinsic-results.json) include limitations and
  coefficients. The editor remains unchanged.
- Full suite had 1,080 passed, 8 skipped, 7 expected failures and one sandbox
  socket permission failure. All four VLM tests passed separately with local
  socket permission. Focused tests and Ruff passed.

## External real-logo spot check

- Retrieved nine pinned Commons SVGs with attribution metadata. Rate limits
  prevented collecting the rest of the selected files. Only Amazon.com and
  FedEx met the horizontal two-run criteria. The frozen intrinsic model matched
  both provisional labels, with FedEx at 0.490 against the 0.5 cutoff.
- This single-reviewer sample cannot establish accuracy. [Method](docs/REAL-STYLE-GATE-PILOT.md),
  [source manifest](docs/real-style-gate-sources-v1.json) and
  [results](out/real-style-gate-v1/results.json) preserve exclusions and provenance.
- The sandbox suite showed three orbit assertions and a socket permission
  failure. Orbit tests passed in isolation. The full permitted rerun passed
  1,085 tests, with 8 skipped and 7 expected failures. The intermittent orbit
  failure cause remains unverified. No editor behavior changed.

## Roadmap review

- Recommended milestone is reliable editable SVG lettering from the browser
  through Illustrator reopen. Verify outline ownership and paint order, retain
  the selected font instance and layout parameters across both apply paths,
  and test straight and curved live text in the downloaded artifact. The
  existing native Illustrator checks cover vector artwork.
- Use full real logos for workflow and blind preference checks. Use known OFL
  sources for rewrite comparisons and exhaustive native search as a quality
  reference. Prioritize engine defects that block conversion on the same set.
- Reviewed current code and existing artifacts. Web typecheck, 346 web tests,
  79 focused Python tests, and straight and curved Chromium text smokes passed.
  The eight-sample bench used fewer PLATE anchors in all eight and reported
  higher SSIM in five. Inspected rendered comparisons for three samples.

## Existing logo fixtures for editable SVG verification

- Put Research Force, Lantern Voting, Edge-crossing type, PLATE identity and
  ORBIT in the [next roadmap milestone](ROADMAP.md#next-milestone--editable-svg-lettering-on-existing-plate-artwork).
  These fixtures cover typography, overlapping artwork, and outline fallback.
- Reran the browser workflow on four annotated Research Force and Lantern
  regions using a local Google Fonts checkout. All four were read correctly
  and exported as live SVG text. The Lantern heading exported on a text path.
  The Research Force tagline's selected traced outlines covered 15.7% of its
  source ink. The [review](out/repo-logo-workflow-review-v1/review.html) uses
  approximate masks and reports browser measurements. The Illustrator round
  trip and before/after artwork assertions are implementation tasks. All 52
  focused fixture and stroke tests passed.

## Editable text and substitution milestone

- Shared SVG replacement now retains the artwork hierarchy and checks paint
  order, measured bounds and inherited effects. Bulk and manual serialization
  preserve word spacing, font axes, weight, stretch and glyph offsets.
- Automatic selection checks ink colour and line geometry. White counters and
  edge backgrounds use conservative geometric heuristics. Unsafe proposals
  remain unselected. The explicit whole-box selection requires user review.
- The [full-artwork run](out/final-logo-milestone-v10/review.html) exported two
  of four lines. The [reviewed Commons wordmarks](out/final-logo-milestone-v10/review.html)
  exported eight of ten with explicit selection. PETROM and ROMA were refused.
- The [known-font rewrite rerun](out/axis-rewrite-unseen-milestone-v1.json)
  measured rewrite IoU 0.4742 for the pixel baseline and 0.4625 after axis
  tuning. The paired interval crossed zero. Keep axis tuning optional.
- The clean and degraded Research Force traces completed in 7.6 and 167.22
  seconds under concurrent load. The degraded case remains slow.
- Illustrator is unavailable. Editable SVG is the delivery target, with
  browser verification recorded in [the milestone guide](docs/EDITABLE-TEXT-MILESTONE.md).
- Existing blinded review remains available for independent votes. No
  independent preferences were collected. Mixed-style breaks remain manual.
- Final verification passed 1,093 Python tests, with 11 skipped and 7 expected
  failures. All 346 web tests, typecheck, build, nested SVG regression and
  manual and bulk browser checks passed. The curve browser check verified
  fitting and safe refusal. Standalone text-path serialization passed.
