/**
 * Client-side partial typographic descriptor extractor (Canvas2D pixels -> 126-dim vector).
 *
 * Extracts scale-invariant measurements matching ``scripts/typographic_space.py``
 * strictly from the user's own detected lettering crop and text string, so
 * ``rankVariableFonts()`` in ``variable-space.ts`` can shortlist Google Fonts OFL
 * variable fonts directly inside the editor in <2 ms — with zero server calls
 * and zero Adobe data.
 */

import type { VariableSpaceIndex, VariableSpaceMeta } from "./variable-space.js";
import { parseVariableSpace } from "./variable-space.js";

const CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
const CHAR_TO_IDX = new Map<string, number>();
for (let i = 0; i < CHARS.length; i++) CHAR_TO_IDX.set(CHARS[i]!, i);

// Indices matching scripts/typographic_space.py FEATURES (126 dims)
const IDX_X_HEIGHT = 62;
const IDX_STROKE = 66;
const IDX_V_STROKE = 67;
const IDX_H_STROKE = 68;
const IDX_SLANT = 69;
const IDX_FLARE = 70;
const IDX_DENSITY = 71;

const LOWER_SHORT = new Set("acemnorsuvwxz");
const LOWER_TALL = new Set("bdfhklt");
// Diagnostic glyphs whose spatial moments fill dims 72..125 (matching typographic_space.py).
const DIAGNOSTIC = "ageRMOSno";
const DIAGNOSTIC_OFFSET = 72;

export interface CropDescriptorInput {
  /** Grayscale pixel luminance (0 = black, 255 = white) or inverted ink mask. */
  width: number;
  height: number;
  /** Row-major luminance array of length ``width * height`` (0 = ink, 255 = bg). */
  luma: Uint8ClampedArray | Uint8Array;
  /** Known or OCR-read text on this single line (used to label separated glyphs). */
  words: string;
}

export interface CropDescriptorResult {
  vector: Float32Array;
  measuredGlyphs: number;
  capHeightPx: number;
  terminalFlare: number | null;
  strokeRatio: number | null;
  density: number | null;
}

function median(values: number[]): number {
  if (!values.length) return NaN;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = sorted.length >>> 1;
  return sorted.length % 2 ? sorted[mid]! : 0.5 * (sorted[mid - 1]! + sorted[mid]!);
}

/** Extract horizontal ink spans [x0, x1) from a binary foreground mask, optionally splitting touching kerning pairs. */
export function extractGlyphSpans(
  mask: Uint8Array,
  width: number,
  height: number,
  expectedCount = 0,
): Array<[number, number]> {
  const colInk = new Uint32Array(width);
  for (let y = 0; y < height; y++) {
    const row = y * width;
    for (let x = 0; x < width; x++) {
      if (mask[row + x]) colInk[x] = (colInk[x] ?? 0) + 1;
    }
  }
  const spans: Array<[number, number]> = [];
  let inSpan = false;
  let start = 0;
  for (let x = 0; x < width; x++) {
    const has = (colInk[x] ?? 0) > 0;
    if (has && !inSpan) {
      inSpan = true;
      start = x;
    } else if (!has && inSpan) {
      inSpan = false;
      if (x - start >= 1) spans.push([start, x]);
    }
  }
  if (inSpan && width - start >= 1) spans.push([start, width]);

  const need = expectedCount - spans.length;
  if (expectedCount > 1 && need > 0 && spans.length > 0 && need <= Math.max(3, Math.floor(expectedCount / 2))) {
    const work = spans.slice();
    for (let k = 0; k < need; k++) {
      const medW = Math.max(3, median(work.map(([s, e]) => e - s)));
      let bestScore = -1;
      let bestIdx = -1;
      let bestX = -1;
      for (let idx = 0; idx < work.length; idx++) {
        const [x0, x1] = work[idx]!;
        const w = x1 - x0;
        if (w < 6) continue;
        const margin = Math.max(2, Math.round(0.18 * w));
        if (x0 + margin >= x1 - margin) continue;
        for (let x = x0 + margin; x < x1 - margin; x++) {
          let lp = 0;
          let rp = 0;
          for (let lx = x0; lx < x; lx++) if (colInk[lx]! > lp) lp = colInk[lx]!;
          for (let rx = x + 1; rx < x1; rx++) if (colInk[rx]! > rp) rp = colInk[rx]!;
          const denom = Math.min(lp, rp);
          if (denom <= 0) continue;
          const ratio = colInk[x]! / denom;
          if (ratio > 0.65) continue;
          const score = (w / medW) * (1 - ratio);
          if (score > bestScore) {
            bestScore = score;
            bestIdx = idx;
            bestX = x;
          }
        }
      }
      if (bestIdx < 0) break;
      const [s0, e0] = work[bestIdx]!;
      work.splice(bestIdx, 1, [s0, bestX], [bestX, e0]);
    }
    if (work.length === expectedCount) return work;
  }
  return spans;
}

