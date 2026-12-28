import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  decodeFloat16,
  decodeQueryVector,
  encodeFloat16,
  encodeQueryVector,
  formatVariationSettings,
  parseVariableSpace,
  rankVariableFonts,
  type VariableSpaceMeta,
} from "../src/variable-space.ts";

test("decodeFloat16 handles zero, finite values, NaN, and Infinity", () => {
  assert.equal(decodeFloat16(0x0000), 0);
  assert.ok(Math.abs(decodeFloat16(0x3c00) - 1.0) < 1e-6);
  assert.ok(Math.abs(decodeFloat16(0xc000) - -2.0) < 1e-6);
  assert.ok(Number.isNaN(decodeFloat16(0x7e00)));
  assert.equal(decodeFloat16(0x7c00), Infinity);
  assert.equal(decodeFloat16(0xfc00), -Infinity);
});

test("rankVariableFonts collapses multi-script clones and upgrades to Latin name", () => {
  const dim = 126;
  const count = 4;
  const features = Array.from({ length: dim }, (_, i) => (i === 70 ? "terminal_flare" : `f${i}`));
  const scale = Array.from({ length: dim }, () => 0.25);
  const f16 = new Uint16Array(count * dim);
  // Fill all finite 0.5 (0x3800), then set terminal_flare for sans clones vs serif.
  f16.fill(0x3800);
  const meta: VariableSpaceMeta = {
    schema: "plate-typographic-variable-v1",
    source: "test",
    count,
    dim,
    layout_dims: 66,
    features,
    scale,
    vectors_file: "v.f16.bin",
    dtype: "float16",
    fonts: [
      { family: "anek telugu", category: "Sans Serif", axes: [] },
      { family: "anek tamil", category: "Sans Serif", axes: [] },
      { family: "anek latin", category: "Sans Serif", axes: [] },
      { family: "kreon", category: "Serif", axes: [] },
    ],
  };
  // Give kreon a serif flare (1.5 -> 0x3e00)
  f16[3 * dim + 70] = 0x3e00;
  const idx = parseVariableSpace(meta, new Uint8Array(f16.buffer));

  // Sans query should prefer "anek latin" even with top=1.
  const qSans = Array.from({ length: dim }, () => 0.5);
  const sansHits = rankVariableFonts(qSans, idx, { top: 1 });
  assert.equal(sansHits[0].family, "anek latin");

  // Serif query should pick "kreon".
  const qSerif = Array.from({ length: dim }, () => 0.5);
  qSerif[70] = 1.4;
  const serifHits = rankVariableFonts(qSerif, idx, { top: 1 });
  assert.equal(serifHits[0].family, "kreon");
});

test("real exported 584-font bundle loads and matches self with zero distance", () => {
  const dir = path.resolve(import.meta.dirname, "../../out/web-variable-index");
  if (!fs.existsSync(path.join(dir, "variable-index.json"))) return;
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "variable-index.json"), "utf8")) as VariableSpaceMeta;
  const bin = fs.readFileSync(path.join(dir, meta.vectors_file));
  const idx = parseVariableSpace(meta, bin);
  assert.equal(idx.meta.count, 584);

  const kreonI = idx.meta.fonts.findIndex((f) => f.family === "kreon");
  assert.ok(kreonI >= 0);
  const query = idx.vectors.slice(kreonI * idx.meta.dim, (kreonI + 1) * idx.meta.dim);
  const hits = rankVariableFonts(query, idx, { top: 3 });
  assert.equal(hits[0].family, "kreon");
  assert.ok(hits[0].distance < 1e-6);

  // When multi-instance presets are exported, non-default rows retrieve the exact family + presetAxes!
  if (idx.meta.instances && idx.meta.instances.length > idx.meta.count) {
    const nonDefaultRow = idx.meta.instances.findIndex(
      (inst, r) => r >= idx.meta.count && typeof inst.a.wght === "number" && inst.a.wght >= 700,
    );
    assert.ok(nonDefaultRow >= idx.meta.count);
    const targetInst = idx.meta.instances[nonDefaultRow]!;
    const boldQuery = idx.vectors.slice(nonDefaultRow * idx.meta.dim, (nonDefaultRow + 1) * idx.meta.dim);
    const boldHits = rankVariableFonts(boldQuery, idx, { top: 5, dedupLatin: false });
    assert.equal(boldHits[0].index, targetInst.f);
    assert.ok((boldHits[0].presetAxes?.wght ?? 0) >= 700, `expected bold preset, got ${JSON.stringify(boldHits[0].presetAxes)}`);
    assert.equal(new Set(boldHits.map((h) => h.index)).size, boldHits.length);
  }
});

test("formatVariationSettings produces valid CSS declaration", () => {
  assert.equal(
    formatVariationSettings({ wght: 693.73, wdth: 55.37 }),
    'font-variation-settings: "wght" 693.7, "wdth" 55.4;',
  );
});

test("encodeFloat16 and encodeQueryVector/decodeQueryVector round-trip NaNs and finite values URL-safely", () => {
  assert.equal(decodeFloat16(encodeFloat16(0)), 0);
  assert.ok(Number.isNaN(decodeFloat16(encodeFloat16(NaN))));
  assert.equal(decodeFloat16(encodeFloat16(Infinity)), Infinity);
  assert.equal(decodeFloat16(encodeFloat16(-Infinity)), -Infinity);
  assert.ok(Math.abs(decodeFloat16(encodeFloat16(1.375)) - 1.375) < 1e-3);

  const vec = new Float32Array(126);
  for (let i = 0; i < 126; i++) {
    vec[i] = i % 5 === 0 ? NaN : (i - 60) * 0.025;
  }
  const encoded = encodeQueryVector(vec);
  assert.match(encoded, /^[A-Za-z0-9_-]+$/);
  assert.equal(encoded.length, 336);

  const decoded = decodeQueryVector(encoded, 126);
  assert.ok(decoded !== null);
  assert.equal(decoded.length, 126);
  for (let i = 0; i < 126; i++) {
    if (i % 5 === 0) assert.ok(Number.isNaN(decoded[i]!));
    else assert.ok(Math.abs(decoded[i]! - vec[i]!) < 2e-3, `dim ${i}: ${decoded[i]} vs ${vec[i]}`);
  }
  assert.equal(decodeQueryVector("bad!chars", 126), null);
  assert.equal(decodeQueryVector("AAAA", 126), null);
});
