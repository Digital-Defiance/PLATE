/** Coverage is the union of the family's faces. A particular style may differ. */
const ranges: readonly (readonly [number, number])[] = [
  [0x20, 0x24f], [0x1e00, 0x1eff], [0x2000, 0x206f],
  [0x20a0, 0x20cf], [0x2100, 0x214f], [0x2190, 0x21ff], [0x25a0, 0x25ff],
];

export interface GoogleCoverageIndex {
  version: number;
  families: Record<string, string>;
  unicode_families?: Record<string, string>;
}

const rangeCache = new Map<string, [number, number][]>();

function decodeRanges(encoded: string): [number, number][] | null {
  const cached = rangeCache.get(encoded);
  if (cached) return cached;
  let bytes: string;
  try { bytes = atob(encoded); } catch { return null; }
  let cursor = 0, previous = -1;
  const ranges: [number, number][] = [];
  const read = () => {
    let value = 0, factor = 1;
    for (let i = 0; i < 4 && cursor < bytes.length; i++) {
      const byte = bytes.charCodeAt(cursor++);
      value += (byte & 127) * factor;
      if (!(byte & 128)) return value;
      factor *= 128;
    }
    return -1;
  };
  while (cursor < bytes.length) {
    const gap = read(), length = read();
    const start = previous + 1 + gap, end = start + length;
    if (gap < 0 || length < 0 || start <= previous || end > 0x10ffff) return null;
    ranges.push([start, end]);
    previous = end;
  }
  if (!ranges.length) return null;
  rangeCache.set(encoded, ranges);
  return ranges;
}

function contains(ranges: [number, number][], cp: number): boolean {
  let lo = 0, hi = ranges.length - 1;
  while (lo <= hi) {
    const mid = (lo + hi) >>> 1, [start, end] = ranges[mid]!;
    if (cp < start) hi = mid - 1;
    else if (cp > end) lo = mid + 1;
    else return true;
  }
  return false;
}

export function coverageForText(encoded: string | undefined, text: string,
  unicodeEncoded?: string): "missing" | "unknown" | "covered" {
  if (unicodeEncoded) {
    const unicodeRanges = decodeRanges(unicodeEncoded);
    if (!unicodeRanges) return "unknown";
    let unknown = false;
    for (const char of text.normalize("NFC")) {
      if (/\s/u.test(char)) continue;
      if (/\p{Default_Ignorable_Code_Point}/u.test(char)) { unknown = true; continue; }
      if (!contains(unicodeRanges, char.codePointAt(0)!)) {
        // A font may support the decomposed form through its text shaper.
        const parts = Array.from(char.normalize("NFD"));
        if (parts.length > 1 && parts.every(p => contains(unicodeRanges, p.codePointAt(0)!))) {
          unknown = true;
          continue;
        }
        return "missing";
      }
    }
    return unknown ? "unknown" : "covered";
  }
  if (!encoded) return "unknown";
  let bytes: string;
  try { bytes = atob(encoded); } catch { return "unknown"; }
  const count = ranges.reduce((sum, [lo, hi]) => sum + hi - lo + 1, 0);
  if (bytes.length !== Math.ceil(count / 8)) return "unknown";
  let unknown = false;
  for (const char of text.normalize("NFC")) {
    const cp = char.codePointAt(0)!;
    if (/\s/u.test(char)) continue;
    let offset = 0, index = -1;
    for (const [lo, hi] of ranges) {
      if (cp >= lo && cp <= hi) { index = offset + cp - lo; break; }
      offset += hi - lo + 1;
    }
    if (index < 0) { unknown = true; continue; }
    if (!(bytes.charCodeAt(index >> 3) & (1 << (index & 7)))) return "missing";
  }
  return unknown ? "unknown" : "covered";
}
