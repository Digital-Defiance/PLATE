/** Verify the optional expanded font comparison against the built editor. */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const server = createServer(async (request, response) => {
  const url = new URL(request.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist)) return response.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" : "application/octet-stream";
    const bytes = await readFile(file);
    response.writeHead(200, { "content-type": type }).end(bytes);
  } catch { response.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 1000 } });
  page.on("pageerror", error => console.error(error));
  page.on("requestfailed", request => console.error("Request failed", request.url(), request.failure()?.errorText));
  const fontRequests = [];
  // Keep the smoke test offline. CSS uses the local Arial face as a stand-in.
  await page.route("https://fonts.googleapis.com/**", async route => {
    const url = new URL(route.request().url());
    const family = url.searchParams.get("family")?.split(":")[0] ?? "Test";
    fontRequests.push(family);
    await route.fulfill({ contentType: "text/css",
      body: `@font-face {font-family:"${family.replaceAll('"', '')}";src:local("Arial");font-weight:100 900;}` });
  });
  await page.goto(`http://127.0.0.1:${server.address().port}/`);
  const image = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 700; canvas.height = 220;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white"; ctx.fillRect(0, 0, 700, 220);
    ctx.fillStyle = "#172643"; ctx.font = "bold 58px Arial";
    ctx.fillText("VOTING LIBRARY", 70, 130);
    return canvas.toDataURL().split(",")[1];
  });
  await page.locator("#file-input").setInputFiles({ name: "compare.png", mimeType: "image/png",
    buffer: Buffer.from(image, "base64") });
  await page.locator("#text-editor").waitFor({ timeout: 90000 }).catch(async error => {
    throw new Error("Conversion failed: " + await page.locator("#messages").textContent(), { cause: error });
  });
  assert.equal(await page.locator("#text-spelling-hint").isVisible(), true);
  const input = name => page.locator(`[data-text="${name}"]`);
  await input("select").click();
  const source = page.locator("#source-preview img");
  await source.scrollIntoViewIfNeeded();
  const rect = await source.boundingBox();
  await page.mouse.move(rect.x + rect.width * 55 / 700, rect.y + rect.height * 60 / 220);
  await page.mouse.down();
  await page.mouse.move(rect.x + rect.width * 610 / 700, rect.y + rect.height * 155 / 220, { steps: 5 });
  await page.mouse.up();
  await input("words").fill("VOTING LIBRARY");
  await input("suggest").click();
  const more = page.locator("[data-compare-more-fonts]");
  await more.waitFor({ state: "visible", timeout: 90000 }).catch(async error => {
    throw new Error("Font search failed: " + await page.locator("#text-editor [role=status]").allTextContents(), { cause: error });
  });
  const before = fontRequests.length;
  const current = await input("family").inputValue();
  assert.equal(await page.locator("[data-compare-more-note]").isVisible(), true);
  await more.click();
  await more.waitFor({ state: "hidden", timeout: 180000 });
  await page.waitForFunction(() => document.querySelectorAll("[data-font-results] button").length > 0,
    null, { timeout: 180000 });
  await page.waitForFunction(() => document.querySelector("[data-text-status]")?.textContent.includes("More font matches are ready"),
    null, { timeout: 180000 });
  assert.ok(fontRequests.length > before, "Expanded comparison should request additional available fonts.");
  assert.ok(await page.locator("[data-font-results] button").count() <= 4);
  assert.equal(await input("family").inputValue(), current);
  const alternative = page.locator("[data-font-results] button").last();
  const name = (await alternative.textContent()).split(" · ").at(-1);
  await alternative.click();
  assert.equal(await input("family").inputValue(), name);
  console.log(`Expanded comparison verified with ${fontRequests.length - before} additional font requests.`);
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
