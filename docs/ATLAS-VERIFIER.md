# Atlas-Composited Adobe Font Verifier & Open-Source Handoff

Private local pipeline that identifies which Adobe font best matches a cropped
logo/wordmark, visually verifies the pixel fit, and hands off the top verified
atlas to open-source Google/OFL static and variable-font substitutes—**without**
creating `.ttf`/`.otf` files, draft font clones, or redistributed outlines.

All Adobe-derived caches, indexes, and overlays remain local under `out/` until
counsel reviews terms and rights (see [TYPOGRAPHY-RELEASE-PLAN.md](TYPOGRAPHY-RELEASE-PLAN.md)).

## Architecture

1. **Stage 1 — FontID embedding shortlist**  
   Embeds the cropped wordmark against the `41,511`-style index in
   `out/fontid-full-styles-1/candidate-index` (`35,035` styles have raster
   atlases; `32,321 / 32,389` Adobe styles).
2. **Stage 1.5 — Compact typographic descriptor fusion (`scripts/build_atlas_descriptors.py`)**  
   A **6.90 MB** compressed numeric cache (`out/atlas-rerank-v2/descriptors.npz`,
   `35,086 / 35,087` atlas styles, built in `73.1s`) storing per-glyph
   width/height ratios, continuous ink density, median horizontal stem width,
   and 6 global vertical/spacing ratios. Reranks FontID's wider `embed_pool=800`
   in milliseconds, keeps `keep_embed=25` FontID anchors, and adds optional
   global descriptor rescue (`global_desc=10`) across all 35k styles.
3. **Stage 2 — Atlas-composited word & glyph verifier (`scripts/rerank_from_atlases.py`)**  
   Slices the recognized characters directly from local `A–Z`/`a–z`/`0–9`
   `.g.png` + `.json` glyph strips on a shared baseline, sweeps coarse-to-fine
   tracking plus multi-word `space_scale`, and scores with word NCC, soft
   Gaussian edge overlap, aspect-ratio penalty, and punctuation-tolerant
   per-glyph alignment. Writes red/blue pixel overlay sheets for inspection.
4. **Stage 3 — Open-source substitute handoff (`scripts/logo_to_opensource.py`)**  
   Passes the top verified Adobe atlas into `scripts/typographic_space.py`
   (`out/typographic-space-google-v1`, `8,655` Google/OFL styles) to return
   **balanced** (`0.5`), **layout** (`0.85`), and **style** (`0.15`) substitutes,
   plus optional Google variable-font ranking via `--variable-space`.

## Measured results

### 1. Same-specimen ablation (`150` degraded novel-word queries vs `41,511` styles)
Queries: `Harbor`, `Ledger`, `LANTERN` at 12px/18px JPEG q45 with shifted
tracking across 25 Adobe families. *(Measures compositor/retriever robustness,
not out-of-source generalization.)*

| Pipeline | `K` | Recall | Family Top-1 | Family Top-5 | Exact Style Top-1 | 18px Recall / Top-1 / Top-5 |
|---|---:|---:|---:|---:|---:|---:|
| Raw FontID | 30 | 24.0% | 4.7% | 8.0% | 2.7% | 36.0% / 6.7% / 12.0% |
| FontID `K=30` + Atlas | 30 | 24.0% | 18.0% | 24.0% | 14.0% | 36.0% / 28.0% / 36.0% |
| FontID `K=60` + Atlas | 60 | 29.3% | 20.0% | 26.7% | 17.3% | 41.3% / 30.7% / 38.7% |
| **Fused `K=60` + Atlas** | **60** | **64.7%** | **45.3%** | **62.0%** | **39.3%** | **89.3% / 66.7% / 85.3%** |

### 2. True out-of-source validation (`264` FreeType `.ttf`/`.ttc` queries → `32,389` Adobe styles)
22 clean Latin macOS system fonts rendered via Pillow/FreeType (`Harbor`,
`LANTERN`, `VOTING LIBRARY`, `18px`/`36px` × tracking `0.00`/`+0.14`, JPEG q55),
zero shared font files or rasterizers (`out/atlas-rerank-oos-v5-valleys/`):

