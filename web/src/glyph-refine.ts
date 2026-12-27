import { canPositionLatin } from "./lettering-unicode.js";

/** Refine separated uppercase glyphs against the source ink mask.
 * Coordinates are in the fitting canvas, before conversion to SVG units.
 */
export function refineGlyphs(words: string, target: Uint8Array, rendered: Uint8Array,
  width: number, scale: number, maxShift: number): { offsets: number[]; score: number } {
  if (!Number.isInteger(width) || width <= 0 || target.length !== rendered.length ||
    target.length % width || !Number.isFinite(scale) || scale <= 0) {
    throw new RangeError("Invalid glyph mask dimensions or scale");
  }
  let intersection = 0, union = 0, ink = 0;
  for (let i = 0; i < target.length; i++) {
    const a = !!target[i], b = !!rendered[i];
    if (a && b) intersection++;
    if (a || b) union++;
    if (b) ink++;
  }
  const score = union ? intersection / union : 0;
  const unchanged = { offsets: [], score };
  if (!canPositionLatin(words) || !ink || !Number.isFinite(maxShift)) return unchanged;

  const columns = new Uint8Array(width);
  for (let i = 0; i < rendered.length; i++) if (rendered[i]) columns[i % width] = 1;
  const glyphs: { start: number; end: number; pixels: number[] }[] = [];
  for (let x = 0; x < width; x++) {
    if (!columns[x]) continue;
    if (x > 0 && columns[x - 1]) glyphs.at(-1)!.end = x;
    else glyphs.push({ start: x, end: x, pixels: [] });
  }
  if (glyphs.length !== words.replaceAll(" ", "").length) return unchanged;
  for (const glyph of glyphs) {
    for (let y = 0; y < rendered.length / width; y++) {
      for (let x = glyph.start; x <= glyph.end; x++) {
        const i = y * width + x;
        if (rendered[i]) glyph.pixels.push(i);
      }
    }
  }
  const shifts = glyphs.map(() => 0);
  const limit = Math.max(0, Math.min(12, Math.floor(maxShift)));
  for (const index of [...glyphs.keys(), ...Array.from(glyphs.keys()).reverse()]) {
    const glyph = glyphs[index]!;
    const hitCount = (shift: number) => {
      let hits = 0;
      for (const i of glyph.pixels) if (target[i + shift]) hits++;
      return hits;
    };
    let best = shifts[index]!, hits = hitCount(best);
    for (let shift = -limit; shift <= limit; shift++) {
      if (glyph.start + shift < 0 || glyph.end + shift >= width) continue;
      const previous = glyphs[index - 1], next = glyphs[index + 1];
      if (previous && glyph.start + shift <= previous.end + shifts[index - 1]!) continue;
      if (next && glyph.end + shift >= next.start + shifts[index + 1]!) continue;
      const candidate = hitCount(shift);
      if (candidate > hits || (candidate === hits && Math.abs(shift) < Math.abs(best))) {
        best = shift;
        hits = candidate;
      }
    }
    shifts[index] = best;
  }
  const movedHits = glyphs.reduce((sum, glyph, i) =>
    sum + glyph.pixels.reduce((hits, pixel) => hits + Number(!!target[pixel + shifts[i]!]), 0), 0);
  // With non-overlapping glyph bounds, the rendered ink count remains constant.
  const targetInk = union + intersection - ink;
  const refinedScore = movedHits / (targetInk + ink - movedHits);
  if (refinedScore < score + .005) return unchanged;
  let glyphIndex = 0, previousShift = 0;
  const offsets = Array.from(words, char => {
    if (char === " ") return 0;
    const shift = shifts[glyphIndex++]!;
    const delta = (shift - previousShift) / scale;
    previousShift = shift;
    return delta;
  });
  return { offsets, score: refinedScore };
}

/** Refine separately rendered glyphs, including pairs whose ink touches. */
export function refinePositionedGlyphs(words: string, target: Uint8Array, glyphMasks: Uint8Array[],
  width: number, scale: number, maxShift: number): { offsets: number[]; score: number } | null {
  const chars = Array.from(words);
  if (!canPositionLatin(words) || !Number.isInteger(width) || width <= 0 ||
      target.length % width || !Number.isFinite(scale) || scale <= 0 || !Number.isFinite(maxShift) ||
      glyphMasks.length !== chars.filter(c => c !== " ").length ||
      glyphMasks.some(mask => mask.length !== target.length)) return null;
  const glyphs = glyphMasks.map(mask => {
    const pixels: number[] = [];
    for (let i = 0; i < mask.length; i++) if (mask[i]) pixels.push(i);
    return pixels;
  });
  if (glyphs.some(pixels => !pixels.length)) return null;
  const centres = glyphs.map(pixels => pixels.reduce((sum, p) => sum + p % width, 0) / pixels.length);
  const occupancy = new Uint16Array(target.length);
  const shifts = glyphs.map(() => 0);
  const targetInk = target.reduce((sum, value) => sum + Number(!!value), 0);
  let ink = 0, hits = 0;
  function add(index: number, shift: number, direction: 1 | -1) {
    for (const pixel of glyphs[index]!) {
      const p = pixel + shift;
      if (direction === 1) {
        if (!occupancy[p]) { ink++; if (target[p]) hits++; }
        occupancy[p] = occupancy[p]! + 1;
      } else {
        occupancy[p] = occupancy[p]! - 1;
        if (!occupancy[p]) { ink--; if (target[p]) hits--; }
      }
    }
  }
  for (let i = 0; i < glyphs.length; i++) add(i, 0, 1);
  const score = () => hits / Math.max(1, targetInk + ink - hits);
  const initial = score();
  const limit = Math.max(0, Math.min(12, Math.floor(maxShift)));
  for (const i of [...glyphs.keys(), ...Array.from(glyphs.keys()).reverse()]) {
    const old = shifts[i]!;
    add(i, old, -1);
    let best = old, bestScore = -1;
    for (let shift = -limit; shift <= limit; shift++) {
      if (i > 0 && centres[i]! + shift <= centres[i - 1]! + shifts[i - 1]!) continue;
      if (i + 1 < glyphs.length && centres[i]! + shift >= centres[i + 1]! + shifts[i + 1]!) continue;
      if (glyphs[i]!.some(p => p % width + shift < 0 || p % width + shift >= width)) continue;
      add(i, shift, 1);
      const value = score();
      add(i, shift, -1);
      if (value > bestScore || (value === bestScore && Math.abs(shift) < Math.abs(best))) {
        best = shift; bestScore = value;
      }
    }
    shifts[i] = best;
    add(i, best, 1);
  }
  const refined = score();
  if (refined < initial + .005) return { offsets: [], score: initial };
  let index = 0, previous = 0;
  const offsets = chars.map(char => {
    if (char === " ") return 0;
    const shift = shifts[index++]!;
    const delta = (shift - previous) / scale;
    previous = shift;
    return delta;
  });
  return { offsets, score: refined };
}
