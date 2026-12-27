import * as ort from "onnxruntime-web/wasm";
import { queryWindows } from "./fontid-prep.js";

export { queryWindows };

interface Style {
  style_name: string; family_name: string; foundry: string; slug: string;
  /** Optional index metadata from add_font_match_families.py. Older indexes omit it. */
  match_family?: { family_name: string; slug: string };
  /** Adobe Fonts pages carrying this style. A twin is the separate "X Variable" listing of X. */
  adobe_listings?: AdobeListing[];
  source?: string;
}
export interface AdobeListing { family_name: string; slug: string; twin?: true }
interface Index {
  input_h: number; input_w: number; dim: number; num_styles: number; styles: Style[];
  /** int8 rows are each scaled to 127; ranking divides by row length, so no scale is stored. */
  vectors?: "int8";
}
export interface FontHit extends Omit<Style, "match_family"> { score: number; reference?: true }

import { referenceGroup, type ReferenceGroup } from "./fontid-scripts.js";
export { referenceGroup, referenceGroups } from "./fontid-scripts.js";
interface ReferenceManifest {
  version: number; dim: number; words_per_style: number;
  groups: Partial<Record<ReferenceGroup, { file: string; style_indices: number[] }>>;
}

/** IEEE 754 binary16, as written by export_onnx.py. */
export function decodeHalf(bytes: ArrayBuffer): Float32Array {
  const raw = new DataView(bytes);
  const result = new Float32Array(bytes.byteLength / 2);
  for (let i = 0; i < result.length; i++) {
    const bits = raw.getUint16(i * 2, true), sign = bits & 0x8000 ? -1 : 1;
    const exponent = (bits >> 10) & 31, mantissa = bits & 1023;
    result[i] = sign * (exponent === 0 ? mantissa * 2 ** -24 :
      exponent === 31 ? (mantissa ? NaN : Infinity) : (1 + mantissa / 1024) * 2 ** (exponent - 15));
  }
  return result;
}

export function rankEmbeddings(query: Float32Array, vectors: Float32Array, styles: Style[],
  usableFamilies?: ReadonlySet<string>, usableLimit = 4): FontHit[] {
  const dim = query.length;
  if (!dim || vectors.length !== dim * styles.length) throw new Error("Font index dimensions do not match.");
  const norm = Math.hypot(...query) || 1;
  const ranked = styles.map((style, i) => {
    let dot = 0, length = 0;
    for (let j = 0; j < dim; j++) {
      const v = vectors[i * dim + j]!;
      dot += v * query[j]!;
      length += v * v;
    }
    const { match_family, ...own } = style;
    return { ...own, ...match_family, score: dot / (norm * (Math.sqrt(length) || 1)) };
  }).sort((a, b) => b.score - a.score);
  const seen = new Set<string>();
  const families: FontHit[] = [];
  const places = new Map<string, number>();
  for (const hit of ranked) {
    const key = hit.slug || hit.family_name, place = places.get(key);
    // X and X Variable share one place when a style is in both, and both are named there.
    // A Variable listing already shown on its own is not repeated.
    const unseen = hit.adobe_listings?.filter(listing => !listing.twin || !seen.has(listing.slug));
    const twins = unseen?.filter(listing => listing.twin) ?? [];
    if (place !== undefined) {
      if (!twins.length) continue;
      const shown = families[place]!;
      const known = shown.adobe_listings ?? [];
      families[place] = { ...shown, adobe_listings: [...known, ...unseen!.filter(l => !known.some(k => k.slug === l.slug))] };
    } else if (!seen.has(key)) {
      places.set(key, families.length);
      families.push(unseen ? { ...hit, adobe_listings: unseen } : hit);
    } else continue;
    seen.add(key);
    twins.forEach(listing => seen.add(listing.slug));
  }
  const top = families.slice(0, 8);
  if (!usableFamilies) return top;
  // Preserve the closest names while also offering fonts the editor can load.
  const usable = families.filter(hit => usableFamilies.has(hit.family_name)).slice(0, Math.max(0, Math.min(16, usableLimit)));
  const included = new Set(top.map(hit => hit.slug || hit.family_name));
  return [...top, ...usable.filter(hit => !included.has(hit.slug || hit.family_name))];
}