| Slice | Pipeline | Recall | Top-1 | Top-5 |
|---|---|---:|---:|---:|
| **Overall (`n=264`)** | Raw FontID (`K=60`) | 62.1% | 13.6% | 36.0% |
| **Overall (`n=264`)** | FontID `K=60` + Atlas | 62.1% | 26.5% | 43.2% |
| **Overall (`n=264`)** | **Fused `K=60` + Atlas** | **81.1%** | **33.3%** | **53.0%** |
| `18px` balanced (`n=132`) | Raw FontID (`K=60`) | 46.2% | 4.5% | 15.9% |
| `18px` balanced (`n=132`) | **Fused `K=60` + Atlas** | **68.2%** | **24.2%** | **43.9%** |
| `36px` balanced (`n=132`) | Raw FontID (`K=60`) | 78.0% | 22.7% | 56.1% |
| `36px` balanced (`n=132`) | **Fused `K=60` + Atlas** | **93.9%** | **42.4%** | **62.1%** |
| `tr=0.00` (`n=132`) | **Fused `K=60` + Atlas** | **78.0%** | **31.8%** | **47.7%** |
| `tr=0.14` (`n=132`) | **Fused `K=60` + Atlas** | **84.1%** | **34.8%** | **58.3%** |

*(Fixed an earlier tracking-height confounding bug in `bench_out_of_source.py`
where `18px` only received `tr=0.00` and `36px` only received `tr=0.14`.)*

Key low-resolution / tight-tracking findings:
- Sharpening/deblurring hurts FontID at `18px` (`R@60`: `0.515 → 0.364`).
- Multi-threshold projection fallback `(200, 170, 145, 120, 95)` in
  `_extract_alnum_spans()` lifted `tr=0.00` span extraction from `36.4% → 89.4%`
  at `18px` and `54.5% → 77.3%` at `36px`.
- Interior kerning-valley splitting (`_split_touching_spans`, `ratio <= 0.65`)
  splits touching kerning pairs (`LA`, `VO`, `TI`, `rn`), lifting `tr=0.00` span
  extraction to **`100.0%` (`66/66`) at `18px`** and **`97.0%` (`64/66`) at `36px`**
  and lifting `tr=0.00` shortlist recall from `72.0% →` **`78.0% (+6.0pp)`**
  (`36px tr=0.00` recall `89.4% →` **`93.9%`**, tied with `tr=0.14`).
- Whole-word global fallback without per-glyph rhythm was too noisy to help.
- In Stage-1.5 shortlist ablation (`n=264`), `per_family=1, keep_embed=20`
  strictly outperformed `per_family=2, keep_embed=25` on every slice
  (`all 0.723 → 0.735`, `18px 0.598 → 0.614`, `36px 0.848 → 0.856`,
  `tr=0.00 0.689 → 0.705`, `tr=0.14 0.758 → 0.765`). Keeping `per_family=2` as
  default when exact style rank matters.

### 3. Real-logo visual checks (local, original authorship unverified)

| Logo crop | Top verified Adobe atlas | Fit | FontID rank | Top balanced Google/OFL substitute |
|---|---|---:|---:|---|
| `RESEARCH FORCE` | `Inter Variable / Regular` | 0.964 | #3 | `Inter Tight Regular` (0.08), `Inter Regular` (0.09) |
| `INDEPENDENT RESEARCH. ON THE RECORD.` | `Polymath Regular` | 0.547 | #171 | `TASA Orbiter Regular` (0.25), `Valley Sans Regular` (0.25) |
| `LANTERN` | `Henriette Compressed Bold` | 0.855 | #6 | `Farro Bold` (0.25), `Farro Medium` (0.30) |
| `VOTING LIBRARY` | `YoonA Meolijeongche Bold` | 0.869 | #4 | `Barlow Bold` (0.22), `Gothic A1 Black` (0.23) |
| `Wavestead` | `VAG Rundschrift D Regular` | **0.935** | #3 | `Nokora ExtraBold` / `Baloo Bhai 2` (layout); `Dongle Bold` (style 0.17) |

