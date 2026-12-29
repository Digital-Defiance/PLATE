import assert from "node:assert/strict";
import test from "node:test";
import { mergeArcWordChains, type ChainPiece, type LineChain } from "../src/text-fit.js";

function arcPiece(cx: number, cy: number, size = 20, layer = 1): ChainPiece {
  return { cx, cy, x0: cx - size / 2, y0: cy - size / 2, x1: cx + size / 2, y1: cy + size / 2, size, area: 120, fill: 0.3, layer };
}

function makeWordOnCircle(cx0: number, cy0: number, r: number, anglesDeg: number[], size = 20): LineChain {
  const members = anglesDeg.map(deg => {
    const t = (deg * Math.PI) / 180;
    return arcPiece(cx0 + r * Math.cos(t), cy0 + r * Math.sin(t), size);
  });
  return { members, size, model: "circle" };
}

test("mergeArcWordChains joins two co-circular seal words with a word-sized angular gap", () => {
  const word1 = makeWordOnCircle(300, 300, 180, [-140, -131, -122, -113, -104]);
  const word2 = makeWordOnCircle(300, 300, 180, [-84, -75, -66, -57, -48]); // gap ~20° * 180 ≈ 63px ≈ 3.1 * 20
  const merged = mergeArcWordChains([word1, word2]);
  assert.equal(merged.length, 1);
  assert.equal(merged[0]!.model, "circle");
  assert.equal(merged[0]!.members.length, 10);
});

test("mergeArcWordChains keeps opposite arcs on the same seal separate", () => {
  const top = makeWordOnCircle(300, 300, 180, [-120, -110, -100, -90]);
  const bottom = makeWordOnCircle(300, 300, 180, [60, 70, 80, 90]);
  const merged = mergeArcWordChains([top, bottom]);
  assert.equal(merged.length, 2);
});

test("mergeArcWordChains absorbs a 2-letter connector word ('OF') between curved seal words", () => {
  const city = makeWordOnCircle(300, 300, 180, [-145, -136, -127, -118]);
  const ofBridge: LineChain = {
    members: [-99, -90].map(deg => {
      const t = (deg * Math.PI) / 180;
      return arcPiece(300 + 180 * Math.cos(t), 300 + 180 * Math.sin(t), 20);
    }),
    size: 20,
    model: "line",
  };
  const portland = makeWordOnCircle(300, 300, 180, [-71, -62, -53, -44]);
  const merged = mergeArcWordChains([city, ofBridge, portland]);
  assert.equal(merged.length, 1);
  assert.equal(merged[0]!.model, "circle");
  assert.equal(merged[0]!.members.length, 10);
});

test("mergeArcWordChains does not merge collinear straight lines into giant circles", () => {
  const a: LineChain = { members: [0, 22, 44, 66].map(x => arcPiece(100 + x, 100)), size: 20, model: "line" };
  const b: LineChain = { members: [110, 132, 154, 176].map(x => arcPiece(100 + x, 100)), size: 20, model: "line" };
  const merged = mergeArcWordChains([a, b]);
  assert.equal(merged.length, 2);
});