function medianRunLengths(
  mask: Uint8Array,
  w: number,
  x0: number,
  y0: number,
  bw: number,
  bh: number,
  horizontal: boolean,
): number[] {
  const runs: number[] = [];
  if (horizontal) {
    const ya = y0 + Math.floor(bh / 3);
    const yb = Math.max(ya + 1, y0 + Math.floor((2 * bh) / 3));
    for (let y = ya; y < yb; y++) {
      let cur = 0;
      const row = y * w;
      for (let x = x0; x < x0 + bw; x++) {
        if (mask[row + x]) cur++;
        else if (cur > 0) { runs.push(cur); cur = 0; }
      }
      if (cur > 0) runs.push(cur);
    }
  } else {
    const xa = x0 + Math.floor(bw / 3);
    const xb = Math.max(xa + 1, x0 + Math.floor((2 * bw) / 3));
    for (let x = xa; x < xb; x++) {
      let cur = 0;
      for (let y = y0; y < y0 + bh; y++) {
        if (mask[y * w + x]) cur++;
        else if (cur > 0) { runs.push(cur); cur = 0; }
      }
      if (cur > 0) runs.push(cur);
    }
  }
  return runs;
}

/**
 * Compute a partial 126-feature typographic vector (NaN where unmeasured)
 * from a single-line grayscale crop and its text string.
 */
