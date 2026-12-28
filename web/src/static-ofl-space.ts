/**
 * Browser-ready static Google Fonts OFL typographic design-space matcher.
 *
 * Companion to ``scripts/export_web_static_ofl_index.py``. Decodes compact int8
 * descriptor vectors (-128 = NaN) across ~1,600+ loadable Google Fonts families
 * and ranks unique families with exact ``typographic_space`` distances, Serif
 * gating, and discrete ``(weight, style)`` selection — zero Adobe data.
 */

export interface StaticOflMeta {
  schema: string;
  source: string;
  count: number;
  family_count: number;
  dim: number;
  layout_dims: number;
  features: string[];
  scale: number[];
  q_center: number[];
  q_step: number[];
  nan_sentinel: number;
  vectors_file: string;
  dtype: "int8";
  families: string[];
  categories: string[];
  /** Each entry is ``[family_id, weight_int, is_italic_0_or_1]``. */
  styles: Array<[number, number, number]>;
}

export interface StaticOflIndex {
  meta: StaticOflMeta;
  vectors: Float32Array;
  scale: Float32Array;
  flareIndex: number;
}

export interface StaticOflMatch {
  styleIndex: number;
  family: string;
  category: string;
  weight: string;
  style: "normal" | "italic";
  distance: number;
  layoutDist: number;
  styleDist: number;
}

export interface RankStaticOflOptions {
  top?: number;
  layoutWeight?: number;
  flareGate?: boolean;
  preferSerifCategory?: boolean;
  preferredStyle?: "normal" | "italic" | undefined;
}

/** Dequantize int8 descriptor matrix (-128 -> NaN) into Float32Array. */
export function parseStaticOflSpace(meta: StaticOflMeta, rawBytes: ArrayBuffer | Uint8Array): StaticOflIndex {
  const i8 = rawBytes instanceof Uint8Array
    ? new Int8Array(rawBytes.buffer, rawBytes.byteOffset, rawBytes.byteLength)
    : new Int8Array(rawBytes);
  const expected = meta.count * meta.dim;
  if (i8.length !== expected) {
    throw new Error(`Static OFL vector length mismatch: got ${i8.length}, expected ${expected}`);
  }
  if (meta.scale.length !== meta.dim || meta.q_center.length !== meta.dim || meta.q_step.length !== meta.dim) {
    throw new Error("Static OFL scale/quantization dimension mismatch");
  }
  const vectors = new Float32Array(expected);
  const { dim, nan_sentinel: sentinel, q_center: center, q_step: step } = meta;
  for (let r = 0; r < meta.count; r++) {
    const base = r * dim;
    for (let d = 0; d < dim; d++) {
      const q = i8[base + d]!;
      vectors[base + d] = q === sentinel ? NaN : center[d]! + q * step[d]!;
    }
  }
  return {
    meta,
    vectors,
    scale: Float32Array.from(meta.scale),
    flareIndex: meta.features.indexOf("terminal_flare"),
  };
}

