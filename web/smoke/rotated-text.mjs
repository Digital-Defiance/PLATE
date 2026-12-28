/**
 * End-to-end Chromium smoke test for rotated / diagonal straight-line text.
 * Draws a real -15° tilted "DIAGONAL" banner onto a PNG, converts it in Pyodide,
 * draws a plain horizontal box around it, and checks automatic angle detection,
 * un-rotated local OCR, font fitting, and saved SVG <text transform="rotate(...)">.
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
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" : "application/octet-stream";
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

  const image = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 760;
    canvas.height = 360;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.save();
    ctx.translate(380, 180);
    ctx.rotate(-15 * Math.PI / 180);
    ctx.fillStyle = "#172643";
    ctx.font = "bold 64px Arial";
    ctx.textAlign = "center";
    ctx.textBaseline = "alphabetic";
    ctx.fillText("DIAGONAL", 0, 22);
    ctx.restore();
    return canvas.toDataURL("image/png").split(",")[1];
  });

  await page.locator("#file-input").setInputFiles({
    name: "rotated.png",
    mimeType: "image/png",
    buffer: Buffer.from(image, "base64"),
  });
  await page.locator("#text-editor").waitFor({ timeout: 180000 });
  await page.locator("#text-editor > details > summary").click();
  const input = name => page.locator(`[data-text="${name}"]`);
  const status = () => page.locator("#text-editor [data-text-status]").textContent();

  // Verify automatic line discovery finds & un-rotates the tilted banner with zero box drawing!
  await page.waitForFunction(
    () => Array.from(document.querySelectorAll("#source-preview [data-found]"))
      .some(n => (n.getAttribute("data-found") || "").includes("DIAGONAL")),
    null,
    { timeout: 90000 },
  );
  console.log("Auto-discovered tilted line:", await page.locator("#source-preview [data-found]").evaluateAll(ns => ns.map(n => n.getAttribute("data-found"))));

  await input("select").click();
  const source = page.locator("#source-preview img");
  await source.scrollIntoViewIfNeeded();
  const rect = await source.boundingBox();
  await page.mouse.move(rect.x + rect.width * 130 / 760, rect.y + rect.height * 55 / 360);
  await page.mouse.down();
  await page.mouse.move(rect.x + rect.width * 630 / 760, rect.y + rect.height * 310 / 360, { steps: 6 });
  await page.mouse.up();

  const angle = Number(await input("angle").inputValue());
  assert.ok(angle < -10 && angle > -20, `expected angle near -15°, got ${angle}`);
  await page.waitForFunction(
    () => (document.querySelector('[data-text="words"]').value || "").includes("DIAGONAL"),
    null,
    { timeout: 120000 },
  ).catch(async err => {
    throw new Error(`Rotated OCR failed. ${await status()} Text: ${await input("words").inputValue()}`, { cause: err });
  });

  await input("family").fill("Arial");
  await input("family").press("Tab");
  await input("weight").selectOption("700");
  await input("fit").click();
  const fitStatus = await status();
  const overlap = Number(fitStatus?.match(/overlap (\d+)%/)?.[1] ?? 0);
  assert.ok(overlap >= 75, `expected strong rotated overlap >=75%, got: ${fitStatus}`);

  await input("apply").click();
  const saved = await page.evaluate(() => {
    const t = document.querySelector("#svg-preview [data-plate-text] text");
    return { text: t?.textContent ?? "", transform: t?.getAttribute("transform") ?? "" };
  });
  assert.equal(saved.text, "DIAGONAL");
  assert.match(saved.transform, /^rotate\(-1\d(\.\d+)? [\d.]+ [\d.]+\)$/, `unexpected transform: ${saved.transform}`);
  assert.deepEqual(errors, []);
  console.log(`ROTATED TEXT PASS: angle=${angle}°, overlap=${overlap}%, transform="${saved.transform}"`);
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
