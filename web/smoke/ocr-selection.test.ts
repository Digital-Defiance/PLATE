import assert from "node:assert/strict";
import test from "node:test";
import { preferGrayscaleReading, tryGrayscaleReading } from "../src/text-ocr.js";

test("grayscale is tried for missing or uncertain straight readings", () => {
  assert.equal(tryGrayscaleReading({ words: "", confidence: 95 }), true);
  assert.equal(tryGrayscaleReading({ words: "RESEARCH", confidence: 84 }), true);
  assert.equal(tryGrayscaleReading({ words: "RESEARCH", confidence: 85 }), false);
});

test("grayscale needs text and a meaningful confidence improvement", () => {
  const first = { words: "INDEPENCTENT", confidence: 73 };
  assert.equal(preferGrayscaleReading(first, { words: "INDEPENDENT", confidence: 95 }), true);
  assert.equal(preferGrayscaleReading(first, { words: "", confidence: 99 }), false);
  assert.equal(preferGrayscaleReading(first, { words: "OTHER", confidence: 77 }), false);
  assert.equal(preferGrayscaleReading({ words: "", confidence: 0 }, { words: "X", confidence: 60 }), false);
  assert.equal(preferGrayscaleReading({ words: "", confidence: 95 }, { words: "X", confidence: 85 }), true);
});