/** Rank unique static Google/OFL families against a partial or full 126-dim query vector. */
export function rankStaticOflFonts(
  query: ArrayLike<number>,
  index: StaticOflIndex,
  options: RankStaticOflOptions = {},
): StaticOflMatch[] {
  const top = Math.max(1, options.top ?? 5);
  const layoutWeight = options.layoutWeight ?? 0.5;
  const flareGate = options.flareGate ?? true;
  const preferSerifCategory = options.preferSerifCategory ?? true;
  const wantItalic = options.preferredStyle === "italic" ? 1 : options.preferredStyle === "normal" ? 0 : null;

  const { count, dim, layout_dims: layoutDims, styles, families, categories } = index.meta;
  const { vectors, scale } = index;
  if (query.length !== dim) {
    throw new Error(`Query length mismatch: got ${query.length}, expected ${dim}`);
  }

  let qLayoutValid = 0;
  let qStyleValid = 0;
  for (let d = 0; d < layoutDims; d++) if (Number.isFinite(query[d]!)) qLayoutValid++;
  for (let d = layoutDims; d < dim; d++) if (Number.isFinite(query[d]!)) qStyleValid++;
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
      const qv = query[d]!;
      const cv = vectors[base + d]!;
      if (Number.isFinite(qv) && Number.isFinite(cv)) {
        lSum += Math.min(Math.abs(cv - qv) / scale[d]!, 4);
        lCnt++;
      }
    }
    let sSum = 0;
    let sCnt = 0;
    for (let d = layoutDims; d < dim; d++) {
      const qv = query[d]!;
      const cv = vectors[base + d]!;
      if (Number.isFinite(qv) && Number.isFinite(cv)) {
        sSum += Math.min(Math.abs(cv - qv) / scale[d]!, 4);
        sCnt++;
      }
    }
    const ld = lCnt > 0 ? lSum / lCnt + (1 - lCnt / qLayoutDenom) : Infinity;
    const sd = sCnt > 0 ? sSum / sCnt + (1 - sCnt / qStyleDenom) : Infinity;
    layout[i] = ld;
    style[i] = sd;
    total[i] = (layoutWeight > 0 ? layoutWeight * ld : 0) + (layoutWeight < 1 ? (1 - layoutWeight) * sd : 0);
  }

  const order: number[] = [];
  for (let i = 0; i < count; i++) if (Number.isFinite(total[i]!)) order.push(i);
  order.sort((a, b) => total[a]! - total[b]! || a - b);

  const qFlare = index.flareIndex >= 0 && Number.isFinite(query[index.flareIndex]!) ? query[index.flareIndex]! : null;
  const wantsSerif = qFlare !== null && qFlare >= 1.05;
  const wantsSans = qFlare !== null && qFlare <= 0.85;

  const matchesFilter = (idx: number, strictSlant: boolean, strictClass: boolean): boolean => {
    const [famId, , isItal] = styles[idx]!;
    if (strictSlant && wantItalic !== null && isItal !== wantItalic) return false;
    if (!strictClass) return true;
    const cat = categories[famId] ?? "";
    if (preferSerifCategory && wantsSerif) return cat === "Serif";
    if (!flareGate || index.flareIndex < 0) return true;
    const cf = vectors[idx * dim + index.flareIndex]!;
    if (!Number.isFinite(cf)) return true;
    if (wantsSerif) return cf >= 0.95;
    if (wantsSans) return cf < 1.05;
    return true;
  };

  const chosen: number[] = [];
  const seenFam = new Set<number>();

  const pass = (strictSlant: boolean, strictClass: boolean) => {
    for (const idx of order) {
      if (chosen.length >= top) return;
      const [famId] = styles[idx]!;
      if (seenFam.has(famId)) continue;
      if (!matchesFilter(idx, strictSlant, strictClass)) continue;
      seenFam.add(famId);
      chosen.push(idx);
    }
  };

  pass(true, true);
  if (chosen.length < top) pass(false, true);
  if (chosen.length < top) pass(false, false);

  return chosen.map(idx => {
    const [famId, wInt, isItal] = styles[idx]!;
    return {
      styleIndex: idx,
      family: families[famId]!,
      category: categories[famId] ?? "",
      weight: String(wInt),
      style: isItal ? "italic" : "normal",
      distance: total[idx]!,
      layoutDist: layout[idx]!,
      styleDist: style[idx]!,
    };
  });
}

let cachedStaticIndex: Promise<StaticOflIndex | null> | null = null;

/** Lazy-load the public static Google Fonts OFL descriptor index once. */
export function loadBundledStaticOflIndex(baseUrl: string = import.meta.url): Promise<StaticOflIndex | null> {
  if (!cachedStaticIndex) {
    cachedStaticIndex = (async () => {
      try {
        const metaUrl = new URL("./fonts/static-ofl/static-ofl-index.json", baseUrl);
        const metaResp = await fetch(metaUrl);
        if (!metaResp.ok) return null;
        const meta = (await metaResp.json()) as StaticOflMeta;
        const binUrl = new URL(`./fonts/static-ofl/${meta.vectors_file}`, baseUrl);
        const binResp = await fetch(binUrl);
        if (!binResp.ok) return null;
        return parseStaticOflSpace(meta, await binResp.arrayBuffer());
      } catch {
        return null;
      }
    })();
  }
  return cachedStaticIndex;
}
