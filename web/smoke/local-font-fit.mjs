/** Fit a locally supplied font to a detected straight line without publishing it.
 * Usage from web/: node smoke/local-font-fit.mjs image.png font.otf "Words"
 */
import { readFile } from "node:fs/promises";
import { build } from "esbuild";
import { chromium } from "playwright";

const [imagePath, fontPath, words] = process.argv.slice(2);
if (!imagePath || !fontPath || !words) throw new Error("Provide an image, font file and transcription.");
const [source, font] = await Promise.all([readFile(imagePath), readFile(fontPath)]);
const bundle = await build({ entryPoints: ["src/text-fit.ts"], bundle: true, write: false,
  format: "iife", globalName: "PlateFit" });
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  const result = await page.evaluate(async ({ source, font, words, mime }) => {
    const face = new FontFace("Local benchmark font", Uint8Array.from(atob(font), c => c.charCodeAt(0)));
    await face.load(); document.fonts.add(face);
    const image = new Image(); image.src = `data:${mime};base64,${source}`; await image.decode();
    const candidates = PlateFit.findLineCandidates(image);
    return candidates.map(candidate => {
      const line = PlateFit.detectStraight(image, candidate.region);
      if (!line || PlateFit.detectArc(image, candidate.region)) return null;
      const fit = PlateFit.fitFonts(image, candidate.region, words,
        [{ family: "Local benchmark font", weight: "400" }], line.target, line.colour).fits[0];
      return fit ? { region: candidate.region, estimatedOverlap: fit.score,
        unrefinedOverlap: fit.unrefinedScore, size: fit.size, tracking: fit.tracking } : null;
    }).filter(Boolean);
  }, { source: source.toString("base64"), font: font.toString("base64"), words,
    mime: /\.jpe?g$/i.test(imagePath) ? "image/jpeg" : "image/png" });
  console.log(JSON.stringify(result, null, 2));
} finally {
  await browser.close();
}
