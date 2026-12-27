import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { canPositionLatin, normalizeReadText } from "../src/lettering-unicode.js";
import { coverageForText } from "../src/google-coverage.js";
import { refinePositionedGlyphs } from "../src/glyph-refine.js";

test("OCR preserves meaningful punctuation and composes accents", () => {
  assert.equal(normalizeReadText('  “Cafe\u0301 & Co.”\n'), '“Café & Co.”');
  assert.equal(normalizeReadText("€50 / 20%\u0000"), "€50 / 20%");
});

test("per-glyph positioning accepts precomposed Latin and punctuation", () => {
  assert.equal(canPositionLatin("ÉCOLE — 50%"), true);
  assert.equal(canPositionLatin("Café, Größe, Việt"), true);
  assert.equal(canPositionLatin("office"), false);
  assert.equal(canPositionLatin("E\u0301COLE"), false);
  assert.equal(canPositionLatin("مرحبا"), false);
  assert.equal(canPositionLatin(""), false);
  const mask = (xs: number[]) => Uint8Array.from({ length: 12 }, (_, i) => Number(xs.includes(i)));
  assert.deepEqual(refinePositionedGlyphs("É!", mask([1, 2, 6]), [mask([2, 3]), mask([5])], 12, 1, 2),
    { offsets: [-1, 2], score: 1 });
});

test("catalog coverage checks accented Latin and punctuation without claiming other scripts", () => {
  const index = JSON.parse(readFileSync(new URL("../fonts/google-coverage.json", import.meta.url), "utf8"));
  assert.equal(index.version, 1);
  assert.equal(coverageForText(index.families.Roboto, "Café — €50"), "covered");
  assert.equal(coverageForText(index.families.Roboto, "Cafe\u0301"), "covered");
  assert.equal(coverageForText(index.families.Roboto, "東京"), "unknown");
  assert.equal(coverageForText(undefined, "Hello"), "unknown");
  assert.equal(coverageForText("invalid", "Hello"), "unknown");
  const empty = btoa("\0".repeat(atob(index.families.Roboto).length));
  assert.equal(coverageForText(empty, "É"), "missing");
});

test("Unicode coverage checks non Latin scripts and leaves shaping controls uncertain", () => {
  const index = JSON.parse(readFileSync(new URL("../fonts/google-coverage.json", import.meta.url), "utf8"));
  const arabic = index.unicode_families["IBM Plex Sans Arabic"];
  assert.equal(coverageForText(undefined, "العربية", arabic), "covered");
  assert.equal(coverageForText(undefined, "東京", arabic), "missing");
  assert.equal(coverageForText(undefined, "العربية\u200d", arabic), "unknown");
  assert.equal(coverageForText(undefined, "A", "AA=="), "unknown");
});

test("remove OCR-inserted CJK spaces while preserving Latin and Korean spaces", () => {
  assert.equal(normalizeReadText("日 本 語 か な カナ", "jpn"), "日本語かなカナ");
  assert.equal(normalizeReadText("中 文 A B", "chi_sim"), "中文 A B");
  assert.equal(normalizeReadText("한국어 도서관", "kor"), "한국어 도서관");
});
