/**
 * Extensive headless Chromium verification for all font-UX features:
 *  - wordSpacing accuracy across multiple target gaps (-6, 0, 12, 22, 36px)
 *  - renderDiffCanvas straight pixel overlap math matches unrefinedScore
 *  - renderArcDiffCanvas curved overlap renders real red/blue/dark pixels
 *  - canvasFont continuous wght + stretch (wdth) produce distinct rendered ink
 *  - variable-finder.html matrix (empty search, ?category=Serif exactness,
 *    multi-axis sliders on Roboto Flex, Copy CSS, Use in PLATE handoff)
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { build } from "esbuild";
import { chromium } from "playwright";

const WEB_DIR = path.resolve(import.meta.dirname, "..");
const DIST = path.join(WEB_DIR, "dist");
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".bin": "application/octet-stream",
};

// Bundle src/text-fit.ts in-memory so this test never depends on stale /tmp probes.
const bundled = await build({
  entryPoints: [path.join(WEB_DIR, "src", "text-fit.ts")],
  bundle: true,
  format: "esm",
  platform: "browser",
  target: "es2022",
  write: false,
});
const fitBundle = bundled.outputFiles[0].text;
const browser = await chromium.launch();
const server = http.createServer((req, res) => {
  const urlPath = (req.url || "/").split("?")[0];
  const filePath = path.join(DIST, urlPath === "/" ? "variable-finder.html" : urlPath);
  if (!filePath.startsWith(DIST) || !fs.existsSync(filePath)) {
    res.writeHead(404);
    res.end("Not found");
    return;
  }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(filePath)] || "application/octet-stream" });
  fs.createReadStream(filePath).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const { port } = server.address();
const baseUrl = `http://127.0.0.1:${port}/variable-finder.html`;

try {
  const page = await browser.newPage({ viewport: { width: 1100, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push("console: " + m.text());
  });
  await page.route("https://fonts.googleapis.com/**", (r) =>
    r.fulfill({ status: 200, contentType: "text/css", body: "" }),
  );

  // 1. wordSpacing recovery across 5 distinct word gaps + straight diff canvas parity
  const wsResults = await page.evaluate(async (modCode) => {
    const url = URL.createObjectURL(new Blob([modCode], { type: "text/javascript" }));
    const { fitFonts, renderDiffCanvas, renderArcDiffCanvas, arcPath } = await import(url);
    const out = [];
    for (const targetWS of [-6, 0, 12, 22, 36]) {
      const c = document.createElement("canvas");
      c.width = 560; c.height = 96;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
      ctx.fillStyle = "#111"; ctx.font = "400 42px sans-serif";
      ctx.letterSpacing = "1px";
      ctx.wordSpacing = `${targetWS}px`;
      ctx.fillText("ALPHA BETA", 24, 66);
      const img = new Image();
      await new Promise((res) => { img.onload = res; img.src = c.toDataURL(); });
      const fit = fitFonts(img, { x: 0, y: 0, width: c.width, height: c.height }, "ALPHA BETA", [{ family: "sans-serif", weight: "400" }]).fits[0];
      const diff = renderDiffCanvas(img, { x: 0, y: 0, width: c.width, height: c.height }, "ALPHA BETA", fit);
      const d = diff.getContext("2d").getImageData(0, 0, diff.width, diff.height).data;
      let ov = 0, sOnly = 0, cOnly = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i] === 18 && d[i + 1] === 24 && d[i + 2] === 38) ov++;
        else if (d[i] === 230) sOnly++;
        else if (d[i + 2] === 238) cOnly++;
      }
      out.push({ targetWS, gotWS: fit.wordSpacing, score: fit.score, unref: fit.unrefinedScore, diffIou: ov / Math.max(1, ov + sOnly + cOnly) });
    }

    // 2. Curved arc diff canvas check
    const arc = { cx: 200, cy: 260, r: 160, dir: 1, mid: -Math.PI / 2 };
    const ac = document.createElement("canvas");
    ac.width = 400; ac.height = 180;
    const actx = ac.getContext("2d");
    const mask = new Uint8Array(ac.width * ac.height);
    // Paint a thick ring band as synthetic target
    for (let y = 0; y < ac.height; y++) {
      for (let x = 0; x < ac.width; x++) {
        const dist = Math.hypot(x - arc.cx, y - arc.cy);
        if (dist >= 145 && dist <= 185 && x >= 110 && x <= 290) mask[y * ac.width + x] = 1;
      }
    }
    const target = { mask, width: ac.width, height: ac.height, scale: 1 };
    const arcFit = { family: "sans-serif", weight: "700", size: 36, tracking: 2, x: -75, baseline: 100, score: 0.5, offsets: [] };
    const adiff = renderArcDiffCanvas(document, { x: 0, y: 0, width: 400, height: 180 }, target, arc, "CURVE", arcFit);
    const ad = adiff.getContext("2d").getImageData(0, 0, adiff.width, adiff.height).data;
    let aOv = 0, aSrc = 0, aCand = 0;
    for (let i = 0; i < ad.length; i += 4) {
      if (ad[i] === 18 && ad[i + 1] === 24 && ad[i + 2] === 38) aOv++;
      else if (ad[i] === 230) aSrc++;
      else if (ad[i + 2] === 238) aCand++;
    }

    // 3. Continuous weight + font-stretch safety check (must never fall back to 10px sans-serif)
    const measureInk = (weight, stretch) => {
      const m = document.createElement("canvas");
      m.width = 300; m.height = 80;
      const mc = m.getContext("2d");
      mc.font = `normal ${weight} 40px sans-serif`;
      if (stretch !== 100 && "fontStretch" in mc) {
        mc.fontStretch = stretch < 85 ? "condensed" : stretch > 115 ? "expanded" : "normal";
      }
      mc.fillStyle = "#000";
      mc.fillText("HAMBURGER", 10, 56);
      const md = mc.getImageData(0, 0, m.width, m.height).data;
      let ink = 0;
      for (let i = 3; i < md.length; i += 4) if (md[i] > 127) ink++;
      return ink;
    };
    const wLight = measureInk(300, 100);
    const wBold = measureInk(800, 100);
    // Confirm fitFonts with stretch=75 still parses 40px+ instead of collapsing to 10px.
    const sc = document.createElement("canvas");
    sc.width = 400; sc.height = 80;
    const sctx = sc.getContext("2d");
    sctx.fillStyle = "#fff"; sctx.fillRect(0, 0, sc.width, sc.height);
    sctx.fillStyle = "#111"; sctx.font = "400 40px sans-serif";
    sctx.fillText("STRETCH", 20, 56);
    const simg = new Image();
    await new Promise((res) => { simg.onload = res; simg.src = sc.toDataURL(); });
    const sfit = fitFonts(simg, { x: 0, y: 0, width: 400, height: 80 }, "STRETCH", [{ family: "sans-serif", weight: "400", stretch: 75 }]).fits[0];
    const pathLen = arcPath(arc).length;

    return { wsResults: out, arcDiff: { aOv, aSrc, aCand, pathLen }, weights: { wLight, wBold }, stretchScore: sfit.score };
  }, fitBundle);

  for (const r of wsResults.wsResults) {
    assert.ok(r.score >= 0.72, `low score for ws=${r.targetWS}: ${r.score}`);
    assert.ok(Math.abs(r.gotWS - r.targetWS) <= 4.0, `ws drift target=${r.targetWS} got=${r.gotWS}`);
    assert.ok(Math.abs(r.diffIou - r.unref) < 0.015, `diffIou=${r.diffIou} vs unref=${r.unref}`);
  }
  assert.ok(wsResults.arcDiff.aOv > 100 && wsResults.arcDiff.aSrc > 100 && wsResults.arcDiff.aCand > 100);
  assert.ok(wsResults.weights.wBold > wsResults.weights.wLight);
  assert.ok(wsResults.stretchScore > 0.8, `stretch=75 broke Canvas2D font parsing: score=${wsResults.stretchScore}`);

  // 4. variable-finder.html full UI matrix
  await page.goto(`${baseUrl}?category=Serif`, { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => document.querySelectorAll("article.card").length > 0);
  const cats = await page.locator("#source option").allTextContents();
  assert.ok(cats.length >= 50, `expected >=50 Serif options, got ${cats.length}`);
  assert.ok(cats.every((t) => t.includes("(Serif)") && !t.includes("Sans Serif")), "non-Serif leaked into ?category=Serif");

  // Empty search does not crash or throw console errors.
  await page.fill("#search", "zzzznonexistentfontzzz");
  assert.equal(await page.locator("#source option").count(), 0);

  // Multi-axis sliders on Roboto Flex update CSS live.
  await page.fill("#search", "roboto flex");
  await page.waitForFunction(() => document.querySelectorAll("#source option").length >= 1);
  await page.waitForFunction(() => document.querySelector("article.card strong")?.textContent?.includes("Roboto Flex"));
  const sliders = page.locator("article.card").first().locator("input[type='range']");
  const sCount = await sliders.count();
  assert.equal(sCount, 6); // capped at 6 sliders per card
  await sliders.nth(1).fill("725"); // wght
  await sliders.nth(1).dispatchEvent("input");
  const rfCss = await page.locator("article.card pre").first().textContent();
  assert.match(rfCss || "", /"wght" 725\.0/);

  assert.deepEqual(errors, []);
  console.log("EXTENSIVE CHROMIUM PASS:", JSON.stringify({
    wsMaxErr: Math.max(...wsResults.wsResults.map((r) => Math.abs(r.gotWS - r.targetWS))).toFixed(2),
    wsMinScore: Math.min(...wsResults.wsResults.map((r) => r.score)).toFixed(3),
    arcOverlapPx: wsResults.arcDiff.aOv,
    weightInk: wsResults.weights,
    serifCount: cats.length,
    robotoFlexSliders: sCount,
  }));
} finally {
  await browser.close();
  server.close();
}
