/** Build a blinded local A/B review from browser results and their export manifest.
 * Usage from web/: node smoke/commons-wordmark-review.mjs manifest.json results.json output.html
 */
import fs from "node:fs/promises";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { chromium } from "playwright";

const [manifestPath, resultsPath, output, methodNames] = process.argv.slice(2);
const methods = methodNames ? methodNames.split(",") : ["combined", "glyph_equal_cost"];
if (methods.length !== 2 || new Set(methods).size !== 2) throw new Error("Provide two distinct methods.");
if (!manifestPath || !resultsPath || !output) throw new Error("Provide manifest, results and a new HTML path.");
const keyPath = output + ".private-key.json";
for (const path of [output, keyPath]) {
  try { await fs.access(path); throw new Error("Output exists: " + path); }
  catch (error) { if (error.code !== "ENOENT") throw error; }
}
const manifest = JSON.parse(await fs.readFile(manifestPath, "utf8"));
const results = JSON.parse(await fs.readFile(resultsPath, "utf8")).cases;
if (manifest.length !== results.length) throw new Error("Mismatched case counts.");
const bundle = await build({ entryPoints: [fileURLToPath(new URL("../src/text-fit.ts", import.meta.url))],
  bundle: true, write: false, format: "iife", globalName: "PlateFit" });
const browser = await chromium.launch();
const cards = [], cases = {};
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  for (const [index, entry] of manifest.entries()) {
    const result = results[index];
    if (entry.text !== result.text) throw new Error("Mismatched case order.");
    const winners = methods.map(method => {
      const fit = result.methods[method][0];
      if (!fit) throw new Error("Missing candidate for " + entry.text);
      const face = entry.faces.find(f => f.key === fit.key);
      if (!face || face.missing.length) throw new Error("Unavailable face for " + entry.text);
      return { method, ...face, score: fit.score };
    });
    if (crypto.randomInt(2)) winners.reverse();
    const image = (await fs.readFile(entry.image)).toString("base64");
    const faces = await Promise.all(winners.map(async (face, i) => ({
      alias: "ReviewFace" + i, variation: face.variation,
      bytes: (await fs.readFile(face.path)).toString("base64")
    })));
    const previews = await page.evaluate(async ({ image, faces, text }) => {
      const img = new Image(); img.src = "data:image/png;base64," + image; await img.decode();
      const width = img.naturalWidth, height = img.naturalHeight;
      const box = { x: 0, y: 0, width, height };
      const line = PlateFit.detectStraight(img, box);
      if (!line) throw new Error("No line detected.");
      const canvas = () => { const c = document.createElement("canvas"); c.width = width; c.height = height; return c; };
      const source = canvas(); source.getContext("2d").drawImage(img, 0, 0);
      const previews = [];
      for (const face of faces) {
        const fontFace = new FontFace(face.alias, Uint8Array.from(atob(face.bytes), c => c.charCodeAt(0)),
          { variationSettings: face.variation || "normal" });
        await fontFace.load(); document.fonts.add(fontFace);
        const fit = PlateFit.fitFonts(img, box, text, [{ family: face.alias, weight: "400" }],
          line.target, line.colour).fits[0];
        if (!fit) throw new Error("Could not fit face.");
        const c = canvas(), ctx = c.getContext("2d");
        ctx.fillStyle = "white"; ctx.fillRect(0, 0, width, height);
        ctx.fillStyle = line.colour; ctx.font = "400 " + fit.size + "px " + face.alias;
        ctx.fontKerning = "normal"; ctx.letterSpacing = fit.tracking + "px";
        if (fit.offsets.length) {
          const chars = Array.from(text);
          chars.forEach((ch, i) => ctx.fillText(ch, fit.x + ctx.measureText(chars.slice(0, i).join("")).width +
            (fit.offsets[i] || 0), fit.baseline));
        } else ctx.fillText(text, fit.x, fit.baseline);
        previews.push(c.toDataURL("image/png")); document.fonts.delete(fontFace);
      }
      return { source: source.toDataURL("image/png"), previews };
    }, { image, faces, text: entry.text });
    const id = String(index + 1).padStart(3, "0");
    cards.push({ id, text: entry.text, ...previews });
    cases[id] = { text: entry.text, candidates: winners.map(({ method, key, family, score }) =>
      ({ method, key, family, score })) };
  }
} finally { await browser.close(); }
const packet = crypto.createHash("sha256").update(JSON.stringify(cases)).digest("hex");
const template = await fs.readFile(new URL("../../scripts/commons_wordmark_review.html", import.meta.url), "utf8");
const payload = JSON.stringify({ packet, cards }).replaceAll("<", "\\u003c");
await fs.writeFile(keyPath, JSON.stringify({ packet, methods, cases }, null, 2) + "\n", { flag: "wx", mode: 0o600 });
await fs.writeFile(output, template.replace("__DATA__", () => payload), { flag: "wx", mode: 0o600 });
console.log("Review:", output, "\nKeep private:", keyPath);
