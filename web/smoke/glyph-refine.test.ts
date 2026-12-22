import assert from "node:assert/strict";
import test from "node:test";
import { refineGlyphs } from "../src/glyph-refine.js";

function mask(width: number, rows: number[][]) {
  const result = new Uint8Array(width * rows.length);
  rows.forEach((row, y) => row.forEach(x => { result[y * width + x] = 1; }));
  return result;
}

test("moves separated glyphs toward source ink and reports the improved overlap", () => {
  const target = mask(12, [[], [3, 4, 6, 7], []]);
  const rendered = mask(12, [[], [2, 3, 7, 8], []]);
  assert.deepEqual(refineGlyphs("A B", target, rendered, 12, 1, 2),
    { offsets: [1, 0, -2], score: 1 });
  assert.deepEqual(refineGlyphs("AB", target, rendered, 12, 2, 2),
    { offsets: [.5, -1], score: 1 });
  assert.deepEqual(refineGlyphs("A.", target, rendered, 12, 1, 2),
    { offsets: [1, -2], score: 1 });
});

test("keeps touching, unsupported, already matching and bounded glyphs unchanged", () => {
  const a = mask(8, [[1, 2, 3, 4]]);
  const b = mask(8, [[2, 3, 4, 5]]);
  assert.deepEqual(refineGlyphs("AB", a, b, 8, 1, 4).offsets, []);
  assert.deepEqual(refineGlyphs("ab", a, b, 8, 1, 4).offsets, []);
  assert.deepEqual(refineGlyphs("A", a, a, 8, 1, 4), { offsets: [], score: 1 });
  assert.deepEqual(refineGlyphs("A", a, b, 8, 1, 0).offsets, []);
  assert.throws(() => refineGlyphs("A", a, b, 0, 1, 1), RangeError);
});
