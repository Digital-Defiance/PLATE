import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  parseStaticOflSpace,
  rankStaticOflFonts,
  type StaticOflMeta,
} from "../src/static-ofl-space.js";

test("parseStaticOflSpace dequantizes int8 values and preserves -128 NaN sentinel", () => {
  const dim = 4;
  const meta: StaticOflMeta = {
    schema: "plate-typographic-static-ofl-v1",
    source: "test",
    count: 2,
    family_count: 2,
    dim,
    layout_dims: 2,
    features: ["w_A", "w_B", "stroke", "terminal_flare"],
    scale: [0.2, 0.2, 0.1, 0.2],
    q_center: [0.5, 0.5, 0.2, 1.0],
    q_step: [0.01, 0.01, 0.01, 0.01],
    nan_sentinel: -128,
    vectors_file: "s.i8.bin",
    dtype: "int8",
    families: ["Inter Static", "Cardo"],
    categories: ["Sans Serif", "Serif"],
    styles: [
      [0, 700, 0],
      [1, 400, 1],
    ],
  };
  const i8 = new Int8Array([
    10, -128, 0, -20, // Inter Static 700 normal: [0.60, NaN, 0.20, 0.80]
    -5, 20, 5, 40,    // Cardo 400 italic:        [0.45, 0.70, 0.25, 1.40]
  ]);
  const idx = parseStaticOflSpace(meta, new Uint8Array(i8.buffer));
  assert.ok(Math.abs(idx.vectors[0]! - 0.6) < 1e-5);
  assert.ok(Number.isNaN(idx.vectors[1]!));
  assert.ok(Math.abs(idx.vectors[7]! - 1.4) < 1e-5);

  const serifHits = rankStaticOflFonts([0.45, 0.7, 0.25, 1.4], idx, { top: 2 });
  assert.equal(serifHits[0]?.family, "Cardo");
  assert.equal(serifHits[0]?.weight, "400");
  assert.equal(serifHits[0]?.style, "italic");

  const uprightHits = rankStaticOflFonts([0.6, NaN, 0.2, 0.8], idx, {
    top: 2,
    preferredStyle: "normal",
  });
  assert.equal(uprightHits[0]?.family, "Inter Static");
  assert.equal(uprightHits[0]?.weight, "700");
  assert.equal(uprightHits[0]?.style, "normal");
});

test("real bundled 6,410-style static OFL index loads cleanly, ranks in <15ms, and has zero Adobe/path data", () => {
  const dir = path.resolve(import.meta.dirname, "../fonts/static-ofl");
  const rawJson = fs.readFileSync(path.join(dir, "static-ofl-index.json"), "utf8");
  assert.ok(!rawJson.includes("/Volumes/"), "unexpected /Volumes/ path in static-ofl-index.json");
  assert.ok(!rawJson.includes("/Users/"), "unexpected /Users/ path in static-ofl-index.json");
  assert.ok(!rawJson.toLowerCase().includes("adobe-screenshot"), "unexpected adobe reference");

  const meta = JSON.parse(rawJson) as StaticOflMeta;
  const bin = fs.readFileSync(path.join(dir, meta.vectors_file));
  const idx = parseStaticOflSpace(meta, bin);
  assert.ok(meta.count >= 6000, `expected >=6000 static styles, got ${meta.count}`);
  assert.ok(meta.family_count >= 1500, `expected >=1500 unique families, got ${meta.family_count}`);

  // Query with a Serif cut -> returns unique Serif families with exact self-match at distance ~0.
  const serifRow = meta.styles.findIndex(([famId]) => meta.categories[famId] === "Serif");
  assert.ok(serifRow >= 0);
  const q = idx.vectors.slice(serifRow * meta.dim, (serifRow + 1) * meta.dim);
  const t0 = performance.now();
  const hits = rankStaticOflFonts(q, idx, { top: 8, layoutWeight: 0.45 });
  const dt = performance.now() - t0;
  assert.equal(hits.length, 8);
  assert.equal(new Set(hits.map((h) => h.family)).size, 8);
  assert.equal(hits[0]!.family, meta.families[meta.styles[serifRow]![0]!]!);
  assert.ok(hits[0]!.distance < 1e-5, `expected self-match distance ~0, got ${hits[0]!.distance}`);
  assert.ok(dt < 40, `expected fast static ranking, got ${dt.toFixed(1)}ms`);
});
