/**
 * End-to-end Chromium smoke test for the new in-editor button:
 * "Match free variable fonts here" ([data-match-variable-inline]).
 *
 * Converts the Lantern logo in Pyodide, waits for automatic line discovery,
 * opens "Other font matches", clicks "Match free variable fonts here", and
 * confirms same-origin fetch of variable-index.json + variable-vectors.f16.bin,
 * Google Fonts CSS2 requests, and zero page/console errors.
 */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const source = fileURLToPath(new URL("../../samples/fixtures/lantern_voting/source.jpeg", import.meta.url));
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
  const page = await browser.newPage({ viewport: { width: 1360, height: 1100 } });
  const errors = [];
  const fetched = [];
  page.on("pageerror", e => errors.push("pageerror: " + e.message));
  page.on("console", m => { if (m.type() === "error") errors.push("console: " + m.text()); });
  page.on("request", r => fetched.push(r.url()));
  await page.route("https://fonts.googleapis.com/**", r =>
    r.fulfill({ status: 200, contentType: "text/css", body: "" }));

  await page.goto(origin);
  await page.locator("#file-input").setInputFiles(source);
  await page.locator("#text-editor").waitFor({ timeout: 300000 });
  await page.locator("#text-editor > details > summary").click();
  await page.waitForFunction(() => document.querySelectorAll("#source-preview [data-found]").length >= 1, null, { timeout: 90000 });
  const reviewBtn = page.getByRole("button", { name: /^Review / }).first();
  await reviewBtn.waitFor({ timeout: 30000 });
  await reviewBtn.click();

  const btn = page.locator("[data-match-variable-inline]");
  await btn.waitFor({ state: "attached", timeout: 90000 });
  await btn.evaluate(el => {
    const d = el.closest("details");
    if (d) d.open = true;
  });
  assert.ok((await page.locator("[data-fit-free-inline]").count()) >= 1, "expected [data-fit-free-inline] beside commercial hits");
  // Verify "Find free variable match" beside a commercial hit opens variable-finder with &vec= and &sample=
  const popupPromise = page.waitForEvent("popup");
  await page.getByRole("button", { name: "Find free variable match" }).first().click();
  const popup = await popupPromise;
  await popup.waitForLoadState("domcontentloaded");
  assert.match(popup.url(), /[?&]vec=[A-Za-z0-9_-]{336}/, `expected 336-char vec= in popup URL: ${popup.url()}`);
  assert.match(popup.url(), /[?&]sample=/, `expected sample= in popup URL: ${popup.url()}`);
  await popup.waitForFunction(() => document.querySelectorAll("article.card").length === 12);
  await popup.close();

  await btn.click();

  await page.waitForFunction(
    () => (document.querySelector("#text-editor [data-text-status]")?.textContent || "").includes("variable OFL fonts"),
    null,
    { timeout: 60000 },
  );
  // Let async font-load + overlap ranking finish.
  await page.waitForFunction(
    () => (document.querySelector("#text-editor [data-text-status]")?.textContent || "").includes("Matched") ||
          (document.querySelector("#text-editor [data-text-status]")?.textContent || "").includes("Could not load"),
    null,
    { timeout: 60000 },
  );
  const status = await page.locator("#text-editor [data-text-status]").textContent();
  assert.ok(fetched.some(u => u.startsWith(origin) && u.includes("variable-index.json")), "variable-index.json not fetched same-origin");
  assert.ok(fetched.some(u => u.startsWith(origin) && u.includes("variable-vectors.f16.bin")), "variable-vectors.f16.bin not fetched same-origin");
  assert.ok(fetched.some(u => u.startsWith(origin) && u.includes("static-ofl-index.json")), "static-ofl-index.json not fetched same-origin");
  assert.ok(fetched.some(u => u.startsWith(origin) && u.includes("static-ofl-vectors.i8.bin")), "static-ofl-vectors.i8.bin not fetched same-origin");
  assert.ok(fetched.some(u => u.startsWith("https://fonts.googleapis.com/")), "expected Google Fonts CSS2 request");

  // Exercise the new in-editor variable-axis sliders + one-click Auto-fit axes.
  const axesPanel = page.locator("[data-variable-axes]");
  await axesPanel.waitFor({ state: "visible", timeout: 15000 });
  const firstSlider = axesPanel.locator("input[type='range']").first();
  const sliderCount = await axesPanel.locator("input[type='range']").count();
  assert.ok(sliderCount >= 1, `expected >=1 variable axis slider, got ${sliderCount}`);
  const axisTag = await firstSlider.getAttribute("data-axis");
  const maxVal = Number(await firstSlider.getAttribute("max"));
  const minVal = Number(await firstSlider.getAttribute("min"));
  const midVal = Math.round((minVal + maxVal) / 2);
  await firstSlider.fill(String(midVal));
  await firstSlider.dispatchEvent("input");
  const valReadout = await axesPanel.locator(`[data-axis-val="${axisTag}"]`).textContent();
  assert.equal(Number(valReadout), midVal, `slider readout mismatch: ${valReadout} vs ${midVal}`);

  await page.locator("[data-auto-fit-axes]").click();
  await page.waitForFunction(
    () => (document.querySelector("#text-editor [data-text-status]")?.textContent || "").includes("Auto-fitted"),
    null,
    { timeout: 60000 },
  );
  const autoStatus = await page.locator("#text-editor [data-text-status]").textContent();
  assert.match(autoStatus || "", /evals\)\./);

  assert.deepEqual(errors, []);
  console.log("INLINE VARIABLE MATCH PASS:", JSON.stringify({
    status,
    sliderCount,
    axisTag,
    autoStatus,
    googleCssCalls: fetched.filter(u => u.startsWith("https://fonts.googleapis.com/")).length,
  }));
} finally {
  if (browser) await browser.close();
  server.close();
}
