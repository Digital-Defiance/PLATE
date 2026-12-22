/** Verify the automatic reconstruction review against a private browser build. */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

const dist = path.resolve(process.env.PLATE_DEMO_BUILD || "dist");
const source = process.env.PLATE_DEMO_SOURCE || path.join(dist, "examples/lantern.png");
const server = createServer(async (request, response) => {
  const url = new URL(request.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist + path.sep)) return response.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" : "application/octet-stream";
    response.writeHead(200, { "content-type": type }).end(await readFile(file));
  } catch { response.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 1100 } });
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  await page.locator("#file-input").setInputFiles(source);
  const panel = page.locator("[data-reconstruction-review]");
  await panel.waitFor({ timeout: 300000 });
  const checks = panel.locator("[data-reconstruction-lines] input");
  await page.waitForFunction(() => document.querySelectorAll("[data-reconstruction-lines] input").length === 2,
    null, { timeout: 180000 });
  const previewCount = () => page.locator("[data-reconstruction-svg]").evaluate(
    host => host.shadowRoot.querySelectorAll("[data-plate-text]").length);
  const initiallySelected = await checks.evaluateAll(nodes => nodes.filter(node => node.checked).length);
  const firstSelected = await checks.first().isChecked();
  assert.equal(await previewCount(), initiallySelected);
  assert.equal(await page.locator("#svg-preview [data-plate-text]").count(), 0);
  await panel.locator("[data-reconstruction-lines] button").first().click();
  const correction = panel.locator("[data-letter-correction]");
  await correction.waitFor();
  assert.equal(await previewCount(), initiallySelected + (firstSelected ? 0 : 1));
  await correction.locator("[data-letter-choices] button").nth(1).click();
  await correction.locator('[data-text="letter-right"]').click();
  assert.equal(await panel.locator("[data-reconstruction-svg]").evaluate(
    host => !!host.shadowRoot.querySelector("[data-plate-text] tspan[dx]")), true);
  assert.equal(await checks.first().isChecked(), false);
  assert.equal(await panel.locator('[data-text="accept-proposals"]').isDisabled(), true);
  await correction.locator('[data-text="letter-reset"]').click();
  await correction.locator('[data-text="close-correction"]').click();
  const remaining = await checks.evaluateAll(nodes => nodes.filter(node => node.checked).length);
  assert.equal(await previewCount(), remaining);
  await panel.locator("[data-reconstruction-lines] button").first().click();
  const fonts = correction.locator('[data-text="correction-font"]');
  if (await fonts.locator("option").count() > 1) await fonts.selectOption("1");
  await correction.locator('[data-text="use-corrected"]').click();
  assert.equal(await checks.first().isChecked(), true);
  await panel.locator('[data-text="select-all-proposals"]').click();
  assert.equal(await previewCount(), 2);
  await panel.locator('[data-text="expand-review"]').click();
  assert.equal(await page.locator("[data-review-dialog]").evaluate(dialog => dialog.open), true);
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("[data-review-dialog]").evaluate(dialog => dialog.open), false);
  await panel.locator('[data-text="compare"]').fill("25");
  assert.match(await panel.locator("[data-reconstruction-svg]").getAttribute("style"), /25%/);
  await checks.first().uncheck();
  assert.equal(await previewCount(), 1);
  await panel.locator('[data-text="accept-proposals"]').click();
  assert.equal(await page.locator("#svg-preview [data-plate-text]").count(), 1);
  await page.locator('[data-text="undo"]').click();
  assert.equal(await previewCount(), 1);
  await panel.locator('[data-text="select-all-proposals"]').click();
  assert.equal(await previewCount(), 2);
  if (process.env.PLATE_REVIEW_SCREENSHOT) await panel.screenshot({ path: process.env.PLATE_REVIEW_SCREENSHOT });
  await panel.locator('[data-text="accept-proposals"]').click();
  const texts = (await page.locator("#svg-preview [data-plate-text]").allTextContents()).sort();
  assert.deepEqual(texts, ["LANTERN", "VOTING LIBRARY"]);
  assert.equal(await page.locator("#svg-preview [data-plate-text] textPath").count(), 1);
  await page.locator('[data-text="undo"]').click();
  assert.equal(await page.locator("#svg-preview [data-plate-text]").count(), 0);
  assert.equal(await previewCount(), 2);
  console.log("Quality defaults, letter adjustment, comparison slider, selection, apply and undo verified.");
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
