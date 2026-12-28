import test from "node:test";
import assert from "node:assert/strict";
import { fitOnArc, rotatedTransform, slopeToAngle, stretchKeyword, unrotatedToImage } from "../src/text-fit.js";

/** A canvas on which every letter is too thin to register. */
function blankDocument() {
  const context = new Proxy({} as Record<string, unknown>, {
    get: (target, name) => name === "getImageData"
      ? (_x: number, _y: number, w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4) })
      : name === "measureText"
        ? (text: string) => ({ width: 60 * text.length, actualBoundingBoxAscent: 70, actualBoundingBoxDescent: 0,
          actualBoundingBoxLeft: 0, actualBoundingBoxRight: 60 * text.length })
        : name in target ? target[name as string] : () => undefined,
    set: (target, name, value) => { target[name as string] = value; return true; },
  });
  return { createElement: () => ({ width: 0, height: 0, getContext: () => context }) } as unknown as Document;
}

test("hairline lettering that never overlaps gives no curved fit instead of an error", () => {
  const target = { mask: new Uint8Array(200 * 100).fill(1), width: 200, height: 100, scale: 1 };
  const face = { family: "Hairline", weight: "400" as const };
  for (const quick of [true, false]) {
    assert.deepEqual(fitOnArc(blankDocument(), { x: 0, y: 0, width: 200, height: 100 }, target,
      { cx: 100, cy: 300, r: 250, dir: 1, mid: -Math.PI / 2 }, { height: 40, span: 160 }, "Design", [face], quick), []);
  }
});

test("stretchKeyword maps OpenType wdth values to Canvas2D fontStretch keywords", () => {
  assert.equal(stretchKeyword(undefined), "normal");
  assert.equal(stretchKeyword(NaN), "normal");
  assert.equal(stretchKeyword(50), "ultra-condensed");
  assert.equal(stretchKeyword(62.5), "extra-condensed");
  assert.equal(stretchKeyword(75), "condensed");
  assert.equal(stretchKeyword(87.5), "semi-condensed");
  assert.equal(stretchKeyword(100), "normal");
  assert.equal(stretchKeyword(112.5), "semi-expanded");
  assert.equal(stretchKeyword(125), "expanded");
  assert.equal(stretchKeyword(150), "extra-expanded");
  assert.equal(stretchKeyword(200), "ultra-expanded");
});

test("fitOnArc propagates face.stretch to ctx.fontStretch when supported", () => {
  const seen: string[] = [];
  const context = new Proxy({ fontStretch: "normal" } as Record<string, unknown>, {
    get: (target, name) => name === "getImageData"
      ? (_x: number, _y: number, w: number, h: number) => ({ data: new Uint8ClampedArray(w * h * 4) })
      : name === "measureText"
        ? (text: string) => ({ width: 50 * text.length, actualBoundingBoxAscent: 60, actualBoundingBoxDescent: 0,
          actualBoundingBoxLeft: 0, actualBoundingBoxRight: 50 * text.length })
        : name in target ? target[name as string] : () => undefined,
    set: (target, name, value) => {
      if (name === "fontStretch") seen.push(String(value));
      target[name as string] = value;
      return true;
    },
  });
  const doc = { createElement: () => ({ width: 0, height: 0, getContext: () => context }) } as unknown as Document;
  const target = { mask: new Uint8Array(200 * 100).fill(1), width: 200, height: 100, scale: 1 };
  fitOnArc(doc, { x: 0, y: 0, width: 200, height: 100 }, target,
    { cx: 100, cy: 300, r: 250, dir: 1, mid: -Math.PI / 2 }, { height: 40, span: 160 },
    "LANTERN", [{ family: "Archivo", weight: "700", stretch: 75 }], true);
  assert.ok(seen.length > 0 && seen.every(s => s === "condensed"), `expected condensed, got ${seen}`);
});

test("slopeToAngle, rotatedTransform, and unrotatedToImage handle horizontal and tilted lines", () => {
  assert.equal(slopeToAngle(0), 0);
  assert.equal(slopeToAngle(Math.tan(1.0 * Math.PI / 180)), 0); // <1.5° snaps to 0
  assert.ok(Math.abs(slopeToAngle(Math.tan(-15 * Math.PI / 180)) - -15) < 0.05);
  assert.ok(Math.abs(slopeToAngle(Math.tan(28 * Math.PI / 180)) - 28) < 0.05);

  assert.equal(rotatedTransform(0, 100, 200), "");
  assert.equal(rotatedTransform(undefined, 100, 200), "");
  assert.equal(rotatedTransform(-15.256, 120.4, 88.6), "rotate(-15.26 120.4 88.6)");

  // Pivot maps back to itself; horizontal offset along un-rotated axis moves along (cos θ, sin θ).
  const p0 = unrotatedToImage(200, 50, 400, 100, 300, 150, 30);
  assert.ok(Math.abs(p0.x - 300) < 1e-6 && Math.abs(p0.y - 150) < 1e-6);
  const p1 = unrotatedToImage(300, 50, 400, 100, 300, 150, 30);
  assert.ok(Math.abs(p1.x - (300 + 100 * Math.cos(Math.PI / 6))) < 1e-6);
  assert.ok(Math.abs(p1.y - (150 + 100 * Math.sin(Math.PI / 6))) < 1e-6);
});
