/**
 * Browser-ready Google Fonts OFL variable-font design-space matcher.
 *
 * Zero-dependency companion to ``scripts/export_web_variable_index.py`` and
 * ``scripts/typographic_space.py``. Expects only Google Fonts OFL metadata and
 * float16 descriptor vectors (no Adobe data, no font binaries).
 */

export interface VariableAxisSpec {
  tag: string;
  min: number;
  default: number;
  max: number;
}

export interface VariableFontEntry {
  family: string;
  category: string;
  axes: VariableAxisSpec[];
}

export interface VariableSpaceMeta {
  schema: string;
  source: string;
  count: number;
  dim: number;
  layout_dims: number;
  features: string[];
  scale: number[];
  vectors_file: string;
  dtype: string;
  fonts: VariableFontEntry[];
}

export interface VariableSpaceIndex {
  meta: VariableSpaceMeta;
  vectors: Float32Array;
  scale: Float32Array;
  flareIndex: number;
}

export interface VariableFontMatch {
  index: number;
  family: string;
  category: string;
  axes: VariableAxisSpec[];
  distance: number;
  layoutDist: number;
  styleDist: number;
}

export interface RankVariableOptions {
  top?: number;
  layoutWeight?: number;
  dedupLatin?: boolean;
  dedupTol?: number;
  flareGate?: boolean;
  preferSerifCategory?: boolean;
}

const NON_LATIN_MARKERS = [
  "telugu", "tamil", "gujarati", "devanagari", "bengali", "kannada",
  "malayalam", "gurmukhi", "oriya", "sinhala", "thai", "arabic", "hebrew",
  "korean", "cyrillic", "khmer", "myanmar", "lao", "armenian", "georgian",
  "ethiopic", "tibetan", "cjk", " jp", " kr", " sc", " tc", " hk", " glaze", " ink",
];

function latinNamePriority(family: string): number {
  const name = (family || "").toLowerCase();
  if (name.includes("latin")) return 0;
  if (NON_LATIN_MARKERS.some((tok) => name.includes(tok))) return 2;
  return 1;
}

/** Decode an IEEE-754 binary16 scalar to JS float64 (preserving NaN/Infinity/subnormals). */
export function decodeFloat16(h: number): number {
  const s = (h & 0x8000) >> 15;
  const e = (h & 0x7c00) >> 10;
  const f = h & 0x03ff;
  if (e === 0) {
    return (s ? -1 : 1) * Math.pow(2, -14) * (f / 1024);
  }
  if (e === 0x1f) {
    return f ? NaN : s ? -Infinity : Infinity;
  }
  return (s ? -1 : 1) * Math.pow(2, e - 15) * (1 + f / 1024);
}

/** Decode little-endian float16 buffer into a Float32Array. */
export function decodeFloat16Array(buffer: ArrayBuffer | Uint8Array): Float32Array {
  const view =
    buffer instanceof Uint8Array
      ? new DataView(buffer.buffer, buffer.byteOffset, buffer.byteLength)
      : new DataView(buffer);
  const count = view.byteLength >>> 1;
  const out = new Float32Array(count);
  for (let i = 0; i < count; i++) {
    out[i] = decodeFloat16(view.getUint16(i * 2, true));
  }
  return out;
}

export function parseVariableSpace(meta: VariableSpaceMeta, rawVectors: ArrayBuffer | Uint8Array): VariableSpaceIndex {
  const vectors = decodeFloat16Array(rawVectors);
  const expected = meta.count * meta.dim;
  if (vectors.length !== expected) {
    throw new Error(`Variable vector length mismatch: got ${vectors.length}, expected ${expected}`);
  }
  if (meta.scale.length !== meta.dim) {
    throw new Error(`Variable scale length mismatch: got ${meta.scale.length}, expected ${meta.dim}`);
  }
  const flareIndex = meta.features.indexOf("terminal_flare");
  return {
    meta,
    vectors,
    scale: Float32Array.from(meta.scale),
    flareIndex,
  };
}

/** Exact port of ``scripts/typographic_space.py:distances``. */
export function computeVariableDistances(
  query: ArrayLike<number>,
  index: VariableSpaceIndex,
  layoutWeight = 0.5,
): { total: Float64Array; layout: Float64Array; style: Float64Array } {
  if (!(layoutWeight >= 0 && layoutWeight <= 1)) {
    throw new Error("Layout weight must be between zero and one");
  }
  const { count, dim, layout_dims: layoutDims } = index.meta;
  const { vectors, scale } = index;
  if (query.length !== dim) {
    throw new Error(`Query length mismatch: got ${query.length}, expected ${dim}`);
  }

  let qLayoutValid = 0;
  let qStyleValid = 0;
  for (let d = 0; d < layoutDims; d++) if (Number.isFinite(query[d])) qLayoutValid++;
  for (let d = layoutDims; d < dim; d++) if (Number.isFinite(query[d])) qStyleValid++;
  const qLayoutDenom = Math.max(1, qLayoutValid);
  const qStyleDenom = Math.max(1, qStyleValid);

  const total = new Float64Array(count);
  const layout = new Float64Array(count);
  const style = new Float64Array(count);

  for (let i = 0; i < count; i++) {
    const base = i * dim;
    let lSum = 0;
    let lCnt = 0;
    for (let d = 0; d < layoutDims; d++) {
      const qv = query[d];
      const cv = vectors[base + d];
      if (Number.isFinite(qv) && Number.isFinite(cv)) {
        lSum += Math.min(Math.abs(cv - qv) / scale[d], 4);
        lCnt++;
      }
    }
    let sSum = 0;
    let sCnt = 0;
    for (let d = layoutDims; d < dim; d++) {
      const qv = query[d];
      const cv = vectors[base + d];
      if (Number.isFinite(qv) && Number.isFinite(cv)) {
        sSum += Math.min(Math.abs(cv - qv) / scale[d], 4);
        sCnt++;
      }
    }
    const ld = lCnt > 0 ? lSum / lCnt + (1 - lCnt / qLayoutDenom) : Infinity;
    const sd = sCnt > 0 ? sSum / sCnt + (1 - sCnt / qStyleDenom) : Infinity;
    layout[i] = ld;
    style[i] = sd;
    let t = 0;
    if (layoutWeight > 0) t += layoutWeight * ld;
    if (layoutWeight < 1) t += (1 - layoutWeight) * sd;
    total[i] = t;
  }
  return { total, layout, style };
}

