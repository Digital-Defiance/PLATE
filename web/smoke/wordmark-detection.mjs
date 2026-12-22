/** Regression for tall letters in transparent, wide wordmarks. */
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { build } from "esbuild";
import { chromium } from "playwright";

const bundle = await build({ entryPoints: ["src/text-fit.ts"], bundle: true, write: false,
  format: "iife", globalName: "PlateFit" });
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  const research = (await readFile("../samples/fixtures/research_force_logo.jpeg")).toString("base64");
  const result = await page.evaluate(async research => {
    const canvas = document.createElement("canvas");
    canvas.width = 1000; canvas.height = 333;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#00a990"; ctx.fillRect(35, 110, 155, 105);
    ctx.fillStyle = "#191c39"; ctx.font = "bold 145px Arial";
    ctx.fillText("Wavestead", 220, 220);
    const right = 220 + ctx.measureText("Wavestead").width;
    const image = new Image();
    image.src = canvas.toDataURL(); await image.decode();
    const candidates = PlateFit.findLineCandidates(image);
    const region = { x: 0, y: 0, width: canvas.width, height: canvas.height };
    const keep = { width: canvas.width, height: canvas.height, scale: 1,
      mask: new Uint8Array(canvas.width * canvas.height).fill(1) };
    const darkPixels = crop => {
      const p = crop.getContext("2d").getImageData(0, 0, crop.width, crop.height).data;
      let count = 0;
      for (let i = 0; i < p.length; i += 4) if (p[i] < 128 && p[i + 1] < 128) count++;
      return count;
    };
    const before = darkPixels(PlateFit.lineOcrCanvas(image, region, keep));
    const after = darkPixels(PlateFit.lineOcrCanvas(image, region, keep, "#191c39"));
    image.src = "data:image/jpeg;base64," + research; await image.decode();
    return { right, candidates, before, after, taglines: PlateFit.findLineCandidates(image) };
  }, research);
  assert.ok(result.candidates.some(({ region: r }) =>
    r.x < 250 && r.x + r.width > result.right - 50 && r.width > 500),
  `Expected a full wordmark candidate, got ${JSON.stringify(result)}`);
  assert.ok(result.taglines.some(({ region: r }) =>
    r.x < 210 && r.x + r.width > 930 && r.y > 1000),
  `Expected a full tracked tagline candidate, got ${JSON.stringify(result)}`);
  assert.ok(result.after > 0 && result.after < result.before,
    "The OCR crop should remove the differently coloured icon and retain the text");
  console.log("Transparent wordmark and tracked tagline detection verified.");
} finally {
  await browser.close();
}
