/**
 * Pure client-side known-font substitute lookup powered by the bundled FontID
 * 512-dim embedding index (`index.json` + `index.i8.bin`, 41,326 styles across
 * 6,274 families) and `google-catalog.json` (1,683 matching free Google Fonts).
 *
 * Requires ZERO Pyodide and ZERO ONNX inference: every indexed style already
 * carries its normalized int8 embedding vector in `index.i8.bin`.
 */

export interface FontStyleEntry {
  style_name: string;
  family_name: string;
  foundry?: string;
  slug?: string;
  source?: string;
}

export interface FontIndexMeta {
  dim: number;
  num_styles?: number;
  vectors?: string;
  styles: FontStyleEntry[];
}

export interface GoogleCatalogEntry {
  family: string;
  variants?: string[];
  category?: string;
}

export interface ParsedGoogleCatalog {
  families: Set<string>;
  byFamily: Map<string, GoogleCatalogEntry>;
}

export interface LoadedFontLookupIndex {
  dim: number;
  styles: FontStyleEntry[];
  vectors: Int8Array;
  norms: Float32Array;
  google: ParsedGoogleCatalog;
  /** Style indices grouped by lowercase `style_name` / `family_name` tokens for fast search. */
  searchKeys: string[];
}

export interface FontSubstituteMatch {
  index: number;
  styleName: string;
  familyName: string;
  foundry: string;
  slug: string;
  source: string;
  similarity: number;
  isFreeGoogle: boolean;
  category: string;
  weight: string;
  italic: boolean;
}

export interface FontDownloadLink {
  label: string;
  url: string;
}

/** Return the official download/licensing page for a Google Font or Adobe Font entry. */
export function fontDownloadLink(entry: {
  familyName: string;
  isFreeGoogle: boolean;
  source?: string | undefined;
  slug?: string | undefined;
}): FontDownloadLink | null {
  if (entry.isFreeGoogle) {
    const familyParam = encodeURIComponent(entry.familyName).replace(/%20/g, "+");
    return {
      label: "Google Fonts ↗",
      url: `https://fonts.google.com/specimen/${familyParam}`,
    };
  }
  if (entry.source === "adobe" && entry.slug) {
    return {
      label: "Adobe Fonts ↗",
      url: `https://fonts.adobe.com/fonts/${encodeURIComponent(entry.slug)}`,
    };
  }
  return null;
}

export interface SearchFontOptions {
  limit?: number;
}

export interface RankSubstitutesOptions {
  top?: number;
  freeOnly?: boolean;
  dedupFamily?: boolean;
  excludeSameFamily?: boolean;
  minSimilarity?: number;
}

/** Parse `google-catalog.json` whether formatted as an array of entries or `{ families: ... }`. */
export function parseGoogleCatalog(raw: unknown): ParsedGoogleCatalog {
  const families = new Set<string>();
  const byFamily = new Map<string, GoogleCatalogEntry>();
  const list: unknown[] = Array.isArray(raw)
    ? raw
    : raw && typeof raw === "object" && Array.isArray((raw as { families?: unknown }).families)
    ? (raw as { families: unknown[] }).families
    : [];
  for (const item of list) {
    if (typeof item === "string") {
      families.add(item);
      byFamily.set(item, { family: item });
    } else if (item && typeof item === "object" && typeof (item as { family?: unknown }).family === "string") {
      const entry = item as GoogleCatalogEntry;
      families.add(entry.family);
      byFamily.set(entry.family, entry);
    }
  }
  return { families, byFamily };
}

/** Infer CSS `font-weight` and `italic` flags from a FontID style label (e.g. "Oxanium Light Italic"). */
export function inferWeightAndStyle(styleName: string): { weight: string; italic: boolean } {
  const lower = styleName.toLowerCase();
  const italic = /\b(italic|oblique|slanted)\b/.test(lower);
  let weight = "400";
  if (/\b(hairline|thin)\b/.test(lower)) weight = "100";
  else if (/\b(extra\s*light|ultra\s*light)\b/.test(lower)) weight = "200";
  else if (/\blight\b/.test(lower)) weight = "300";
  else if (/\bmedium\b/.test(lower)) weight = "500";
  else if (/\b(semi\s*bold|demi\s*bold)\b/.test(lower)) weight = "600";
  else if (/\b(extra\s*bold|ultra\s*bold)\b/.test(lower)) weight = "800";
  else if (/\b(black|heavy)\b/.test(lower)) weight = "900";
  else if (/\bbold\b/.test(lower)) weight = "700";
  return { weight, italic };
}

