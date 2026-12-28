import assert from "node:assert/strict";
import fs from "node:fs/promises";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
import { build } from "esbuild";

const root = fileURLToPath(new URL("../dist/", import.meta.url));
const ocrBundle = await build({ entryPoints: [fileURLToPath(new URL("../src/text-ocr.ts", import.meta.url))],
  bundle: true, format: "esm", platform: "browser", write: false });
const types = { ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
  ".json": "application/json" };
const server = http.createServer(async (req, res) => {
  if (req.url === "/blank") { res.writeHead(200, { "Content-Type": "text/html" }); res.end("<!doctype html>"); return; }
  if (req.url === "/ocr-test.js") {
    res.writeHead(200, { "Content-Type": "text/javascript" }); res.end(ocrBundle.outputFiles[0].contents); return;
  }
  const file = path.resolve(root, "." + decodeURIComponent(new URL(req.url, "http://localhost").pathname));
  if (!file.startsWith(root)) { res.writeHead(403).end(); return; }
  try {
    const data = await fs.readFile(file);
    res.writeHead(200, { "Content-Type": types[path.extname(file)] ?? "application/octet-stream" });
    res.end(data);
  } catch { res.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch({ headless: true });
  const page = await browser.newPage();
  await page.goto("http://127.0.0.1:" + server.address().port + "/blank");
  const result = await page.evaluate(async () => {
    const { identify, identifyConfidence } = await import("/fontid.js");
    const canvas = document.createElement("canvas");
    canvas.width = 600; canvas.height = 120;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white"; ctx.fillRect(0, 0, 600, 120);
    ctx.fillStyle = "black"; ctx.font = "64px Arial"; ctx.direction = "rtl";
    ctx.fillText("مكتبة الأبحاث", 570, 85);
    const script = await identify(canvas, undefined, 4, "مكتبة الأبحاث");
    const mixed = await identify(canvas, undefined, 4, "Latin العربية");
    return { script: script.map(h => h.reference === true), mixed: mixed.map(h => h.reference === true),
      confidence: await identifyConfidence(script) };
  });
  assert(result.script.length > 0 && result.script[0]);
  assert(result.mixed.length > 0 && result.mixed.every(v => !v));
  assert.equal(result.confidence, null);
  await page.route("**/references/greek.f16.bin", route => route.abort());
  const fallback = await page.evaluate(async () => {
    const { identify } = await import("/fontid.js");
    const canvas = document.createElement("canvas");
    canvas.width = 300; canvas.height = 100;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white"; ctx.fillRect(0, 0, 300, 100);
    ctx.fillStyle = "black"; ctx.font = "40px Arial"; ctx.fillText("Ελληνικά", 10, 65);
    return (await identify(canvas, undefined, 4, "Ελληνικά")).every(hit => !hit.reference);
  });
  assert(fallback);
  const readings = await page.evaluate(async () => {
    const { readLine } = await import("/ocr-test.js");
    const readings = [];
    for (const [language, words] of [["ara", "اللغة العربية"], ["ell", "Ελληνικά γράμματα"], ["jpn", "日本語かなカナ"]]) {
      const canvas = document.createElement("canvas");
      canvas.width = 800; canvas.height = 140;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "white"; ctx.fillRect(0, 0, 800, 140);
      ctx.fillStyle = "black"; ctx.font = "64px sans-serif";
      ctx.direction = language === "ara" ? "rtl" : "ltr";
      ctx.fillText(words, language === "ara" ? 760 : 30, 95);
      readings.push([language, await readLine(canvas, "single", language)]);
    }
    return readings;
  });
  assert(readings.every(([, reading]) => reading.words.length > 0));
  assert.match(readings[0][1].words, /\p{Script=Arabic}/u);
  assert.match(readings[1][1].words, /\p{Script=Greek}/u);
  assert.match(readings[2][1].words, /\p{Script=Han}/u);
  assert.doesNotMatch(readings[2][1].words, /\p{Script=Han} +[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u);
  console.log("Browser loaded script references, fallback and local OCR:", readings);
} finally {
  await browser?.close();
  await new Promise(resolve => server.close(resolve));
}
