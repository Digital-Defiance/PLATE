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
  if (!/^[A-Z0-9 .,]+$/.test(words) || !ink || !Number.isFinite(maxShift)) return unchanged;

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
