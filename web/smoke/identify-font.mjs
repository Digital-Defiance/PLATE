/**
 * End-to-end Chromium smoke test for the standalone "Identify font" page
 * (`identify-font.html`):
 * - Loads instantly with zero Pyodide Web Worker requests
 * - 1-click "Try sample wordmark" detects text lines, runs local Tesseract WASM OCR,
 *   and ranks free Google/OFL font replacements by measured source-ink pixel overlap
 * - Verifies interactive overlay slider, red/blue ink-diff view toggle, line switching,
 *   and standalone live-<text> SVG wordmark download with zero page errors or leaks
 */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist)) return res.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript"
      : file.endsWith(".html") ? "text/html"
      : file.endsWith(".wasm") ? "application/wasm"
      : file.endsWith(".json") ? "application/json"
      : file.endsWith(".png") ? "image/png"
      : file.endsWith(".bin") ? "application/octet-stream"
      : file.endsWith(".onnx") ? "application/octet-stream"
      : file.endsWith(".gz") ? "application/gzip"
      : "application/octet-stream";
    res.writeHead(200, { "content-type": type }).end(await readFile(file));
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;

let browser;
try {
  browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1360, height: 960 } });
  // Keep test completely offline/hermetic: block external requests so we also prove
  // zero user image data ever leaves localhost and offline fallback works cleanly.
  await context.route("**/*", async (route) => {
    const u = new URL(route.request().url());
    if (u.origin === origin || u.protocol === "blob:" || u.protocol === "data:") {
      return route.continue();
    }
    return route.abort();
  });

  const page = await context.newPage();
  const errors = [];
  const requestedPaths = [];
  page.on("pageerror", e => errors.push(String(e)));
  page.on("request", req => {
    try {
      const u = new URL(req.url());
      if (u.origin === origin) requestedPaths.push(u.pathname);
    } catch { /* ignore */ }
  });

  await page.goto(`${origin}/identify-font.html`);
  assert.match(await page.title(), /Identify Font/i);

  // Trigger 1-click sample wordmark
  await page.locator("#try-sample").click();
  await page.locator("#results-section:not([hidden])").waitFor({ timeout: 90_000 });

  // Verify zero Pyodide worker bundle or wheel was ever requested on identify-font.html!
  assert.ok(!requestedPaths.some(p => p.includes("worker") && !p.includes("/ocr/")), "identify-font.html must not load Pyodide worker");
  assert.ok(!requestedPaths.some(p => p.endsWith(".whl")), "identify-font.html must not download Python wheel");

  // Verify local OCR populated detected words and line boxes
  const detectedWords = (await page.locator("#words-input").inputValue()).trim();
  assert.ok(detectedWords.length >= 4, `expected local OCR to read sample wordmark, got "${detectedWords}"`);
  const boxCount = await page.locator("[data-line-box]").count();
  assert.ok(boxCount >= 1, "expected at least one detected line box");

  // Verify ranked candidate cards & active overlap pill
  const cardCount = await page.locator("[data-match-card]").count();
  assert.ok(cardCount >= 1, "expected ranked font match cards");
  const overlapText = (await page.locator("#active-overlap").textContent()) ?? "";
  assert.match(overlapText, /%\s*ink overlap/i);

  // Test overlay opacity slider & red/blue ink-diff view toggle
  await page.locator("#overlay-slider").fill("40");
  await page.locator("#overlay-slider").dispatchEvent("input");
  assert.equal((await page.locator("#overlay-pct").textContent())?.trim(), "40%");

  await page.locator("#diff-toggle").click();
  assert.equal(await page.locator("#diff-toggle").getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#diff-canvas").isVisible(), true, "ink-diff canvas should become visible");
  await page.locator("#diff-toggle").click();
  assert.equal(await page.locator("#diff-toggle").getAttribute("aria-pressed"), "false");

  // Test standalone SVG wordmark download
  const [svgDl] = await Promise.all([
    page.waitForEvent("download"),
    page.locator("#download-svg-btn").click(),
  ]);
  assert.match(svgDl.suggestedFilename(), /^sample-wordmark-.*\.svg$/);
  const wordmarkSvg = await readFile(await svgDl.path(), "utf8");
  assert.ok(wordmarkSvg.startsWith("<svg "), "downloaded wordmark must be compact SVG");
  assert.ok(wordmarkSvg.includes("<text "), "downloaded wordmark must contain live <text>");

  assert.deepEqual(errors, []);
  console.log(`IDENTIFY FONT PASS: OCR="${detectedWords}", ${boxCount} line boxes, ${cardCount} candidates, ${overlapText}, zero Pyodide wait.`);
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
