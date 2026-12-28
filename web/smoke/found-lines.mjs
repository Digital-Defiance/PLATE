/**
 * Found lines and keep-and-next, end to end on the Lantern logo with a transparent
 * background (as exported from a cleanup step):
 * npm run build, add the wheel, then npm run smoke:lines.
 * Checks that PLATE finds and reads both lines by itself, that clicking one fits
 * and identifies it, that Keep this line moves on to the next line, and that a
 * loose hand-drawn box around VOTING LIBRARY (taking in the lantern's base) still
 * reads and fits only the letters.
 */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile, writeFile } from "node:fs/promises";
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
  const page = await browser.newPage({ viewport: { width: 1360, height: 1100 } });
  page.on("pageerror", error => console.error(error));
  await page.goto(origin);
  // The fixture with its white background made transparent.
  const jpeg = (await readFile(source)).toString("base64");
  const png = await page.evaluate(async data => {
    const img = new Image();
    img.src = `data:image/jpeg;base64,${data}`;
    await img.decode();
    const canvas = document.createElement("canvas");
    canvas.width = img.width; canvas.height = img.height;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(img, 0, 0);
    const px = ctx.getImageData(0, 0, canvas.width, canvas.height);
    for (let i = 0; i < px.data.length; i += 4) {
      const d = Math.hypot(255 - px.data[i], 255 - px.data[i + 1], 255 - px.data[i + 2]);
      px.data[i + 3] = Math.max(0, Math.min(255, (d - 12) / 45 * 255));
    }
    ctx.putImageData(px, 0, 0);
    return canvas.toDataURL("image/png").split(",")[1];
  }, jpeg);
  if (process.env.PLATE_LINES_SOURCE) await writeFile(process.env.PLATE_LINES_SOURCE, Buffer.from(png, "base64"));
  await page.locator("#file-input").setInputFiles({ name: "lantern.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
  await page.locator("#text-editor").waitFor({ timeout: 300000 });
  await page.locator("#text-editor > details > summary").click();
  console.log("Converted the transparent Lantern logo.");
  const input = name => page.locator(`[data-text="${name}"]`);
  const status = () => page.locator("#text-editor [data-text-status]").textContent();
  const settled = () => page.waitForFunction(() => {
    const text = document.querySelector("#text-editor [data-text-status]").textContent;
    return /Fitted|Font matches/.test(text) && !/Checking|Identifying|Reading/.test(text);
  }, null, { timeout: 120000 });

  // 1. Both lines found and read without drawing anything.
  await page.waitForFunction(() => document.querySelectorAll("#source-preview [data-found]").length >= 2, null, { timeout: 120000 });
  const found = await page.locator("#source-preview [data-found]").evaluateAll(nodes => nodes.map(n => n.getAttribute("data-found")));
  assert.deepEqual(found, ["LANTERN", "VOTING LIBRARY"]);
  assert.match(await status(), /Found 2 lines of lettering/);
  const proposals = page.locator("[data-found-proposals] button");
  assert.equal(await proposals.count(), 2);
  assert.match((await proposals.allTextContents()).join(" | "), /Review “LANTERN”.*Review “VOTING LIBRARY”/);
  const model = await page.request.get(new URL("fonts/fontid/available.json", origin).href);
  if (model.ok() && (await model.json()).available) {
    await page.waitForFunction(() => Array.from(document.querySelectorAll("[data-found-proposals] button"))
      .every(node => node.textContent.includes(" · ")), null, { timeout: 120000 });
    console.log(`Automatic proposals: ${(await proposals.allTextContents()).join(" | ")}`);
  }
  const shot = process.env.PLATE_LINES_SCREENSHOT;
  if (shot) await page.locator("#text-editor").screenshot({ path: shot.replace(/\.png$/, "-proposals.png") });
  if (shot) await page.locator("#source-preview").screenshot({ path: shot.replace(/\.png$/, "-found.png") });

  // 2. Click VOTING LIBRARY: fitted and identified from its letters.
  const img = page.locator("#source-preview img");
  const clickAt = async (x, y) => {
    const rect = await img.boundingBox();
    const natural = await img.evaluate(el => [el.naturalWidth, el.naturalHeight]);
    await page.mouse.click(rect.x + rect.width * x / natural[0], rect.y + rect.height * y / natural[1]);
  };
  await img.scrollIntoViewIfNeeded();
  await clickAt(512, 862);
  assert.equal(await input("words").inputValue(), "VOTING LIBRARY");
  await settled();
  const fitted = await status();
  console.log(`VOTING LIBRARY: ${fitted}`);
  assert.ok(Number(fitted.match(/overlap (\d+)%/)?.[1]) >= 70, fitted);
  const matches = await page.locator("[data-font-results] button, [data-font-results] p").allTextContents();
  console.log(`  matches: ${matches.join(" | ")}`);
  // Only outlines of the letters are selected: nothing from the lantern above them.
  const selected = await page.locator("#svg-preview [data-text-selected]").evaluateAll(nodes =>
    nodes.map(n => { const b = n.getBBox(); return [b.y, b.y + b.height]; }));
  assert.ok(selected.length >= 13, `${selected.length} outlines selected`);
  assert.ok(selected.every(([top]) => top > 790), JSON.stringify(selected));

  // 3. Keep it: moves on to LANTERN by itself.
  await input("apply").click();
  assert.equal(await input("words").inputValue(), "LANTERN");
  assert.match(await status(), /^Kept “VOTING LIBRARY”\. Next: “LANTERN”\./);
  assert.ok(Number(await input("curve").inputValue()) > 200);
  await settled();
  console.log(`LANTERN: ${await status()}`);
  await input("apply").click();
  assert.match(await status(), /Kept “LANTERN”\. That was the last line PLATE found\./);
  assert.deepEqual((await page.locator("#svg-preview [data-plate-text]").allTextContents()).sort(), ["LANTERN", "VOTING LIBRARY"]);
  if (process.env.PLATE_LINES_SVG) {
    const saving = page.waitForEvent("download");
    await page.locator("#download-button").click();
    const svg = await saving;
    await svg.saveAs(process.env.PLATE_LINES_SVG);
  }
  if (shot) {
    await page.locator("#source-preview").screenshot({ path: shot.replace(/\.png$/, "-kept.png") });
    await page.locator("#text-editor").screenshot({ path: shot.replace(/\.png$/, "-panel.png") });
  }
  const labels = await page.locator("#source-preview .text-overlay text").allTextContents();
  assert.deepEqual(labels.sort(), ["✓ LANTERN", "✓ VOTING LIBRARY"]);

  // PNG download of the result, live text drawn in its chosen fonts.
  await page.locator("#png-scale").selectOption("2");
  const downloading = page.waitForEvent("download");
  await page.locator("#download-png").click();
  const download = await downloading;
  assert.equal(download.suggestedFilename(), "lantern.png");
  const exported = await readFile(await download.path());
  assert.equal(exported.subarray(1, 4).toString(), "PNG");
  assert.deepEqual([exported.readUInt32BE(16), exported.readUInt32BE(20)], [2048, 2048]);
  if (shot) await download.saveAs(shot.replace(/\.png$/, "-export.png"));
  console.log(`PNG export: ${download.suggestedFilename()}, 2048 × 2048, ${exported.length} bytes.`);

  // 4. A loose hand-drawn box that takes in the lantern's base still reads and fits only the letters.
  await input("undo").click();
  await input("undo").click();
  await input("select").click();
  const rect = await img.boundingBox();
  const natural = await img.evaluate(el => [el.naturalWidth, el.naturalHeight]);
  const at = (x, y) => [rect.x + rect.width * x / natural[0], rect.y + rect.height * y / natural[1]];
  await page.mouse.move(...at(80, 706));
  await page.mouse.down();
  await page.mouse.move(...at(964, 971), { steps: 6 });
  await page.mouse.up();
  await page.waitForFunction(() => document.querySelector('[data-text="words"]').value === "VOTING LIBRARY", null, { timeout: 120000 })
    .catch(async error => { throw new Error(`Loose box misread: ${await input("words").inputValue()} ${await status()}`, { cause: error }); });
  await settled();
  const loose = await status();
  console.log(`Loose box: ${loose}`);
  assert.ok(Number(loose.match(/overlap (\d+)%/)?.[1]) >= 70, loose);
  console.log("Found lines, keep and next, and loose-box reading verified.");
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