const GENERIC_WORDS = new Set(("variable sans serif slab mono display text caption micro condensed narrow wide extended expanded " +
  "compressed normal regular book roman italic oblique thin light medium semibold demibold bold extrabold black heavy ultra super " +
  "pro std new one two the and").split(" "));
/** Full name of a match. Some catalogs, mostly Variable listings, name a style only "Text Bold". */
export function matchName(hit: Pick<FontHit, "style_name" | "family_name">): string {
  const style = hit.style_name.trim(), family = hit.family_name.trim();
  const plain = (text: string) => text.normalize("NFKD").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
  const words = family.split(/[\s-]+/).map(plain).filter(word => word && !GENERIC_WORDS.has(word));
  const named = plain(style).includes(plain(family)) ||
    words.some(word => word.length > 2 ? plain(style).includes(word) : style.split(/[\s-]+/).map(plain).includes(word));
  return !family || named ? style : !style ? family : `${family} ${style}`;
}

/** Every Adobe Fonts page to name for a match, each with its own link. Empty for older indexes. */
export function adobeLinks(hit: FontHit): { name: string; url: string }[] {
  const listings = hit.adobe_listings ?? (hit.source === "adobe" ? [hit] : []);
  return listings.map(({ family_name, slug }) =>
    ({ name: family_name, url: "https://fonts.adobe.com/fonts/" + encodeURIComponent(slug) }));
}

/** Keep general-index alternatives available for families without script references. */
export function withGeneralAlternatives(reference: FontHit[], general: FontHit[]): FontHit[] {
  const seen = new Set(reference.map(hit => hit.slug || hit.family_name));
  return [...reference, ...general.filter(hit => {
    const key = hit.slug || hit.family_name;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  })];
}

let loaded: Promise<{ index: Index; vectors: Float32Array; session: ort.InferenceSession }> | undefined;
let referenceManifest: Promise<ReferenceManifest | null> | undefined;
const referenceCache = new Map<ReferenceGroup, Promise<{ vectors: Float32Array; styles: Style[] } | null>>();

async function loadReference(group: ReferenceGroup, index: Index) {
  let pending = referenceCache.get(group);
  if (!pending) {
    pending = (async () => {
      const base = new URL("./fonts/fontid/", import.meta.url);
      referenceManifest ??= fetch(new URL("references.json", base)).then(r =>
        r.ok ? r.json() as Promise<{ available: boolean; manifest?: ReferenceManifest }> : null)
        .then(data => data?.available ? data.manifest ?? null : null).catch(() => null);
      const manifest = await referenceManifest;
      const entry = manifest?.groups[group];
      if (!manifest || manifest.version !== 1 || manifest.dim !== index.dim ||
          manifest.words_per_style !== 2 || !entry || entry.file !== group + ".f16.bin" ||
          !entry.style_indices.length || new Set(entry.style_indices).size !== entry.style_indices.length ||
          entry.style_indices.some(i => !Number.isInteger(i) || i < 0 || i >= index.styles.length)) return null;
      const response = await fetch(new URL("references/" + entry.file, base));
      if (!response.ok) return null;
      const bytes = await response.arrayBuffer();
      if (bytes.byteLength !== entry.style_indices.length * manifest.words_per_style * index.dim * 2) return null;
      return { vectors: decodeHalf(bytes),
        styles: entry.style_indices.flatMap(i => [index.styles[i]!, index.styles[i]!]) };
    })().catch(() => null);
    referenceCache.set(group, pending);
  }
  return pending;
}
async function load() {
  const base = new URL("./fonts/fontid/", import.meta.url);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = new URL("../runtime/", base).href;
  const vectorsFor = async (meta: Index) => {
    const response = await fetch(new URL(meta.vectors === "int8" ? "index.i8.bin" : "index.f16.bin", base));
    if (!response.ok) throw new Error("Font vectors unavailable.");
    const bytes = await response.arrayBuffer();
    if (meta.styles.length !== meta.num_styles ||
        bytes.byteLength !== meta.num_styles * meta.dim * (meta.vectors === "int8" ? 1 : 2)) throw new Error("Invalid font index.");
    return { meta, vectors: meta.vectors === "int8" ? Float32Array.from(new Int8Array(bytes)) : decodeHalf(bytes) };
  };
  const [{ meta, vectors }, session] = await Promise.all([
    fetch(new URL("index.json", base)).then(r => { if (!r.ok) throw new Error("Font index unavailable."); return r.json() as Promise<Index>; }).then(vectorsFor),
    ort.InferenceSession.create(new URL("embedder.onnx", base).href, { executionProviders: ["wasm"] }),
  ]);
  return { index: meta, vectors, session };
}

