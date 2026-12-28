/** Compare saved local shortlist candidates with the editor's Chromium fitter.
 * Usage from web/ node smoke/width-browser-fit.mjs manifest.json output.json
 */
import { readFile, writeFile } from "node:fs/promises";
import { build } from "esbuild";
import { chromium } from "playwright";

const [manifestPath, outputPath] = process.argv.slice(2);
const fullMask = process.argv.includes("--full-mask");
if (!manifestPath || !outputPath) throw new Error("Provide a manifest and output path.");
const cases = JSON.parse(await readFile(manifestPath, "utf8"));
const bundle = await build({ entryPoints: ["src/text-fit.ts"], bundle: true, write: false,
  format: "iife", globalName: "PlateFit" });
const browser = await chromium.launch();
const results = [];
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  for (const [index, entry] of cases.entries()) {
    const faces = [];
    for (const [i, face] of entry.faces.entries()) {
      if (face.missing.length) continue;
      faces.push({ ...face, alias: `WidthBench${index}_${i}`,
        bytes: (await readFile(face.path)).toString("base64") });
    }
    const image = (await readFile(entry.image)).toString("base64");
    const result = await page.evaluate(async ({ image, faces, text, fullMask }) => {
      const variations = {};
      for (const face of faces) {
        const font = new FontFace(face.alias, Uint8Array.from(atob(face.bytes), c => c.charCodeAt(0)),
          { variationSettings: face.variation || "normal" });
        await font.load();
        document.fonts.add(font);
        variations[face.alias] = font.variationSettings;
      }
      const img = new Image();
      img.src = `data:image/png;base64,${image}`;
      await img.decode();
      const region = { x: 0, y: 0, width: img.naturalWidth, height: img.naturalHeight };
      const line = PlateFit.detectStraight(img, region);
      const fits = PlateFit.fitFonts(img, region, text, faces.map(f => ({ family: f.alias, weight: "400" })),
        fullMask ? undefined : line?.target, fullMask ? "black" : line?.colour).fits;
      return { lineDetected: !!line, variations,
        fits: fits.map(f => ({ alias: f.family, score: f.score, unrefinedScore: f.unrefinedScore,
          size: f.size, tracking: f.tracking })) };
    }, { image, faces, text: entry.text, fullMask });
    const fits = result.fits.map(fit => {
      const face = faces.find(f => f.alias === fit.alias);
      return { ...fit, key: face.key, family: face.family, variation: result.variations[fit.alias] };
    });
    const methods = Object.fromEntries(Object.entries(entry.methods).map(([name, keys]) =>
      [name, fits.filter(f => keys.includes(f.key)).sort((a, b) => b.score - a.score)]));
    results.push({ text: entry.text, lineDetected: result.lineDetected, methods,
      missing: entry.faces.filter(f => f.missing.length).map(f => ({ key: f.key, characters: f.missing })) });
  }
  await writeFile(outputPath, JSON.stringify({ scope: "Chromium text fitting of the top three atlas candidates per method",
    cases: results }, null, 2) + "\n");
} finally {
  await browser.close();
}
