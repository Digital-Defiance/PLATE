# Case Study: Closing Browser vs. Native CLI JPEG Parity (`research_force_logo.jpeg`)

**Date:** 2026-12-28  
**Fixture:** `samples/fixtures/research_force_logo.jpeg` (`1600 × 1200` real compressed logo JPEG, including a 2 px tagline `"INDEPENDENT RESEARCH. ON THE RECORD."` and tapering spine gaps)  
**Recipe:** `--preset smooth --set upscale=2` (`{ preset: "smooth", upscale: 2.0 }` in the browser worker)

---

## 1. The Historical Discrepancy

During the initial Pyodide Web Worker bring-up (`ROADMAP.md` § *Browser JPEG decoder parity*), PNG conversions in Chromium were **100% byte-identical** to the native CPython CLI, whereas JPEG conversions drifted noticeably:

- **Root cause:** CPython's prebuilt Pillow wheels link against **`libjpeg-turbo`** (ISO/IJG 6b integer/fast IDCT and chroma upsampling), whereas Pyodide's WASM Pillow build links against **IJG `libjpeg` 9** (which altered IDCT scaling and chroma fancy-upsampling).
- On chroma boundaries and 2 px dark lettering, IJG `libjpeg` 9 decoded 6–7.5% of pixels differently from `libjpeg-turbo`, fragmenting small regions during stage-1 Lab/coverage segmentation.

## 2. Measured Before vs. After (`smooth` + `2×`)

Evaluated on `samples/fixtures/research_force_logo.jpeg` with CairoSVG rendering at `1×` and `2×`:

| Runtime / Decoder Path | Shapes | Anchors | SSIM | Edge F1 | Smoothness | Wobble | Topology (extra / missing) | Byte-identical to CLI? |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | :---: |
| **Native CLI** (CPython Pillow + `libjpeg-turbo`) | **37** | **343** | **0.977210** | **0.999358** | 0.974818 | 0.003229 | **0 / 0** | Reference |
| **Pyodide Pillow** (WASM IJG `libjpeg` 9 — *before*) | 44 | 390 | 0.976842 | 0.998727 | 0.980163 | 0.002530 | 0 / 0 | No (`+7` shapes, `+47` anchors) |
| **Browser Worker + `createImageBitmap`** (*after*) | **37** | **343** | **0.977210** | **0.999358** | 0.974818 | 0.003229 | **0 / 0** | **Yes (`SHA-256` match)** |

Both tagline periods (`(640, 1091)` and `(965, 1091)`, peak sum `725 > 450`) and the spine V-apex dot (`2×` `(1142..1155, 1688..1699)`, min sum `96 < 300`) survive identically in both runtimes.

## 3. How It Was Solved Without Custom WASM Wheels

Modern browser engines (Chromium/Blink, Firefox/Gecko, WebKit) already ship **`libjpeg-turbo`** natively inside `createImageBitmap` and `OffscreenCanvas`—both available directly inside an ES Module Web Worker without touching the main thread:

1. **Exact raw pixel decode (`web/src/worker.ts`):** When the worker receives a `.jpg`/`.jpeg` buffer starting with the JPEG SOI marker (`0xFF 0xD8 0xFF`), `predecodeJpegWithBrowser()` decodes it via:
   ```ts
   createImageBitmap(blob, {
     colorSpaceConversion: "none",
     premultiplyAlpha: "none",
     imageOrientation: "from-image",
   })
   ```
   `colorSpaceConversion: "none"` matches Pillow's untransformed sample policy (`0` channel difference across `100.0000%` of the `1,920,000` pixels in `research_force_logo.jpeg`), while `imageOrientation: "from-image"` matches `ImageOps.exif_transpose()`.
2. **Lossless handoff with JPEG provenance (`src/plate/web.py`, `src/plate/imageio.py`):** The worker serializes the decoded bitmap to a lossless PNG buffer in memory and passes `source_is_jpeg=True` to `plate.web.convert_bytes()`, preserving `Loaded.is_jpeg = True` so JPEG auto-bilateral denoise (`level = 1`), `cfg.jpeg_edges`, and noisy-JPEG warnings behave identically to the CLI.
3. **Graceful error fallback:** Truncated or malformed `.jpg` uploads fail `createImageBitmap`, fall back to the raw bytes, and surface Python's recoverable `ImageLoadError` unchanged.

## 4. Regression Guards

- **Python unit parity:** `tests/test_cache_and_watch.py::test_browser_predecoded_jpeg_png_matches_native_cli_byte_for_byte`
- **Native logo quality pins:** `tests/test_research_force_logo.py`
- **End-to-end Chromium worker parity:** `web/smoke/jpeg-parity.mjs` (`SHA-256: 4e5bb8b33412f674b49827b02a04d3e8d7a70861e27b62c55cc699e75d01b062`)