export function describeLineCrop(input: CropDescriptorInput): CropDescriptorResult {
  const { width, height, luma, words } = input;
  const vec = new Float32Array(126);
  vec.fill(NaN);

  if (width < 4 || height < 4 || luma.length !== width * height) {
    return { vector: vec, measuredGlyphs: 0, capHeightPx: 0, terminalFlare: null, strokeRatio: null, density: null };
  }

  // Auto-detect ink polarity from border luminance median.
  const border: number[] = [];
  for (let x = 0; x < width; x++) {
    border.push(luma[x]!, luma[(height - 1) * width + x]!);
  }
  for (let y = 0; y < height; y++) {
    border.push(luma[y * width]!, luma[y * width + (width - 1)]!);
  }
  const bg = median(border);
  const darkInk = bg >= 128;

  // Dynamic ink threshold halfway toward the darkest/brightest percentile.
  const mask = new Uint8Array(width * height);
  let minV = 255;
  let maxV = 0;
  for (let i = 0; i < luma.length; i++) {
    const v = luma[i]!;
    if (v < minV) minV = v;
    if (v > maxV) maxV = v;
  }
  const range = Math.max(1, maxV - minV);
  const thresh = darkInk ? bg - 0.35 * range : bg + 0.35 * range;
  for (let i = 0; i < luma.length; i++) {
    const v = luma[i]!;
    mask[i] = darkInk ? (v < thresh ? 1 : 0) : (v > thresh ? 1 : 0);
  }

  // Collect tight glyph spans aligned with alphanumeric characters in words.
  const alnum = [...words].filter((ch) => CHAR_TO_IDX.has(ch));
  const spans = extractGlyphSpans(mask, width, height, alnum.length);
  const aligned = spans.length === alnum.length && alnum.length >= 2;

  interface Box { ch: string; x0: number; y0: number; bw: number; bh: number; dens: number }
  const boxes: Box[] = [];
  for (let i = 0; i < spans.length; i++) {
    const [sx0, sx1] = spans[i]!;
    let y0 = height;
    let y1 = -1;
    let ink = 0;
    for (let y = 0; y < height; y++) {
      const row = y * width;
      for (let x = sx0; x < sx1; x++) {
        if (mask[row + x]) {
          if (y < y0) y0 = y;
          if (y > y1) y1 = y;
          ink++;
        }
      }
    }
    if (y1 < y0) continue;
    const bw = sx1 - sx0;
    const bh = y1 - y0 + 1;
    boxes.push({
      ch: aligned ? alnum[i]! : "",
      x0: sx0,
      y0,
      bw,
      bh,
      dens: ink / Math.max(1, bw * bh),
    });
  }

  if (!boxes.length) {
    return { vector: vec, measuredGlyphs: 0, capHeightPx: 0, terminalFlare: null, strokeRatio: null, density: null };
  }

  const upperHeights = boxes.filter((b) => (b.ch >= "A" && b.ch <= "Z") || LOWER_TALL.has(b.ch)).map((b) => b.bh);
  const allHeights = boxes.map((b) => b.bh);
  const capH = Math.max(4, upperHeights.length ? median(upperHeights) : Math.max(...allHeights));

  const xHeights: number[] = [];
  const vRuns: number[] = [];
  const hRuns: number[] = [];
  const flares: number[] = [];
  const slants: number[] = [];
  const densities: number[] = [];
  let measured = 0;

  for (const b of boxes) {
    densities.push(b.dens);
    const ci = b.ch ? CHAR_TO_IDX.get(b.ch) : undefined;
    if (ci !== undefined) {
      vec[ci] = b.bw / capH;
      measured++;
    }
    if (LOWER_SHORT.has(b.ch)) {
      xHeights.push(b.bh / capH);
    }
    // Sample stroke runs & terminal flare from tall/stem glyphs (or all tall boxes when unaligned).
    const useForStroke = aligned
      ? (b.ch === "H" || b.ch === "I" || b.ch === "E" || b.ch === "n" || b.ch === "o" || b.ch === "M" || b.ch === "N" || b.ch === "T" || b.ch === "L")
      : (b.bh >= 0.75 * capH);
    if (useForStroke) {
      for (const r of medianRunLengths(mask, width, b.x0, b.y0, b.bw, b.bh, true)) vRuns.push(r / capH);
      for (const r of medianRunLengths(mask, width, b.x0, b.y0, b.bw, b.bh, false)) hRuns.push(r / capH);
    }
    const useForFlare = aligned ? (b.ch === "H" || b.ch === "I") : (b.bh >= 0.8 * capH && b.bw <= 1.05 * capH);
    if (useForFlare && b.bh >= 6) {
      const midY = b.y0 + Math.floor(b.bh / 2);
      let midSum = 0;
      for (let x = b.x0; x < b.x0 + b.bw; x++) midSum += mask[midY * width + x]!;
      const topRows = Math.max(1, Math.floor(b.bh / 8));
      let topSum = 0;
      for (let y = b.y0; y < b.y0 + topRows; y++) {
        for (let x = b.x0; x < b.x0 + b.bw; x++) topSum += mask[y * width + x]!;
      }
      if (midSum > 0) {
        flares.push((topSum / topRows) / midSum);
      }
    }
    const useForSlant = aligned ? (b.ch === "H" || b.ch === "n" || b.ch === "I") : (b.bh >= 0.8 * capH);
    if (useForSlant && b.bh >= 6) {
      const k = Math.max(1, Math.floor(b.bh / 4));
      let topX = 0;
      let topN = 0;
      let botX = 0;
      let botN = 0;
      for (let y = b.y0; y < b.y0 + k; y++) {
        for (let x = b.x0; x < b.x0 + b.bw; x++) {
          if (mask[y * width + x]) { topX += x; topN++; }
        }
      }
      for (let y = b.y0 + b.bh - k; y < b.y0 + b.bh; y++) {
        for (let x = b.x0; x < b.x0 + b.bw; x++) {
          if (mask[y * width + x]) { botX += x; botN++; }
        }
      }
      if (topN > 0 && botN > 0) {
        slants.push(((topX / topN) - (botX / botN)) / Math.max(1, b.bh - k));
      }
    }
    // Exact spatial moments matching cv2.moments(mask, binaryImage=True) in typographic_space.py.
    const diagIdx = b.ch ? DIAGNOSTIC.indexOf(b.ch) : -1;
    if (diagIdx >= 0 && b.bw >= 2 && b.bh >= 2) {
      let m00 = 0;
      let m10 = 0;
      let m01 = 0;
      for (let ly = 0; ly < b.bh; ly++) {
        const row = (b.y0 + ly) * width + b.x0;
        for (let lx = 0; lx < b.bw; lx++) {
          if (mask[row + lx]) { m00++; m10 += lx; m01 += ly; }
        }
      }
      if (m00 > 0) {
        const cx = m10 / m00;
        const cy = m01 / m00;
        let mu20 = 0;
        let mu02 = 0;
        let mu11 = 0;
        for (let ly = 0; ly < b.bh; ly++) {
          const dy = ly - cy;
          const row = (b.y0 + ly) * width + b.x0;
          for (let lx = 0; lx < b.bw; lx++) {
            if (mask[row + lx]) {
              const dx = lx - cx;
              mu20 += dx * dx;
              mu02 += dy * dy;
              mu11 += dx * dy;
            }
          }
        }
        const off = DIAGNOSTIC_OFFSET + diagIdx * 6;
        vec[off] = m00 / (b.bw * b.bh);
        vec[off + 1] = cx / b.bw;
        vec[off + 2] = cy / b.bh;
        vec[off + 3] = mu20 / m00 / (b.bw * b.bw);
        vec[off + 4] = mu02 / m00 / (b.bh * b.bh);
        vec[off + 5] = mu11 / m00 / (b.bw * b.bh);
      }
    }
  }

  const vStroke = median(vRuns);
  const hStroke = median(hRuns);
  const flare = median(flares);
  const slant = median(slants);
  const dens = median(densities);
  const xh = median(xHeights);

  if (Number.isFinite(xh)) vec[IDX_X_HEIGHT] = xh;
  if (Number.isFinite(vStroke)) {
    vec[IDX_V_STROKE] = vStroke;
    vec[IDX_STROKE] = vStroke;
  }
  if (Number.isFinite(hStroke)) vec[IDX_H_STROKE] = hStroke;
  if (Number.isFinite(slant)) vec[IDX_SLANT] = slant;
  if (Number.isFinite(flare)) vec[IDX_FLARE] = flare;
  if (Number.isFinite(dens)) vec[IDX_DENSITY] = dens;

  return {
    vector: vec,
    measuredGlyphs: measured,
    capHeightPx: capH,
    terminalFlare: Number.isFinite(flare) ? flare : null,
    strokeRatio: Number.isFinite(vStroke) ? vStroke : null,
    density: Number.isFinite(dens) ? dens : null,
  };
}

