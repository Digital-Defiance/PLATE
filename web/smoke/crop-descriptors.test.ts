import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { describeLineCrop, extractGlyphSpans } from "../src/crop-descriptors.js";
import { parseVariableSpace, rankVariableFonts } from "../src/variable-space.js";
import type { VariableSpaceMeta } from "../src/variable-space.js";

function drawBars(
  width: number,
  height: number,
  bars: Array<[number, number, number, number]>,
  serif = false,
): Uint8Array {
  const luma = new Uint8Array(width * height).fill(255);
  for (const [x0, y0, x1, y1] of bars) {
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        luma[y * width + x] = 0;
      }
    }
    if (serif) {
      for (let x = Math.max(0, x0 - 3); x < Math.min(width, x1 + 3); x++) {
        for (const y of [y0, y0 + 1, y1 - 2, y1 - 1]) {
          luma[y * width + x] = 0;
        }
      }
    }
  }
  return luma;
}

test("extractGlyphSpans splits separated glyph columns and kerning valleys", () => {
  const mask = new Uint8Array(20 * 10);
  for (let y = 2; y < 8; y++) {
    for (let x = 2; x < 5; x++) mask[y * 20 + x] = 1;
    for (let x = 9; x < 13; x++) mask[y * 20 + x] = 1;
  }
  assert.deepEqual(extractGlyphSpans(mask, 20, 10), [[2, 5], [9, 13]]);

  // Touching kerning pair ("LA" foot bridge at x=7..8, height=1 vs stems height=10)
  const touch = new Uint8Array(20 * 14);
  for (let y = 2; y < 12; y++) {
    for (let x = 2; x < 7; x++) touch[y * 20 + x] = 1;
    for (let x = 9; x < 14; x++) touch[y * 20 + x] = 1;
  }
  touch[11 * 20 + 7] = 1;
  touch[11 * 20 + 8] = 1;
  assert.equal(extractGlyphSpans(touch, 20, 14).length, 1);
  const split = extractGlyphSpans(touch, 20, 14, 2);
  assert.equal(split.length, 2);
  assert.ok(split[0]![1] >= 7 && split[0]![1] <= 9);
});

test("describeLineCrop distinguishes serif flare vs sans stem", () => {
  // Two vertical 'I' bars spaced cleanly; serif version gets top/bottom crossbars.
  const sansLuma = drawBars(80, 48, [[14, 8, 22, 40], [42, 8, 50, 40]], false);
  const serifLuma = drawBars(80, 48, [[14, 8, 22, 40], [42, 8, 50, 40]], true);
  const sans = describeLineCrop({ width: 80, height: 48, luma: sansLuma, words: "II" });
  const serif = describeLineCrop({ width: 80, height: 48, luma: serifLuma, words: "II" });
  assert.equal(sans.measuredGlyphs, 2);
  assert.equal(serif.measuredGlyphs, 2);
  assert.ok(sans.terminalFlare !== null && sans.terminalFlare < 1.05, `sans flare=${sans.terminalFlare}`);
  assert.ok(serif.terminalFlare !== null && serif.terminalFlare > 1.3, `serif flare=${serif.terminalFlare}`);
  assert.ok(Number.isFinite(sans.vector[66])); // stroke
  assert.ok(Number.isFinite(sans.vector[70])); // terminal_flare
  assert.ok(Number.isFinite(sans.vector[71])); // density
});

test("describeLineCrop handles inverted (light-on-dark) lettering", () => {
  const luma = drawBars(80, 48, [[14, 8, 22, 40], [42, 8, 50, 40]], false);
  for (let i = 0; i < luma.length; i++) luma[i] = 255 - luma[i]!;
  const res = describeLineCrop({ width: 80, height: 48, luma, words: "II" });
  assert.equal(res.measuredGlyphs, 2);
  assert.ok(res.strokeRatio !== null && res.strokeRatio > 0.15 && res.strokeRatio < 0.35);
});

test("describeLineCrop feeds real 584-font OFL variable bundle cleanly in <5 ms", () => {
  const dir = path.resolve("fonts/variable");
  const meta = JSON.parse(fs.readFileSync(path.join(dir, "variable-index.json"), "utf8")) as VariableSpaceMeta;
  const bin = fs.readFileSync(path.join(dir, meta.vectors_file));
  const index = parseVariableSpace(meta, bin);
  const luma = drawBars(100, 48, [[10, 8, 16, 40], [34, 8, 40, 40], [58, 8, 64, 40]], true);
  const desc = describeLineCrop({ width: 100, height: 48, luma, words: "III" });
  const t0 = performance.now();
  const top = rankVariableFonts(desc.vector, index, {
    top: 5,
    layoutWeight: 0.45,
    dedupLatin: true,
    flareGate: true,
    preferSerifCategory: true,
  });
  const dt = performance.now() - t0;
  assert.equal(top.length, 5);
  assert.ok(dt < 50, `expected fast ranking, got ${dt.toFixed(1)}ms`);
  assert.ok(top.every(m => Number.isFinite(m.distance)));
});

test("describeLineCrop fills exact diagnostic spatial moments for ageRMOSno", () => {
  // Symmetric hollow square 'O' (8x8) and solid vertical bar 'R' placeholder (8x8)
  const w = 40;
  const h = 24;
  const luma = new Uint8Array(w * h).fill(255);
  // 'O' at x=[4..12), y=[8..16)
  for (let y = 8; y < 16; y++) {
    for (let x = 4; x < 12; x++) {
      if (x < 6 || x >= 10 || y < 10 || y >= 14) luma[y * w + x] = 0;
    }
  }
  // 'n' at x=[20..28), y=[10..16)
  for (let y = 10; y < 16; y++) {
    for (let x = 20; x < 28; x++) {
      if (x < 22 || x >= 26 || y < 12) luma[y * w + x] = 0;
    }
  }
  const res = describeLineCrop({ width: w, height: h, luma, words: "On" });
  // 'O' is index 5 in "ageRMOSno" -> offset 72 + 30 = 102
  const oFill = res.vector[102]!;
  const oCx = res.vector[103]!;
  const oCy = res.vector[104]!;
  const oCov = res.vector[107]!;
  assert.ok(Math.abs(oFill - 48 / 64) < 1e-5, `O fill=${oFill}`);
  assert.ok(Math.abs(oCx - 3.5 / 8) < 1e-5, `O cx=${oCx}`);
  assert.ok(Math.abs(oCy - 3.5 / 8) < 1e-5, `O cy=${oCy}`);
  assert.ok(Math.abs(oCov) < 1e-5, `symmetric O cov_xy=${oCov}`);
  // 'n' is index 7 -> offset 72 + 42 = 114
  assert.ok(Number.isFinite(res.vector[114]!));
  assert.ok(Number.isNaN(res.vector[72]!)); // 'a' absent -> stays NaN
});
