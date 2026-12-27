import assert from "node:assert/strict";
import test from "node:test";
import { isOcrLanguageChoice, resolveOcrLanguage, suggestOcrLanguage } from "../src/ocr-language.js";

test("automatic language uses the first supported browser locale", () => {
  assert.equal(resolveOcrLanguage("auto", ["ja-JP", "fr-CA", "en-US"]), "jpn");
  assert.equal(resolveOcrLanguage("auto", ["zh-Hant-TW"]), "chi_tra");
  assert.equal(resolveOcrLanguage("auto", ["zh-CN"]), "chi_sim");
  assert.equal(resolveOcrLanguage("auto", ["xx-XX"]), "eng");
  assert.equal(resolveOcrLanguage("pol", ["en-US"]), "pol");
  assert.equal(isOcrLanguageChoice("constructor"), false);
});

test("diacritics suggest a language only when the hint is clear", () => {
  assert.equal(suggestOcrLanguage("Zażółć", "eng"), "pol");
  assert.equal(suggestOcrLanguage("Tiếng Việt", "eng"), "vie");
  assert.equal(suggestOcrLanguage("¡Qué tal!", "eng"), "spa");
  assert.equal(suggestOcrLanguage("Ecole francaise", "eng"), "fra");
  assert.equal(suggestOcrLanguage("Hello", "eng"), null);
  assert.equal(suggestOcrLanguage("Zażółć", "pol"), null);
});

test("suggest script-specific readings without overriding compatible choices", () => {
  assert.equal(suggestOcrLanguage("اللغة العربية", "eng"), "ara");
  assert.equal(suggestOcrLanguage("日本語かな", "eng"), "jpn");
  assert.equal(suggestOcrLanguage("中文", "chi_tra"), null);
  assert.equal(suggestOcrLanguage("Українська", "ukr"), null);
  assert.equal(suggestOcrLanguage("हिन्दी", "eng"), "hin");
});
