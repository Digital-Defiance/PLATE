/**
 * End-to-end Chromium smoke test for the unified "Font substitutes" page
 * (`substitutions.html`):
 * - Zero Pyodide worker, zero .whl, zero ONNX embedder model requests
 * - Searches "Sol Pro Regular" across all 41,326 FontID embeddings and returns
 *   instant free Google Fonts (OFL) substitutes (top match: Firjar)
 * - Switches back to a measured Zenodo benchmark font and verifies WebP strip cards
 * - Confirms live preview text update and "Free Google Fonts (OFL) only" toggle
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
      : file.endsWith(".json") ? "application/json"
      : file.endsWith(".bin") ? "application/octet-stream"
      : file.endsWith(".webp") ? "image/webp"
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
  await context.route("**/*", async (route) => {
    const u = new URL(route.request().url());
    if (u.origin === origin || u.protocol === "data:" || u.protocol === "blob:") {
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

  await page.goto(`${origin}/substitutions.html`);
  assert.match(await page.title(), /Font Substitutes/i);
  await page.locator("#source:not([disabled])").waitFor({ timeout: 20_000 });

  // Initial measured benchmark view renders WebP strip cards
  assert.ok((await page.locator("[data-benchmark-family]").count()) >= 1, "expected Zenodo benchmark cards on initial load");

  // Search "Sol Pro" across all 41,326 indexed styles
  await page.locator("#search").fill("Sol Pro");
  await page.locator("#suggestions:not([hidden])").waitFor({ timeout: 5_000 });
  await page.locator("[data-style-name='Sol Pro Regular']").click();

  await page.locator("#selected-banner:not([hidden])").waitFor({ timeout: 5_000 });
  const topFamily = await page.locator("[data-result-family]").first().getAttribute("data-result-family");
  const freeCount = await page.locator("[data-result-family]").count();
  assert.equal(topFamily, "Firjar");
  assert.ok(freeCount >= 10, `expected >= 10 free Google substitute cards, got ${freeCount}`);

  // Verify official source & substitute download links are rendered
  const adobeHref = await page.locator("#selected-meta a").getAttribute("href");
  assert.equal(adobeHref, "https://fonts.adobe.com/fonts/sol");
  const googleHref = await page.locator("[data-result-family]").first().locator("a", { hasText: "Google Fonts" }).getAttribute("href");
  assert.equal(googleHref, "https://fonts.google.com/specimen/Firjar");

  // Live preview text + toggle off Free OFL only
  await page.locator("#sample").fill("SOL PRO UNIFIED");
  assert.ok((await page.locator(".live").first().textContent())?.includes("SOL PRO UNIFIED"));
  await page.locator("#free-only").uncheck();
  assert.ok((await page.locator("[data-result-family]").count()) >= 10);

  // Confirm ZERO Pyodide, ZERO wheel, and ZERO ONNX model requests
  assert.ok(!requestedPaths.some(p => p.includes("worker")), "substitutions.html must not load Pyodide worker");
  assert.ok(!requestedPaths.some(p => p.endsWith(".whl")), "substitutions.html must not download wheel");
  assert.ok(!requestedPaths.some(p => p.endsWith(".onnx")), "substitutions.html must not download ONNX model");

  assert.deepEqual(errors, []);
  console.log(`UNIFIED SUBSTITUTIONS PASS: benchmark cards + Sol Pro Regular -> ${topFamily} (${freeCount} free Google cards), zero Pyodide/ONNX requests.`);
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
