# Glossy pencil and chain benchmark

Added at Jessica's request on 2026-11-19. This owner-provided JPEG looks like simple
logo artwork, but exposes automatic palette collapse, unrecovered shading and
wavy boundaries. This is a **new diagnostic**, not a reclassification of the
previous engine audit or a claim that automatic recovery is fixed.

Input, provenance, references and exact recipe are in
[`samples/fixtures/gemini_pencil_chain/`](../samples/fixtures/gemini_pencil_chain/README.md).
The source is kept byte-identical. The independent clean reconstruction and the
supplied Gemini redesign are explicitly separate from automatic converter outputs.
Jessica confirmed that the alternate's shapes differ: the JPEG remains authoritative
for geometry, proportions and placement. The alternate only suggests construction techniques.
Jessica reviewed the delivered clean SVG on 2026-11-19 and called it a good result.
It is the accepted **visual** reference for this case; it remains an image-specific
reconstruction, not an exact original-authoring oracle or automatic PLATE output.

```sh
DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/python scripts/bench_gemini_pencil.py
```

Open `out/gemini-pencil-benchmark/comparison.html` for source, native variants,
VTracer, clean redraw and Gemini alternate. Full results with configurations:
[`baseline.json`](../samples/fixtures/gemini_pencil_chain/baseline.json).

## Initial measurements

Native engine revision `ba69edb`, no pipeline edits. Lower profile error and
waviness are better. Profile RMSE is in RGB code values (0–255), averaged equally
over three named regions. Wobble is the largest standard deviation among the
**present** horizontal edges; coverage is shown because a missing edge must not
be mistaken for perfect smoothness.

| Output | Objects | Gradients | SSIM | Gradient profile RMSE | Max straight-edge wobble (px) | Min edge coverage |
|---|---:|---:|---:|---:|---:|---:|
| PLATE default | 21 | 0 | .9432 | 139.655 | .249 | 0% |
| PLATE max | 21 | 0 | .9437 | 139.498 | .551 | 0% |
| PLATE smooth | 18 | 0 | .9437 | 139.650 | .284 | 0% |
| PLATE source-sampled palette | 99 | 0 | .9641 | 8.644 | .332 | 100% |
| Plain VTracer control | 303 | 0 | .9694 | 12.097 | .193 | 100% |
| Independent clean redraw | 51 | 14 | .9568 | 5.316 | .0011 | 100% |

The source's four straight edges have wobble .009–.022px. Default/max/smooth
discard most cyan and gold even though global SSIM is .94: the large white
background makes that number insufficient. An explicit palette restores colour
but does not recover gradients. The redraw improves edge regularity and supplies
editable gradients, while its lower overall SSIM reveals geometry/shading
differences. It is **not an automatic PLATE improvement** or a fidelity winner.

## Re-measured with navy-safe linear band consolidation (2026-12-27)

Added `_consolidate_nondark_bands()` in `src/plate/stages/gradient.py`:
greedily merges adjacent non-dark (`luma >= 45`), non-flat (`ind_rmse >= 0.010`),
unclaimed shading bands (`Lab dE <= 24.0`) whose union fits a smooth **linear**
gradient (`resid <= min(grad_max_residual, 0.65 * flat_rmse)`, `span >= 15 RGB`).
Strictly excludes dark outlines (`navy`) and preserves radial gradient cores
(`logo_orbit_wordmark`).

| Output | Objects | Gradients | SSIM | Gradient profile RMSE |
|---|---:|---:|---:|---:|
| **PLATE default** | **85 → 77** | **1 → 8** | **.9628 → .9641** | 8.410 |
| **PLATE max** | **85 → 77** | **1 → 8** | **.9634 → .9646** | 8.433 |
| **PLATE smooth** | **69 → 64** | **0 → 12** | **.9650 → .9663** | 7.920 |
| **PLATE source-sampled palette** | **99 → 91** | **0 → 10** | **.9642 → .9657** | **8.642 → 8.312** |
| Plain VTracer control | 303 | 0 | .9694 | 12.097 |
| Independent clean redraw | 51 | 14 | .9568 | 5.316 |

## Re-measured with single-shape smooth gradient recovery (2026-12-27)

Added `_fit_single_shape_gradients()` in `src/plate/stages/gradient.py`: any
single non-background shape whose eroded interior carries a smooth colour ramp
(`flat_rmse >= 0.025`, `span >= 20 RGB`, `resid <= min(grad_max_residual, 0.55 * flat_rmse)`)
now receives a fitted linear/radial gradient even when it quantizes into fewer
than `grad_min_bands` shapes.

| Output | Objects | Gradients | SSIM | Gradient profile RMSE |
|---|---:|---:|---:|---:|
| **PLATE default** | 85 | **1 → 10** | **.9628 → .9639** | 8.410 |
| **PLATE max** | 85 | **1 → 10** | **.9634 → .9644** | 8.433 |
| **PLATE smooth** | 69 | **0 → 13** | **.9650 → .9661** | 7.920 |
| **PLATE source-sampled palette** | 99 | **0 → 6** | **.9642 → .9649** | 8.642 |
| Plain VTracer control | 303 | 0 | .9694 | 12.097 |
| Independent clean redraw | 51 | 14 | .9568 | 5.316 |

