import test from "node:test";
import assert from "node:assert/strict";
import { fitOnArc } from "../src/text-fit.js";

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
