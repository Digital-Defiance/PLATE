/** Compare a fitted line with a rasterized SVG.
 * Usage from web/: node smoke/render-text-fit.mjs image font-family words [candidate-index]
 * Uses locally installed fonts. Select the candidate index printed by the benchmark.
 */
import { readFile } from "node:fs/promises";
import { build } from "esbuild";
import { chromium } from "playwright";

const [file, family, words, index = "0"] = process.argv.slice(2);
const weight = process.env.PLATE_FIT_WEIGHT || "400";
if (!file || !family || !words) throw new Error("Provide an image, installed font and text.");
const source = (await readFile(file)).toString("base64");
const bundle = await build({ entryPoints: ["src/text-fit.ts"], bundle: true, write: false,
  format: "iife", globalName: "PlateFit" });
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  const result = await page.evaluate(async ({ source, family, weight, words, index, mime }) => {
    const image = new Image(); image.src = `data:${mime};base64,${source}`; await image.decode();
    const candidate = PlateFit.findLineCandidates(image)[Number(index)];
    if (!candidate) throw new Error("No candidate at that index.");
    const region = candidate.region, line = PlateFit.detectStraight(image, region);
    if (!line) throw new Error("No straight line detected.");
    const fit = PlateFit.fitFonts(image, region, words, [{ family, weight }], line.target, line.colour).fits[0];
    const canvas = document.createElement("canvas");
    canvas.width = image.width; canvas.height = image.height;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(image, 0, 0);
    const sourcePixels = ctx.getImageData(region.x, region.y, region.width, region.height).data;
    const bg = Array.from(sourcePixels.slice(0, 3));
    const rendered = [];
    for (const useOffsets of [false, true]) {
      const ns = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(ns, "svg"), text = document.createElementNS(ns, "text");
      svg.setAttribute("width", String(image.width)); svg.setAttribute("height", String(image.height));
      for (const [key, value] of Object.entries({ x: fit.x, y: fit.baseline, fill: line.colour,
        "font-family": family, "font-size": fit.size, "font-weight": fit.weight,
        "letter-spacing": fit.tracking, "font-kerning": "normal" })) text.setAttribute(key, String(value));
      if (useOffsets && fit.offsets.length) {
        const span = document.createElementNS(ns, "tspan");
        span.setAttribute("dx", fit.offsets.join(" ")); span.textContent = words; text.append(span);
      } else text.textContent = words;
      svg.append(text);
      const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)], { type: "image/svg+xml" }));
      const raster = new Image(); raster.src = url; await raster.decode();
      ctx.fillStyle = `rgb(${bg.join(",")})`; ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(raster, 0, 0); URL.revokeObjectURL(url);
      const pixels = ctx.getImageData(region.x, region.y, region.width, region.height).data;
      let intersection = 0, union = 0;
      for (let i = 0; i < pixels.length; i += 4) {
        const ink = p => Math.hypot(p[i] - bg[0], p[i + 1] - bg[1], p[i + 2] - bg[2]) > 90;
        const a = ink(sourcePixels), b = ink(pixels);
        if (a && b) intersection++;
        if (a || b) union++;
      }
      rendered.push(union ? intersection / union : 0);
    }
    return { family, weight, region, estimated: fit.score, svgWithoutOffsets: rendered[0], svgWithOffsets: rendered[1] };
  }, { source, family, weight, words, index, mime: /\.jpe?g$/i.test(file) ? "image/jpeg" : "image/png" });
  console.log(JSON.stringify(result, null, 2));
} finally {
  await browser.close();
}
