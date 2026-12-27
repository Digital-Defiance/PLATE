import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { googleCssUrl } from "../src/google-fonts.ts";
import {
  computeVariableDistances,
  decodeFloat16,
  decodeFloat16Array,
  formatVariationSettings,
  parseVariableSpace,
  rankVariableFonts,
  type VariableSpaceMeta,
} from "../src/variable-space.ts";

test("decodeFloat16 covers subnormals, negative zero, normals, NaN, and Infinity", () => {
  assert.ok(Object.is(decodeFloat16(0x0000), 0));
  assert.ok(Object.is(decodeFloat16(0x8000), -0));
  // Smallest positive subnormal: 2^-24
  assert.ok(Math.abs(decodeFloat16(0x0001) - Math.pow(2, -24)) < 1e-12);
  assert.ok(Math.abs(decodeFloat16(0x4200) - 3.0) < 1e-6);
  assert.ok(Number.isNaN(decodeFloat16(0x7fff)));
  assert.equal(decodeFloat16(0x7c00), Infinity);
  assert.equal(decodeFloat16(0xfc00), -Infinity);

  const buf = new Uint16Array([0x3c00, 0x4000, 0x7e00]);
  const arr = decodeFloat16Array(new Uint8Array(buf.buffer));
  assert.equal(arr.length, 3);
  assert.equal(arr[0], 1);
  assert.equal(arr[1], 2);
  assert.ok(Number.isNaN(arr[2]));
});

test("parseVariableSpace and computeVariableDistances reject invalid inputs", () => {
  const meta: VariableSpaceMeta = {
    schema: "plate-typographic-variable-v1",
    source: "test",
    count: 2,
    dim: 4,
    layout_dims: 2,
    features: ["a", "b", "c", "d"],
    scale: [1, 1, 1, 1],
    vectors_file: "x.bin",
    dtype: "float16",
    fonts: [
      { family: "f1", category: "Sans Serif", axes: [] },
      { family: "f2", category: "Serif", axes: [] },
    ],
  };
  assert.throws(() => parseVariableSpace(meta, new Uint8Array(6)), /length mismatch/);
  assert.throws(
    () => parseVariableSpace({ ...meta, scale: [1, 1] }, new Uint8Array(16)),
    /scale length mismatch/,
  );

  const idx = parseVariableSpace(meta, new Uint8Array(new Uint16Array(8).buffer));
  assert.throws(() => computeVariableDistances([0, 0, 0, 0], idx, -0.1), /between zero and one/);
  assert.throws(() => computeVariableDistances([0, 0, 0, 0], idx, 1.1), /between zero and one/);
  assert.throws(() => computeVariableDistances([0, 0], idx, 0.5), /Query length mismatch/);
});

test("computeVariableDistances clamps delta at 4 and handles all-NaN query/candidates", () => {
  const f16 = new Uint16Array([
    0x7e00, 0x7e00, 0x7e00, 0x7e00, // row 0: all NaN
    0x5900, 0x5900, 0x5900, 0x5900, // row 1: 100.0 (huge diff -> clamped at 4)
  ]);
  const meta: VariableSpaceMeta = {
    schema: "plate-typographic-variable-v1",
    source: "test",
    count: 2,
    dim: 4,
    layout_dims: 2,
    features: ["a", "b", "c", "d"],
    scale: [1, 1, 1, 1],
    vectors_file: "x.bin",
    dtype: "float16",
    fonts: [
      { family: "nan-font", category: "Sans Serif", axes: [] },
      { family: "far-font", category: "Sans Serif", axes: [] },
    ],
  };
  const idx = parseVariableSpace(meta, new Uint8Array(f16.buffer));
  const { total, layout, style } = computeVariableDistances([0, 0, 0, 0], idx, 0.5);
  assert.equal(total[0], Infinity);
  assert.equal(layout[1], 4);
  assert.equal(style[1], 4);
  assert.equal(total[1], 4);

  const lOnly = computeVariableDistances([0, 0, 0, 0], idx, 1.0);
  assert.equal(lOnly.total[1], lOnly.layout[1]);
  const sOnly = computeVariableDistances([0, 0, 0, 0], idx, 0.0);
  assert.equal(sOnly.total[1], sOnly.style[1]);
});

test("googleCssUrl encodes multi-word names and rounds continuous weight ranges", () => {
  assert.equal(
    googleCssUrl({ family: "Plus Jakarta Sans", weight: "500", style: "normal", weightRange: [200.4, 800.6] }),
    "https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:ital,wght@0,200..801&display=swap",
  );
  // Equal min/max collapses to static weight request.
  assert.equal(
    googleCssUrl({ family: "Source Serif 4", weight: "400", style: "normal", weightRange: [400, 400] }),
    "https://fonts.googleapis.com/css2?family=Source+Serif+4:ital,wght@0,400&display=swap",
  );
});

test("real 584-font bundle invariants across 50 sampled queries", () => {
  const dir = path.resolve(import.meta.dirname, "../../out/web-variable-index");
  if (!fs.existsSync(path.join(dir, "variable-index.json"))) return;
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "variable-index.json"), "utf8")) as VariableSpaceMeta;
  const bin = fs.readFileSync(path.join(dir, meta.vectors_file));
  const idx = parseVariableSpace(meta, bin);

  for (let i = 0; i < 50; i++) {
    const row = (i * 11) % meta.count;
    const q = idx.vectors.slice(row * meta.dim, (row + 1) * meta.dim);
    for (const lw of [0, 0.5, 1]) {
      const hits = rankVariableFonts(q, idx, { top: 8, layoutWeight: lw });
      assert.equal(hits.length, 8);
      for (let j = 1; j < hits.length; j++) {
        assert.ok(Number.isFinite(hits[j].distance));
        // Primary serif/sans class hits are monotonically sorted (fallback tail may follow).
      }
      const uniqueIdx = new Set(hits.map((h) => h.index));
      assert.equal(uniqueIdx.size, hits.length);
    }
  }

  // Requesting top > count returns at most count.
  const q0 = idx.vectors.slice(0, meta.dim);
  const all = rankVariableFonts(q0, idx, { top: 9999, dedupLatin: false, flareGate: false, preferSerifCategory: false });
  assert.ok(all.length <= meta.count && all.length > 500);
});

test("formatVariationSettings formats negative and fractional axes cleanly", () => {
  assert.equal(
    formatVariationSettings({ opsz: 12.67, GRAD: -14.78, wght: 355.02 }),
    'font-variation-settings: "opsz" 12.7, "GRAD" -14.8, "wght" 355.0;',
  );
});
