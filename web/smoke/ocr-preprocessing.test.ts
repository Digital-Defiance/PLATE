import { test } from "node:test";
import assert from "node:assert/strict";
import { grayscaleOcrPixels } from "../src/text-fit.js";

function image(values: number[]) {
  return Uint8ClampedArray.from(values.flatMap(v => [v, v, v, 255]));
}

test("alternate OCR keeps antialiasing and normalizes dark backgrounds", () => {
  const white = image([255, 255, 255, 255, 80, 255, 255, 180, 255]);
  const dark = image([0, 0, 0, 0, 175, 0, 0, 75, 0]);
  assert.deepEqual(grayscaleOcrPixels(white, 3, 3), white);
  assert.deepEqual(grayscaleOcrPixels(dark, 3, 3), white);
});

test("alternate OCR composites transparency and excludes distant artwork", () => {
  const rgba = image(Array(25).fill(255));
  rgba.set([0, 0, 0, 128], 12 * 4);
  rgba.set([0, 0, 0, 255], 0);
  const keep = new Uint8Array(25);
  keep[12] = 1;
  const result = grayscaleOcrPixels(rgba, 5, 5, keep);
  assert.equal(result[0], 255);
  assert.equal(result[12 * 4], 127);
  assert.equal(result[12 * 4 + 3], 255);
});