On `Wavestead`, `VAG Rundschrift D Regular` (`fit=0.935`) matches the owner's
supplied `VAG Rounded` reference family and cleared `#2` (`Atyp Kido Variable /
Bold`, `0.818`) by `+0.117`.

## Offline Adobe → Free OFL Table & Typographic Classification

- **126-feature Adobe typographic space** (`scripts/classify_atlas_styles.py`):
  `out/adobe-typographic-space-v1` (`35,055 / 35,087` Adobe styles, `9.10 MB`,
  built in `33.25s`).
- **OFL-only category classifier** (`out/typographic-classifications/ofl-category-model.json`):
  L2-regularized multinomial logistic model trained strictly on Google Fonts OFL
  (`5,633` styles / `894` families, zero Adobe data).
  - **5-fold family-grouped CV:** **95.86%** (`Serif ↔ Sans Serif`: **99.16%**).
  - **Variable OFL index (`584` fonts):** **98.47%** agreement (`322/327`);
    backfilled all `119` blank categories (including `32/32` uncategorized
    `noto serif *` / `geist serif` families → `variable-finder.html?category=Serif`
    grew from `70 → 105`).
  - **Adobe screenshot transfer (`35,055` styles):** **94.47%** agreement
    (`2,288/2,422`) on overlapping catalog families.
- **Offline SQLite substitution table** (`scripts/build_adobe_to_ofl_table.py`):
  `out/adobe-to-ofl-table/adobe_to_ofl.sqlite` (`35,055` styles → top-5 static
  Google/OFL + top-3 variable OFL, `77.2 MB`, Latin-clone deduped, **97.87%**
  category match rate). Browse locally at `out/adobe-to-ofl-table/summary.html`
  or query via `python3 -m scripts.build_adobe_to_ofl_table lookup "Futura PT"`.
- **In-editor public OFL matcher:** `web/src/crop-descriptors.ts` +
  `Match free variable fonts here` in `web/src/text-editor.ts` (100% OFL,
  zero Adobe data, zero second tab; verified end-to-end by
  `web/smoke/inline-variable-match.mjs`).

## Quickstart (single command)

```sh
python3 -m scripts.match_logo \
  --image /path/to/logo.png --text "YOUR TEXT" \
  --out out/my-logo-result
```

Runs Stage 1–3, attaches precomputed classification tags + substitutes from
`out/adobe-to-ofl-table/adobe_to_ofl.sqlite` when present, auto-optimizes
variable-font axes + pixel overlays when the local Google Fonts OFL `.ttf`
files are accessible, and writes a self-contained `report.html` with copy-paste
CSS `font-variation-settings`.

## Usage (individual steps)

Build the compact descriptor cache once:
```sh
python3 -m scripts.build_atlas_descriptors \
  --atlas-dir out/fontid-full-styles-1/atlases \
  --out out/atlas-rerank-v2/descriptors.npz --workers 6
```

Run end-to-end on a logo crop:
```sh
python3 -m scripts.logo_to_opensource \
  --index out/fontid-full-styles-1/candidate-index \
  --atlas-dir out/fontid-full-styles-1/atlases \
  --descriptors out/atlas-rerank-v2/descriptors.npz \
  --google-space out/typographic-space-google-v1 \
  --variable-space out/typographic-variable-index-full \
  --image /path/to/logo.png --text "YOUR TEXT" \
  --out out/my-logo-result
```

For low-resolution (`≤18px`) crops, pass `--shortlist 80 --embed-pool 1600
--global-desc 20` to trade a modest runtime increase for higher recall.

Run focused tests:
```sh
python3 -m pytest -q tests/test_rerank_from_atlases.py \
  tests/test_atlas_descriptors.py tests/test_logo_to_opensource.py
```

## Active variable-font axis optimization (`scripts/optimize_logo_axes.py`)