export async function identify(source: HTMLCanvasElement, usableFamilies?: ReadonlySet<string>, usableLimit = 4,
  text = "", language?: string): Promise<FontHit[]> {
  loaded ??= load().catch(error => { loaded = undefined; throw error; });
  const { index, vectors, session } = await loaded;
  const windows = queryWindows(source, index.input_h, index.input_w);
  const mean = new Float32Array(index.dim);
  for (const window of windows) {
    const result = await session.run({ image: new ort.Tensor("float32", window, [1, 1, index.input_h, index.input_w]) });
    const embedding = result.embedding!.data as Float32Array;
    for (let i = 0; i < mean.length; i++) mean[i]! += embedding[i]!;
  }
  const group = referenceGroup(text, language);
  const reference = group ? await loadReference(group, index) : null;
  if (reference) {
    const hits = rankEmbeddings(mean, reference.vectors, reference.styles, usableFamilies, usableLimit)
      .map(hit => ({ ...hit, reference: true as const }));
    return withGeneralAlternatives(hits, rankEmbeddings(mean, vectors, index.styles, usableFamilies, usableLimit));
  }
  return rankEmbeddings(mean, vectors, index.styles, usableFamilies, usableLimit);
}

/** Advisory only. A margin is the lead over the next distinct family, not a probability. */
export function matchConfidence(hits: Pick<FontHit, "family_name" | "score">[], threshold: number):
  "strong" | "uncertain" | null {
  if (!Number.isFinite(threshold) || threshold < 0 || hits.length < 2) return null;
  const first = hits[0]!;
  const next = hits.find(hit => hit.family_name !== first.family_name);
  if (!next || !Number.isFinite(first.score) || !Number.isFinite(next.score)) return null;
  return first.score - next.score >= threshold ? "strong" : "uncertain";
}

let calibration: Promise<number | null> | undefined;
export async function identifyConfidence(hits: FontHit[]): Promise<"strong" | "uncertain" | null> {
  // The fixed-index calibration does not apply to script references.
  if (hits.some(hit => hit.reference)) return null;
  calibration ??= fetch(new URL("./fonts/fontid/confidence.json", import.meta.url))
    .then(r => r.ok ? r.json() as Promise<{ signal?: string; threshold?: number }> : { signal: "", threshold: -1 })
    .then(c => c.signal === "family-margin" && typeof c.threshold === "number" ? c.threshold : null)
    .catch(() => null);
  const threshold = await calibration;
  return threshold === null ? null : matchConfidence(hits, threshold);
}

/** A conservative source-pixel warning based on the synthetic small-text experiment. */
export function smallLetteringWarning(height: number | undefined): string | null {
  if (height === undefined || !Number.isFinite(height) || height <= 0 || height >= 16) return null;
  return "Lettering is about " + Math.round(height) +
    " pixels high. Font matches may be unreliable. Try a higher-resolution original.";
}