let cachedIndex: Promise<VariableSpaceIndex | null> | null = null;

/** Lazy-load the public Google Fonts OFL variable-font descriptor index once. */
export function loadBundledVariableIndex(baseUrl: string = import.meta.url): Promise<VariableSpaceIndex | null> {
  if (!cachedIndex) {
    cachedIndex = (async () => {
      try {
        const metaUrl = new URL("./fonts/variable/variable-index.json", baseUrl);
        const metaResp = await fetch(metaUrl);
        if (!metaResp.ok) return null;
        const meta = (await metaResp.json()) as VariableSpaceMeta;
        const binUrl = new URL(`./fonts/variable/${meta.vectors_file}`, baseUrl);
        const binResp = await fetch(binUrl);
        if (!binResp.ok) return null;
        return parseVariableSpace(meta, await binResp.arrayBuffer());
      } catch {
        return null;
      }
    })();
  }
  return cachedIndex;
}

/** Convert an HTMLCanvasElement's ImageData into row-major grayscale luminance. */
export function canvasToLuma(canvas: HTMLCanvasElement): { width: number; height: number; luma: Uint8Array } | null {
  const ctx = canvas.getContext("2d");
  if (!ctx || canvas.width < 4 || canvas.height < 4) return null;
  const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const rgba = img.data;
  const luma = new Uint8Array(canvas.width * canvas.height);
  for (let i = 0, p = 0; i < luma.length; i++, p += 4) {
    const a = rgba[p + 3]! / 255;
    const r = rgba[p]! * a + 255 * (1 - a);
    const g = rgba[p + 1]! * a + 255 * (1 - a);
    const b = rgba[p + 2]! * a + 255 * (1 - a);
    luma[i] = Math.round(0.299 * r + 0.587 * g + 0.114 * b);
  }
  return { width: canvas.width, height: canvas.height, luma };
}