## Re-measured on current working tree (2026-12-26)

Running `scripts/bench_gemini_pencil.py` on the current working tree (no new
pipeline edits in this session; reflects earlier uncommitted changes in
`src/plate/{masks.py,stages/complete.py,stages/gradient.py,stages/order.py}`):

| Output | Objects | Gradients | SSIM | MAE | Gradient profile RMSE | Max straight-edge wobble (px) | Min edge coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| **PLATE default** | **85** | **1** | **.9628** | **1.921** | **8.410** | .361 | **100%** |
| PLATE max | 85 | 1 | .9634 | — | 8.433 | — | — |
| **PLATE smooth** (straight-run snapping + anchor guard) | **69** | 0 | **.9650** | **1.797** | **7.920** | .510 (`0.0000` on 2/4, `.073` on 3rd) | **100%** |
| PLATE source-sampled palette | 99 | 0 | .9642 | — | 8.642 | — | — |
| Plain VTracer control | 303 | 0 | .9694 | 2.708 | 12.097 | .193 | 100% |
| Independent clean redraw | 51 | 14 | .9568 | 2.224 | 5.316 | .0011 | 100% |

Per-region RMSE on `PLATE default`:
- `cyan_top`: **5.90** (≤10 goal met; beats VTracer `6.85`)
- `pencil_cap` (1 detected linear/radial gradient, 5 stops): **3.34** (≤10 goal met; beats VTracer `12.06`)
- `cyan_bottom`: **15.99** (above ≤10 goal; clean redraw `10.94`, VTracer `17.38`)

Diagnostic note: blindly raising `grad_step_de` to `28.0` and lowering
`grad_min_bands` to `3` merges the dark navy pencil body, chain, and cloud into
one 28-band component (`resid=0.1082`), so global threshold loosening was rejected.
Remaining visual/metric gaps: smooth gradient recovery for the cyan link and
gold wood cone (`resid=0.0633–0.0852`), straight-edge wobble (`0.183–0.361px` vs
`≤0.1px` goal), and a missing notch on the leftmost cyan link.

## What is measured

Definitions and source coordinates live in
[`scripts/bench_gemini_pencil.py`](../scripts/bench_gemini_pencil.py).

- **Shading fidelity:** source-vs-render row-mean RGB profiles in the cyan link's
  upper/lower straight bands and inside the pencil cap. Report profile RMSE and
  second-derivative error after a 0.7px Gaussian. These compare to actual JPEG
  shading; a flat fill cannot score perfectly merely by being smooth. Curvature
  error also responds to misplaced highlights and is not a pure banding metric.
- **Straight edges:** half-ink crossings in four fixed source-measured horizontal
  intervals. Keep subpixel positions; report standard deviation, peak-to-peak
  waviness, mean placement error and coverage. Missing/clipped crossings are
  explicitly missing, never zero-wobble passes. The measured coordinate convention
  is pixel-centre, so a path at integer SVG y typically crosses near y−0.5.
- **Curved edge:** local residual after a fixed 15-sample/cubic Savitzky–Golay fit
  on the middle link's lower-left arc. The interval starts at x=444 to exclude the
  separate cyan link. The source measures .054px; redraw .068px; palette trace
  .105px; max trace .209px. This local metric does not validate every curve.
- **Editability/fidelity:** actual SVG drawable, anchor, stroke and gradient counts,
  full-image fidelity and the exact native config. All output is rendered and
  inspected; the source and automatic SVGs remain available for review.

These intentionally separate colour fidelity from geometric smoothness. Tests
verify the metrics against missing edges, shifted straight edges, sine-wave
boundaries, flat fills and quantized ramps. Source hashes, genuine vector fills,
unique gradient references, generator determinism and the reference's straight
chain edges are also checked.

## Outstanding automatic-quality goals

The following remain unmet by the delivered automatic recipe; this addition does
not silently promote any existing strict expected failure or change bake-off weights.

1. Discover cyan/gold automatically despite the large near-white background and
   continuously varying colours. Preserve all seven terminal centres and four stars.
2. Recover editable smooth fills across palette boundaries. Aim for profile RMSE
   ≤10 in **each** measured interior region, alongside full-image fidelity. The
   current palette recipe's lower cyan band is 17.509; even the redraw is 10.941.
   A gradient count alone is insufficient.
3. Restore chain straight sections with full edge coverage, wobble ≤0.1px and mean
   placement error ≤1.5px, without moving corners or inventing hidden geometry.
   Use source-supported lines/arcs and over/under ordering, not blanket smoothing.
4. Validate the full outline, white openings and small details visually; passing
   these limited ROIs cannot certify the whole drawing. The Gemini SVG provides
   rounded-rectangle/stroke construction ideas but changes layout and drops a
   terminal, so it cannot supply an exact author-object contract.

No changes to `src/plate/`, presets, existing targets, VTracer, or bake-off scoring
were needed to register this case and deliver the separate clean reconstruction.
