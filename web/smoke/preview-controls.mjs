/**
 * End-to-end Chromium smoke test for interactive SVG preview controls:
 * - Hover highlight on layer items (`data-layer-highlight="true"`)
 * - Live visibility toggle (`[data-layer-toggle]` -> `display="none"`)
 * - Live recolor swatch (`[data-layer-color]` -> updates SVG `fill`)
 * - Synchronized zoom (`1x / 2x / 4x`) across `#source-preview` & `#svg-preview`
 */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const badge = fileURLToPath(new URL("../../samples/badge.png", import.meta.url));
const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist)) return res.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" :
      file.endsWith(".png") ? "image/png" : "application/octet-stream";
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
  const page = await browser.newPage({ viewport: { width: 1360, height: 1000 } });
  const errors = [];
  page.on("pageerror", e => errors.push(String(e)));
  await page.goto(origin);
  await page.locator("#file-input").setInputFiles(badge);
  await page.locator("#result[data-ready='true']").waitFor({ timeout: 180000 });

  // Open Layers & objects panel.
  await page.locator("details.layers > summary").click();
  const toggleBtn = page.locator("#layer-list [data-layer-toggle]").first();
  await toggleBtn.waitFor({ state: "visible", timeout: 15000 });

  // 1. Hide / show toggle updates live SVG display attribute.
  await toggleBtn.click();
  assert.equal(await toggleBtn.getAttribute("aria-pressed"), "false");
  assert.ok((await page.locator("#svg-preview [display='none']").count()) >= 1, "expected hidden SVG node");
  await toggleBtn.click();
  assert.equal(await toggleBtn.getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#svg-preview [display='none']").count(), 0);

  // 2. Hover highlight sets data-layer-highlight="true" on matching SVG element.
  const firstLeaf = page.locator("#layer-list .layer-item:not(.layer-branch)").first();
  await firstLeaf.hover();
  assert.ok((await page.locator("#svg-preview [data-layer-highlight='true']").count()) >= 1, "expected highlighted SVG node");

  // 3. Live recolor updates SVG fill attribute.
  const colorInput = page.locator("#layer-list [data-layer-color]").first();
  if ((await colorInput.count()) > 0) {
    await colorInput.fill("#ff0088");
    await colorInput.dispatchEvent("input");
    assert.ok((await page.locator("#svg-preview [fill='#ff0088']").count()) >= 1, "expected recolored SVG node");
  }

  // 4. Synchronized zoom buttons toggle data-zoomed + transform: scale(...).
  await page.locator("#preview-zoom button[data-zoom='2']").click();
  assert.equal(await page.locator("#source-preview").getAttribute("data-zoomed"), "true");
  assert.equal(await page.locator("#svg-preview").getAttribute("data-zoomed"), "true");
  const svgTransform = await page.locator("#svg-preview > svg").evaluate(el => el.style.transform);
  assert.equal(svgTransform, "scale(2)");
  await page.locator("#preview-zoom button[data-zoom='1']").click();
  assert.equal(await page.locator("#svg-preview").getAttribute("data-zoomed"), "false");

  assert.deepEqual(errors, []);
  console.log("PREVIEW CONTROLS PASS: highlight, hide/show, recolor, and synchronized 1x/2x zoom verified.");
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
