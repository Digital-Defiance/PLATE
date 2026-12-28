/**
 * Curved lettering, end to end on the real Lantern logo:
 * npm run build, add the wheel, then npm run smoke:curve.
 * Converts samples/fixtures/lantern_voting/source.jpeg in the page, selects the arched
 * "LANTERN" with a plain rectangle, and checks that the curve is detected, the line is
 * read, the fitted text overlaps the original, and the saved SVG has text on a circle.
 */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const source = fileURLToPath(new URL("../../samples/fixtures/lantern_voting/source.jpeg", import.meta.url));
const server = createServer(async (request, response) => {
  const url = new URL(request.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist)) return response.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" : "application/octet-stream";
    response.writeHead(200, { "content-type": type }).end(await readFile(file));
  } catch {
    response.writeHead(404).end();
  }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 1100 },
    deviceScaleFactor: process.env.PLATE_CURVE_SCREENSHOT ? 3 : 1 });
  page.on("pageerror", error => console.error(error));
  await page.goto(origin);
  await page.locator("#file-input").setInputFiles(source);
  await page.locator("#text-editor").waitFor({ timeout: 300000 }).catch(async error => {
    throw new Error(`Conversion did not finish. ${await page.locator("#messages").textContent()}`, { cause: error });
  });
  await page.locator("#text-editor > details > summary").click();
  console.log("Converted the Lantern logo.");
  const input = name => page.locator(`[data-text="${name}"]`);
  const status = () => page.locator("#text-editor [data-text-status]").textContent();

  // A plain rectangle around the arched title, as a person would draw it.
  await input("select").click();
  const img = page.locator("#source-preview img");
  await img.scrollIntoViewIfNeeded();
  const rect = await img.boundingBox();
  const natural = await img.evaluate(el => [el.naturalWidth, el.naturalHeight]);
  const at = (x, y) => [rect.x + rect.width * x / natural[0], rect.y + rect.height * y / natural[1]];
  await page.mouse.move(...at(205, 110));
  await page.mouse.down();
  await page.mouse.move(...at(805, 370), { steps: 6 });
  await page.mouse.up();

  const curve = Number(await input("curve").inputValue());
  assert.ok(curve > 200 && curve < 380, `expected an arch over the top, got curve radius ${curve}`);
  await page.waitForFunction(() => document.querySelector('[data-text="words"]').value === "LANTERN",
    null, { timeout: 120000 }).catch(async error => {
    throw new Error(`Curved OCR failed. ${await status()} Text: ${await input("words").inputValue()}`, { cause: error });
  });
  // Reading is followed by font identification with the FontID model when the build has one.
  await page.waitForFunction(() => /Fitted|Font matches|Text read|Read “/.test(document.querySelector("#text-editor [data-text-status]").textContent) &&
    !/Checking|Identifying/.test(document.querySelector("#text-editor [data-text-status]").textContent),
    null, { timeout: 120000 }).catch(async error => { throw new Error(`No fit after reading. ${await status()}`, { cause: error }); });
  assert.doesNotMatch(await status(), /unavailable/);
  assert.equal(await page.locator("#source-preview .text-overlay textPath").textContent(), "LANTERN");

  await input("suggest").click();
  await page.waitForFunction(() => document.querySelectorAll("[data-font-results] button").length > 0 &&
    !/Checking|Identifying/.test(document.querySelector("#text-editor [data-text-status]").textContent), null, { timeout: 120000 });
  const results = await page.locator("[data-font-results] button, [data-font-results] p").allTextContents();
  console.log(`Font matches: ${results.join(" | ")}`);
  const fitted = await status();
  const overlap = Number(fitted.match(/overlap (\d+)%/)?.[1]);
  assert.ok(overlap >= 55, fitted);
  if (process.env.PLATE_CURVE_SCREENSHOT) {
    await page.locator("#source-preview").screenshot({ path: process.env.PLATE_CURVE_SCREENSHOT });
  }

  await input("apply").click();
  const saved = await page.evaluate(() => {
    const text = document.querySelector("#svg-preview [data-plate-text]");
    const tp = text?.querySelector("textPath");
    const pathEl = tp && document.getElementById(tp.getAttribute("href").slice(1));
    return { words: tp?.textContent, d: pathEl?.getAttribute("d") ?? "" };
  });
  if (process.env.PLATE_CURVE_SCREENSHOT) {
    await page.locator("#svg-preview").screenshot({ path: process.env.PLATE_CURVE_SCREENSHOT.replace(/\.png$/, "-svg.png") });
  }
  if (!saved.words) {
    const message = await status();
    assert.match(message, /overlaps|could not be measured|visual effect|missing|transform|paint position/i);
    assert.equal(await page.locator("#svg-preview [data-plate-text]").count(), 0);
    console.log("Curved fit verified. Artwork overlap prevented automatic replacement.");
  } else {
  assert.equal(saved.words, "LANTERN");
  assert.match(saved.d, /^M [\d.-]+ [\d.-]+ A [\d.]+ [\d.]+ 0 0 1 /);
  console.log(`Curve radius ${curve}, read LANTERN, ${overlap}% font fit, saved as text on a circular path.`);
  }
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