/** Precompute L2 norms and lowercase search keys once after loading `index.i8.bin`. */
export function buildFontLookupIndex(
  meta: FontIndexMeta,
  rawVectors: ArrayBuffer | Uint8Array | Int8Array,
  rawGoogleCatalog: unknown,
): LoadedFontLookupIndex {
  const dim = meta.dim;
  const styles = meta.styles;
  const vectors = rawVectors instanceof Int8Array
    ? rawVectors
    : rawVectors instanceof Uint8Array
    ? new Int8Array(rawVectors.buffer, rawVectors.byteOffset, rawVectors.byteLength)
    : new Int8Array(rawVectors);
  if (vectors.length !== styles.length * dim) {
    throw new Error(`Font index vector size mismatch: got ${vectors.length}, expected ${styles.length * dim}`);
  }
  const norms = new Float32Array(styles.length);
  const searchKeys: string[] = new Array(styles.length);
  for (let i = 0; i < styles.length; i++) {
    const base = i * dim;
    let sumSq = 0;
    for (let d = 0; d < dim; d++) {
      const v = vectors[base + d]!;
      sumSq += v * v;
    }
    norms[i] = Math.sqrt(sumSq);
    const s = styles[i]!;
    searchKeys[i] = `${s.style_name} ${s.family_name} ${s.foundry ?? ""}`.toLowerCase();
  }
  return {
    dim,
    styles,
    vectors,
    norms,
    google: parseGoogleCatalog(rawGoogleCatalog),
    searchKeys,
  };
}

/** Search styles by name/family/foundry substring, prioritizing exact & prefix matches. */
export function searchFontStyles(
  index: LoadedFontLookupIndex,
  query: string,
  options: SearchFontOptions = {},
): Array<{ index: number; entry: FontStyleEntry; isFreeGoogle: boolean }> {
  const limit = Math.max(1, options.limit ?? 30);
  const q = query.trim().toLowerCase();
  if (!q) return [];
  const terms = q.split(/\s+/).filter(Boolean);
  const scored: Array<{ rank: number; index: number; entry: FontStyleEntry; isFreeGoogle: boolean }> = [];

  for (let i = 0; i < index.styles.length; i++) {
    const key = index.searchKeys[i]!;
    let matched = true;
    for (const t of terms) {
      if (!key.includes(t)) {
        matched = false;
        break;
      }
    }
    if (!matched) continue;
    const entry = index.styles[i]!;
    const sn = entry.style_name.toLowerCase();
    const fn = entry.family_name.toLowerCase();
    let rank = 4;
    if (sn === q) rank = 0;
    else if (fn === q && /\bregular\b/.test(sn)) rank = 1;
    else if (sn.startsWith(q)) rank = 2;
    else if (fn.startsWith(q)) rank = 3;
    scored.push({
      rank,
      index: i,
      entry,
      isFreeGoogle: index.google.families.has(entry.family_name),
    });
  }

  scored.sort((a, b) =>
    a.rank - b.rank ||
    a.entry.style_name.length - b.entry.style_name.length ||
    a.entry.style_name.localeCompare(b.entry.style_name),
  );
  return scored.slice(0, limit).map(({ index: idx, entry, isFreeGoogle }) => ({ index: idx, entry, isFreeGoogle }));
}

