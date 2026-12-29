/**
 * End-to-end Chromium smoke test for interactive SVG preview controls:
 * - Hover highlight on layer items (`data-layer-highlight="true"`)
 * - Live visibility toggle (`[data-layer-toggle]` -> `display="none"`)
 * - Live recolor swatch (`[data-layer-color]` -> updates SVG `fill`)
 * - Non-destructive delete & restore (`[data-layer-delete]` -> removes & restores at exact paint order)
 * - Direct canvas-click shape selection (`#svg-preview` -> selects matching `.layer-item`)
 * - Export persistence: Download SVG includes recolor / hide / delete edits and strips transient attributes & zoom transforms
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
  assert.equal(await page.locator("main").getAttribute("data-compact"), "true", "welcome should compact after result");

  // 1. Direct canvas-click on an SVG shape opens Layers & objects and selects its row.
  assert.equal(await page.locator("details.layers").evaluate(el => el.open), false);
  const clickableShape = page.locator("#svg-preview svg :is(path,circle,ellipse,rect,polygon)").last();
  await clickableShape.click({ force: true });
  assert.equal(await page.locator("details.layers").evaluate(el => el.open), true, "canvas click should open details.layers");
  assert.equal(await page.locator("#layer-list .layer-item[data-layer-selected='true']").count(), 1, "expected selected layer row");
  assert.ok((await page.locator("#svg-preview [data-layer-highlight='true']").count()) >= 1, "expected highlighted SVG node from canvas click");

  const toggleBtn = page.locator("#layer-list [data-layer-toggle]").first();
  await toggleBtn.waitFor({ state: "visible", timeout: 15000 });

  // 2. Hide / show toggle updates live SVG display attribute.
  await toggleBtn.click();
  assert.equal(await toggleBtn.getAttribute("aria-pressed"), "false");
  assert.ok((await page.locator("#svg-preview [display='none']").count()) >= 1, "expected hidden SVG node");
  await toggleBtn.click();
  assert.equal(await toggleBtn.getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#svg-preview [display='none']").count(), 0);

  // 3. Hover highlight sets data-layer-highlight="true" on matching SVG element.
  const firstLeaf = page.locator("#layer-list .layer-item:not(.layer-branch)").first();
  await firstLeaf.hover();
  assert.ok((await page.locator("#svg-preview [data-layer-highlight='true']").count()) >= 1, "expected highlighted SVG node");

  // 4. Non-destructive Delete & Restore preserves exact element count and paint order.
  const shapeSelector = "#svg-preview svg :is(path,circle,ellipse,rect,polygon)";
  const beforeIds = await page.locator(shapeSelector).evaluateAll(els => els.map(e => e.id));
  const leafDeleteBtn = firstLeaf.locator("[data-layer-delete]");
  await leafDeleteBtn.click();
  assert.equal(await leafDeleteBtn.getAttribute("aria-pressed"), "true");
  assert.equal(await firstLeaf.getAttribute("data-layer-deleted"), "true");
  const afterDeleteCount = await page.locator(shapeSelector).count();
  assert.equal(afterDeleteCount, beforeIds.length - 1, "delete should remove the shape from live SVG");

  await leafDeleteBtn.click();
  assert.equal(await leafDeleteBtn.getAttribute("aria-pressed"), "false");
  const restoredIds = await page.locator(shapeSelector).evaluateAll(els => els.map(e => e.id));
  assert.deepEqual(restoredIds, beforeIds, "restore must reinsert shape at its exact original paint-order slot");

  // 5. Recolor + hide + zoom 2x, then Download SVG -> verify edits persist and transient attrs/zoom are stripped!
  const colorInput = page.locator("#layer-list [data-layer-color]").first();
  assert.ok((await colorInput.count()) > 0, "expected at least one solid-fill color picker");
  await colorInput.fill("#ff0088");
  await colorInput.dispatchEvent("input");
  assert.ok((await page.locator("#svg-preview [fill='#ff0088']").count()) >= 1, "expected recolored SVG node");

  // Hide one leaf layer and delete the last leaf layer to verify both persist into download.
  const lastLeaf = page.locator("#layer-list .layer-item:not(.layer-branch)").last();
  const deletedId = beforeIds.at(-1);
  await toggleBtn.click();
  await lastLeaf.locator("[data-layer-delete]").click();

  // Zoom to 2x BEFORE downloading to ensure transform: scale(2) does NOT leak into exported SVG.
  await page.locator("#preview-zoom button[data-zoom='2']").click();
  assert.equal(await page.locator("#source-preview").getAttribute("data-zoomed"), "true");
  assert.equal(await page.locator("#svg-preview").getAttribute("data-zoomed"), "true");
  const svgTransform = await page.locator("#svg-preview > svg").evaluate(el => el.style.transform);
  assert.equal(svgTransform, "scale(2)");

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.locator("#download-button").click(),
  ]);
  const dlPath = await download.path();
  const downloadedSvg = await readFile(dlPath, "utf8");
  assert.match(downloadedSvg, /fill="#ff0088"/i, "downloaded SVG must include recolor edit");
  assert.match(downloadedSvg, /display="none"/, "downloaded SVG must include hidden layer edit");
  if (deletedId) {
    assert.ok(!downloadedSvg.includes(`id="${deletedId}"`), `downloaded SVG must omit deleted shape ${deletedId}`);
  }
  assert.ok(!downloadedSvg.includes("data-layer-highlight"), "downloaded SVG must strip data-layer-highlight");
  assert.ok(!downloadedSvg.includes("scale(2)"), "downloaded SVG must strip preview zoom transform");

  await page.locator("#preview-zoom button[data-zoom='1']").click();
  assert.equal(await page.locator("#svg-preview").getAttribute("data-zoomed"), "false");

  // 6. Plain-English Vector Summary (#vector-summary) & Outline View toggle (#outline-view-toggle)
  const summaryText = (await page.locator("#vector-summary").textContent()) ?? "";
  const summaryTitle = (await page.locator("#vector-summary").getAttribute("title")) ?? "";
  assert.match(summaryText, /editable shape/, "vector summary should show plain-English editable shape count");
  assert.match(summaryTitle, /curve points|vector shape/i, "vector summary hover tooltip should include technical breakdown");

  const outlineBtn = page.locator("#outline-view-toggle");
  assert.equal(await outlineBtn.getAttribute("aria-pressed"), "false");
  await outlineBtn.click();
  assert.equal(await outlineBtn.getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#svg-preview").getAttribute("data-outline-view"), "true");
  await outlineBtn.click();
  assert.equal(await outlineBtn.getAttribute("aria-pressed"), "false");
  assert.equal(await page.locator("#svg-preview").getAttribute("data-outline-view"), "false");

  // 7. Document Palette Bar (#palette-bar): Dark-mode variant + Reset colors
  assert.equal(await page.locator("#palette-bar").isVisible(), true, "palette bar should be visible on multi-color SVG");
  const darkBtn = page.locator("#palette-bar button", { hasText: "Dark-mode variant" });
  await darkBtn.click();
  const resetBtn = page.locator("#palette-bar button", { hasText: "Reset colors" });
  assert.equal(await resetBtn.isVisible(), true, "Reset colors button should appear after palette edit");
  await resetBtn.click();

  // 8. Compact Web SVG export mode + 1-Click Favicon & App Icon Pack (.zip)
  await page.locator("#svg-export-mode").selectOption("compact");
  const [compactDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.locator("#download-button").click(),
  ]);
  const compactSvg = await readFile(await compactDownload.path(), "utf8");
  assert.ok(!compactSvg.includes("xmlns:inkscape"), "compact web SVG must strip inkscape namespace");
  assert.ok(!compactSvg.includes("i:layer"), "compact web SVG must strip Illustrator layer markers");
  assert.ok(!compactSvg.includes("data-name="), "compact web SVG must strip data-name attributes");

  const [zipDownload] = await Promise.all([
    page.waitForEvent("download"),
    page.locator("#download-icon-pack").click(),
  ]);
  assert.equal(zipDownload.suggestedFilename(), "badge-icons.zip");
  const zipBytes = await readFile(await zipDownload.path());
  assert.equal(zipBytes.readUInt32LE(0), 0x04034b50, "icon pack download must start with PKZIP signature");
  const zipAscii = zipBytes.toString("latin1");
  for (const expectedName of ["favicon.svg", "favicon-32x32.png", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "site.webmanifest", "head-tags.html"]) {
    assert.ok(zipAscii.includes(expectedName), `icon pack zip missing ${expectedName}`);
  }

  assert.deepEqual(errors, []);
  console.log("PREVIEW CONTROLS PASS: canvas-click selection, hide/show, recolor, delete/restore, zoom, vector summary, outline view, palette bar, compact SVG, and icon pack .zip verified.");
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
