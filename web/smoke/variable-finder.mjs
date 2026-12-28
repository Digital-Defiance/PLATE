/**
 * Headless Chromium smoke test for the standalone OFL variable-font finder.
 * Serves ``out/web-variable-finder`` on a loopback ephemeral port, checks zero
 * page/console errors, tests search + slider + toggles, and saves a screenshot.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { chromium } from "playwright";

const DIST = path.resolve(import.meta.dirname, "../dist");
const SHOT = path.resolve(import.meta.dirname, "../../out/web-variable-finder-dist-smoke.png");
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".bin": "application/octet-stream",
};

const server = http.createServer((req, res) => {
  const urlPath = (req.url || "/").split("?")[0];
  const filePath = path.join(DIST, urlPath === "/" ? "variable-finder.html" : urlPath);
  if (!filePath.startsWith(DIST) || !fs.existsSync(filePath)) {
    res.writeHead(404);
    res.end("Not found");
    return;
  }
  const ext = path.extname(filePath);
  res.writeHead(200, { "Content-Type": TYPES[ext] || "application/octet-stream" });
  fs.createReadStream(filePath).pipe(res);
});

await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const { port } = server.address();
const baseUrl = `http://127.0.0.1:${port}/variable-finder.html`;

const errors = [];
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1060, height: 900 } });
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (msg) => {
    if (msg.type() === "error" && !msg.text().includes("fonts.googleapis.com")) {
      errors.push(msg.text());
    }
  });
  await page.route("https://fonts.googleapis.com/**", (route) =>
    route.fulfill({ status: 200, contentType: "text/css", body: "" }),
  );
  await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelectorAll("article.card").length === 12);

  const statusText = await page.textContent("#status");
  assert.match(statusText || "", /Loaded 584 Google Fonts OFL variable fonts/);

  // Filter to "kreon" (Serif) and verify self-match #1 + serif results.
  await page.fill("#search", "kreon");
  await page.waitForFunction(() => {
    const first = document.querySelector("article.card strong");
    return first && first.textContent?.toLowerCase().includes("kreon");
  });

  // Exercise slider & toggles.
  await page.fill("#layout-weight", "0.85");
  await page.dispatchEvent("#layout-weight", "input");
  const wText = await page.textContent("#weight-val");
  assert.match(wText || "", /0\.85 layout \/ 0\.15 style/);
  await page.click("#dedup");
  await page.click("#serif-gate");
  await page.click("#dedup");
  await page.click("#serif-gate");

  const cardCount = await page.locator("article.card").count();
  assert.equal(cardCount, 12);
  const staticCardCount = await page.locator("article.static-card").count();
  assert.equal(staticCardCount, 6);
  // Adjust first card's wght slider and verify live CSS declaration updates.
  const firstSlider = page.locator("article.card input[type='range']").first();
  await firstSlider.fill("650");
  await firstSlider.dispatchEvent("input");
  const updatedCss = await page.locator("article.card pre").first().textContent();
  assert.match(updatedCss || "", /"wght" 650\.0/);
  await page.locator("article.card button.copy-btn").first().click();
  await page.screenshot({ path: SHOT, fullPage: false });
  // Verify bidirectional link preserves ?font= and ?from=editor context + ?variations= pre-fills sliders.
  await page.goto(`${baseUrl}?font=kreon&from=editor&variations=${encodeURIComponent('"wght" 675.0')}`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelectorAll("article.card").length === 12);
  const prefilledCss = await page.locator("article.card pre").first().textContent();
  assert.match(prefilledCss || "", /"wght" 675\.0/);
  const firstUse = page.locator("article.card button.use-btn").first();
  assert.equal(await firstUse.isDisabled(), false);
  const staticHref = await page.locator('a[href^="./substitutions.html"]').getAttribute("href");
  assert.match(staticHref || "", /font=kreon/);
  assert.match(staticHref || "", /from=editor/);
  await page.click('a[href^="./substitutions.html"]');
  await page.waitForURL("**/substitutions.html*");
  await page.waitForSelector("article.card");
  const backHref = await page.locator('a[href^="./variable-finder.html"]').getAttribute("href");
  assert.match(backHref || "", /from=editor/);
  await page.click('a[href^="./variable-finder.html"]');
  await page.waitForURL("**/variable-finder.html*");
  // Verify standalone "Use in PLATE" fallback navigates to ./?substitute=...&weight=...
  await page.goto(`${baseUrl}?font=kreon`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelectorAll("article.card").length === 12);
  const slider2 = page.locator("article.card input[type='range']").first();
  await slider2.fill("600");
  await slider2.dispatchEvent("input");
  await page.route("http://127.0.0.1:" + port + "/?*", (route) => {
    route.fulfill({ status: 200, contentType: "text/html", body: "<html><body>editor</body></html>" });
  });
  await page.locator("article.card button.use-btn").first().click();
  await page.waitForURL(/\?substitute=Kreon&weight=600&style=normal&variations=%22wght%22\+600\.0/);
  // Verify ?category=Serif pre-filters to Serif variable fonts.
  await page.goto(`${baseUrl}?category=Serif`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelectorAll("article.card").length > 0);
  const firstCat = await page.locator("article.card .badge").first().textContent();
  assert.equal(firstCat?.trim(), "Serif");

  // Verify commercial-font geometry handoff (?font=Henriette&sample=LANTERN&vec=...) never empties results!
  const fakeVec = Buffer.alloc(126 * 2);
  for (let i = 0; i < 126; i++) fakeVec.writeUInt16LE(i === 70 ? 0x3e00 : 0x3800, i * 2); // serif flare 1.5, others 0.5
  const b64url = fakeVec.toString("base64").replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  await page.goto(`${baseUrl}?font=Henriette&from=editor&sample=LANTERN&vec=${b64url}`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelectorAll("article.card").length === 12);
  assert.equal(await page.inputValue("#sample"), "LANTERN");
  assert.equal(await page.inputValue("#source"), "crop");
  assert.equal(await page.locator("article.static-card").count(), 6);
  const cropCat = await page.locator("article.card .badge").first().textContent();
  assert.equal(cropCat?.trim(), "Serif");

  // Verify cross-link to substitutions.html preserves &vec= and &sample= and renders 12 static OFL matches across >1,400 options.
  const staticCropHref = await page.locator('a[href^="./substitutions.html"]').getAttribute("href");
  assert.match(staticCropHref || "", /vec=/);
  assert.match(staticCropHref || "", /sample=LANTERN/);
  await page.click('a[href^="./substitutions.html"]');
  await page.waitForURL("**/substitutions.html*");
  await page.waitForFunction(() => document.querySelectorAll("article.static-card").length === 12);
  assert.equal(await page.inputValue("#sample"), "LANTERN");
  assert.equal(await page.inputValue("#source"), "crop");
  const optionCount = await page.locator("#source option").count();
  assert.ok(optionCount > 1400, `expected >1400 options in static finder, got ${optionCount}`);
  await page.fill("#search", "cardo");
  await page.waitForFunction(() => {
    const first = document.querySelector("#source option");
    return first && first.textContent?.toLowerCase().includes("cardo");
  });
  await page.waitForFunction(() => document.querySelectorAll("article.static-card").length === 12);
  // Round-trip back to variable-finder preserves &vec= and &sample=.
  const varBackHref = await page.locator('a[href^="./variable-finder.html"]').getAttribute("href");
  assert.match(varBackHref || "", /vec=/);
  assert.match(varBackHref || "", /sample=LANTERN/);

  // Verify bare commercial-font name without &vec= falls back gracefully instead of 0 cards.
  await page.goto(`${baseUrl}?font=Henriette`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelectorAll("article.card").length === 12);
  assert.match((await page.textContent("#status")) || "", /commercial\/not in OFL/);

  assert.deepEqual(errors, []);
  console.log("CHROMIUM SMOKE PASS:", statusText, "| cards:", cardCount, "| shot:", SHOT);
} finally {
  await browser.close();
  server.close();
}