/** Pick a valid Google Fonts CSS2 weight for `family` closest to `desiredWeight`. */
export function resolveCatalogWeight(entry: GoogleCatalogEntry | undefined, desiredWeight: string, italic: boolean): { weight: string; italic: boolean } {
  if (!entry?.variants?.length) return { weight: desiredWeight, italic };
  const target = Number(desiredWeight) || 400;
  const parsed = entry.variants.map((v) => ({
    italic: v.endsWith("i"),
    weight: Number(v.replace(/i$/, "")) || 400,
    raw: v.replace(/i$/, ""),
  }));
  const matchingStyle = parsed.filter((p) => p.italic === italic);
  const pool = matchingStyle.length ? matchingStyle : parsed;
  pool.sort((a, b) => Math.abs(a.weight - target) - Math.abs(b.weight - target));
  const best = pool[0]!;
  return { weight: String(best.weight), italic: best.italic };
}

/** Rank closest substitute fonts for a known indexed style by exact cosine similarity. */
export function rankSubstitutesForStyle(
  index: LoadedFontLookupIndex,
  queryStyleIndex: number,
  options: RankSubstitutesOptions = {},
): FontSubstituteMatch[] {
  const top = Math.max(1, options.top ?? 24);
  const freeOnly = options.freeOnly ?? true;
  const dedupFamily = options.dedupFamily ?? true;
  const excludeSameFamily = options.excludeSameFamily ?? true;
  const minSimilarity = options.minSimilarity ?? -1;

  const { dim, styles, vectors, norms, google } = index;
  if (queryStyleIndex < 0 || queryStyleIndex >= styles.length) return [];
  const qEntry = styles[queryStyleIndex]!;
  const qFamLower = qEntry.family_name.toLowerCase();
  const qNorm = norms[queryStyleIndex]!;
  if (qNorm <= 0) return [];
  const qBase = queryStyleIndex * dim;

  const candidates: FontSubstituteMatch[] = [];
  for (let i = 0; i < styles.length; i++) {
    if (i === queryStyleIndex) continue;
    const s = styles[i]!;
    const isFree = google.families.has(s.family_name);
    if (freeOnly && !isFree) continue;
    if (excludeSameFamily && s.family_name.toLowerCase() === qFamLower) continue;
    const n = norms[i]!;
    if (n <= 0) continue;
    const b = i * dim;
    let dot = 0;
    for (let d = 0; d < dim; d++) {
      dot += vectors[qBase + d]! * vectors[b + d]!;
    }
    const sim = dot / (qNorm * n);
    if (sim < minSimilarity) continue;
    const cat = google.byFamily.get(s.family_name);
    const inferred = inferWeightAndStyle(s.style_name);
    const resolved = isFree ? resolveCatalogWeight(cat, inferred.weight, inferred.italic) : inferred;
    candidates.push({
      index: i,
      styleName: s.style_name,
      familyName: s.family_name,
      foundry: s.foundry ?? "",
      slug: s.slug ?? "",
      source: s.source ?? "",
      similarity: sim,
      isFreeGoogle: isFree,
      category: cat?.category ?? "",
      weight: resolved.weight,
      italic: resolved.italic,
    });
  }

  candidates.sort((a, b) => b.similarity - a.similarity);
  if (!dedupFamily) return candidates.slice(0, top);

  const seen = new Set<string>();
  const out: FontSubstituteMatch[] = [];
  for (const c of candidates) {
    const key = c.familyName.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(c);
    if (out.length >= top) break;
  }
  return out;
}

/** Format a copy-ready Google Fonts `<link>` + CSS snippet for a matched Google family. */
export function buildGoogleFontsSnippet(match: FontSubstituteMatch): string {
  const famEnc = encodeURIComponent(match.familyName).replace(/%20/g, "+");
  const spec = match.italic ? `:ital,wght@1,${match.weight}` : `:wght@${match.weight}`;
  const href = `https://fonts.googleapis.com/css2?family=${famEnc}${spec}&display=swap`;
  const fallback = match.category.toLowerCase().includes("serif") && !match.category.toLowerCase().includes("sans")
    ? "serif"
    : match.category.toLowerCase().includes("mono")
    ? "monospace"
    : "sans-serif";
  const lines = [
    `<link rel="stylesheet" href="${href}">`,
    `font-family: ${JSON.stringify(match.familyName)}, ${fallback};`,
    `font-weight: ${match.weight};`,
  ];
  if (match.italic) lines.push(`font-style: italic;`);
  return lines.join("\n");
}