function meanAbsPrefixDiff(vectors: Float32Array, dim: number, a: number, b: number, prefix: number): number {
  const baseA = a * dim;
  const baseB = b * dim;
  let sum = 0;
  for (let d = 0; d < prefix; d++) {
    const va = Number.isFinite(vectors[baseA + d]) ? vectors[baseA + d] : -999;
    const vb = Number.isFinite(vectors[baseB + d]) ? vectors[baseB + d] : -999;
    sum += Math.abs(va - vb);
  }
  return sum / prefix;
}

/** Rank Google/OFL variable fonts with Latin dedup, Latin-name preference, and Serif gating. */
export function rankVariableFonts(
  query: ArrayLike<number>,
  index: VariableSpaceIndex,
  options: RankVariableOptions = {},
): VariableFontMatch[] {
  const top = Math.max(1, options.top ?? 5);
  const layoutWeight = options.layoutWeight ?? 0.5;
  const dedupLatin = options.dedupLatin ?? true;
  const dedupTol = options.dedupTol ?? 0.012;
  const flareGate = options.flareGate ?? true;
  const preferSerifCategory = options.preferSerifCategory ?? true;

  const { total, layout, style } = computeVariableDistances(query, index, layoutWeight);
  const { dim, fonts } = index.meta;
  const prefix = Math.min(72, dim);
  const rawOrder: number[] = [];
  for (let i = 0; i < total.length; i++) {
    if (Number.isFinite(total[i])) rawOrder.push(i);
  }
  rawOrder.sort((a, b) => total[a] - total[b] || a - b);

  const qFlare = index.flareIndex >= 0 && Number.isFinite(query[index.flareIndex]) ? query[index.flareIndex] : null;
  const wantsSerif = qFlare !== null && qFlare >= 1.05;
  const wantsSans = qFlare !== null && qFlare <= 0.85;

  const matchesClass = (idx: number): boolean => {
    if (preferSerifCategory && wantsSerif) {
      return fonts[idx].category === "Serif";
    }
    if (!flareGate || index.flareIndex < 0) return true;
    const cf = index.vectors[idx * dim + index.flareIndex];
    if (!Number.isFinite(cf)) return true;
    if (wantsSerif) return cf >= 0.95;
    if (wantsSans) return cf < 1.05;
    return true;
  };

  const chosen: number[] = [];
  const chosenSet = new Set<number>();

  const tryAdd = (idx: number): void => {
    if (chosenSet.has(idx)) return;
    if (dedupLatin) {
      for (let p = 0; p < chosen.length; p++) {
        if (meanAbsPrefixDiff(index.vectors, dim, idx, chosen[p], prefix) < dedupTol) {
          if (latinNamePriority(fonts[idx].family) < latinNamePriority(fonts[chosen[p]].family)) {
            chosenSet.delete(chosen[p]);
            chosen[p] = idx;
            chosenSet.add(idx);
          }
          return;
        }
      }
    }
    chosen.push(idx);
    chosenSet.add(idx);
  };

  const upgradeNames = (candidates: number[]): void => {
    if (!dedupLatin) return;
    for (const idx of candidates) {
      if (chosenSet.has(idx) || !matchesClass(idx)) continue;
      for (let p = 0; p < chosen.length; p++) {
        if (
          meanAbsPrefixDiff(index.vectors, dim, idx, chosen[p], prefix) < dedupTol &&
          latinNamePriority(fonts[idx].family) < latinNamePriority(fonts[chosen[p]].family)
        ) {
          chosenSet.delete(chosen[p]);
          chosen[p] = idx;
          chosenSet.add(idx);
          break;
        }
      }
    }
  };

  for (let i = 0; i < rawOrder.length; i++) {
    const idx = rawOrder[i];
    if (!matchesClass(idx)) continue;
    tryAdd(idx);
    if (chosen.length >= top) {
      upgradeNames(rawOrder.slice(i + 1));
      break;
    }
  }
  if (chosen.length < top) {
    for (const idx of rawOrder) {
      if (chosenSet.has(idx)) continue;
      tryAdd(idx);
      if (chosen.length >= top) break;
    }
    upgradeNames(rawOrder);
  }

  return chosen.map((idx) => ({
    index: idx,
    family: fonts[idx].family,
    category: fonts[idx].category,
    axes: fonts[idx].axes,
    distance: total[idx],
    layoutDist: layout[idx],
    styleDist: style[idx],
  }));
}

/** Format CSS ``font-variation-settings`` declaration from axis values. */
export function formatVariationSettings(axes: Record<string, number>): string {
  const parts = Object.entries(axes).map(([tag, val]) => `"${tag}" ${val.toFixed(1)}`);
  return `font-variation-settings: ${parts.join(", ")};`;
}