Running bounded Powell axis optimization across the 584-font Google OFL
variable index (`top=3`, `shortlist=8`, `evaluations=60`, **19.0s** total,
`out/logo-to-opensource-v3-varopt.json`):

| Logo crop | Verified Adobe atlas | Best variable font | Default → Optimized | Fitted axes |
|---|---|---|---:|---|
| `RESEARCH FORCE` | `Inter Variable / Regular` | `roboto flex` | `0.216 → 0.165` | `wght=355`, `wdth=105.5`, `GRAD=6.4`, `opsz=12.7` |
| `INDEPENDENT RESEARCH. ON THE RECORD.` | `Polymath Regular` | `wix madefor display` | `0.335 → 0.279` | `wght=474` |
| `LANTERN` | `Henriette Compressed Bold` | `anek telugu/latin/tamil` | `0.508 → 0.374` | `wght=562`, `wdth=95.8` |
| `VOTING LIBRARY` | `YoonA Meolijeongche Bold` | `roboto flex` | `0.580 → 0.215` | `wght=694`, `wdth=55.4`, `GRAD=81.5`, `opsz=12.7` |
| `Wavestead` | `VAG Rundschrift D Regular` | `bricolage grotesque` | `0.509 → 0.350` | `wght=737`, `wdth=92.9`, `opsz=77.9` |

On `VOTING LIBRARY`, continuously tuned `roboto flex` (`0.215`) beat all
8,655 static Google styles (`Barlow Bold` `0.221`, `Gothic A1 Black` `0.225`).

Pixel-overlap verification directly against the 5 real-logo crops after
adding Latin-vector deduplication (`L1 < 0.012`), symmetric `terminal_flare`
gating, and optional `--catalog web/fonts/google-catalog.json` Serif category
gating (`scripts/render_varopt_overlays.py` →
`out/logo-to-opensource-v7-varopt-overlays/varopt-overlays.png`):

| Logo crop | Best pixel-verified variable font | `ncc` | `soft` | Pixel score | Note |
|---|---|---:|---:|---:|---|
| **`VOTING LIBRARY`** | **`anek latin`** | 0.923 | 0.956 | **0.920** | Up from `0.891`; beat Adobe #1 atlas (`0.869`) |
| **`Wavestead`** | `tilt warp` (`XROT=-9.0`) | 0.839 | 0.918 | **0.856** | Beat descriptor winner `bricolage grotesque` (`0.699`) |
| **`LANTERN`** | `grenze` *(plus `kreon` `0.684`, `libre caslon condensed` `0.679`)* | 0.747 | 0.871 | **0.756** | `+0.117` over v3 (`0.639`); all 3 true Google serifs |
| **`RESEARCH FORCE`** | `google sans` (`opsz=18, wght=431, GRAD=-15`) | 0.745 | 0.885 | **0.755** | Beat descriptor winner `roboto flex` (`0.662`) |
| `INDEPENDENT RESEARCH. ON THE RECORD.` | `tasa orbiter` (`wght=406`) | 0.337 | 0.537 | 0.340 | Thin wide-tracked tagline |

Key takeaway: descriptor-space axis tuning + Latin deduplication + Serif
category gating forms a fast, clean shortlist generator, **and final
pixel-overlap reranking is essential** (it flipped the winner by `+0.07` to
`+0.16` on actual logo pixels).

## Known limitations
- `out/typographic-variable-index-full` indexes all **584** eligible Google Fonts OFL variable fonts (replacing the earlier 128-font sample); static distances (`0.08–0.25`) remain tighter than default-axis variable distances (`0.22–0.57`) until axes are actively optimized per target.
- Exact uppercase matches among near-clone grotesks (`Helvetica`, `Helvetica
  Neue`, `Avenir Next`, `Arial`) remain ambiguous without additional context.
- Descriptor extraction and pixel verification skip glyphs outside `A–Z`,
  `a–z`, `0–9` (punctuation dots are ignored during per-glyph alignment).
- All Adobe-derived artifacts remain private/local until legal review.
