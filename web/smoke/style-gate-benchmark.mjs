/** Compare shared-face and separate-face splits on controlled synthetic pairs. */
import fs from "node:fs/promises";
import { build } from "esbuild";
import { chromium } from "playwright";

const [manifestPath, outputPath] = process.argv.slice(2);
if (!outputPath) throw new Error("Provide manifest and output paths.");
const manifest = JSON.parse(await fs.readFile(manifestPath, "utf8"));
const faces = await Promise.all(manifest.candidates.map(async (path, i) => ({
  alias: `GateFace${i}`, path, bytes: (await fs.readFile(path)).toString("base64")
})));
const bundle = await build({ entryPoints: ["src/text-fit.ts"], bundle: true, write: false,
  format: "iife", globalName: "PlateFit" });
const browser = await chromium.launch(), rows = [];
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  await page.evaluate(async faces => {
    for (const face of faces) {
      const font = new FontFace(face.alias, Uint8Array.from(atob(face.bytes), c => c.charCodeAt(0)));
      await font.load(); document.fonts.add(font);
    }
  }, faces);
  for (const row of manifest.cases) {
    const image = (await fs.readFile(row.image)).toString("base64");
    const scores = await page.evaluate(async ({ image, parts, boundary, aliases }) => {
      const canvas = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; };
      const img = new Image(); img.src = "data:image/png;base64," + image; await img.decode();
      const w = img.width, h = img.height, original = canvas(w, h), oc = original.getContext("2d");
      oc.drawImage(img, 0, 0);
      const target = oc.getImageData(0, 0, w, h).data;
      async function run(text, left, right) {
        const padded = canvas(right-left+40, h+40), pc = padded.getContext("2d");
        pc.fillStyle = "white"; pc.fillRect(0, 0, padded.width, padded.height);
        pc.drawImage(img, left, 0, right-left, h, 20, 20, right-left, h);
        const targetImage = new Image(); targetImage.src = padded.toDataURL(); await targetImage.decode();
        const box = { x: 0, y: 0, width: padded.width, height: padded.height };
        const fits = PlateFit.fitFonts(targetImage, box, text,
          aliases.map(family => ({ family, weight: "400" })), undefined, "black").fits;
        return aliases.map(alias => {
          const fit = fits.find(f => f.family === alias);
          if (!fit) throw new Error("Missing fit " + alias);
          const c = canvas(w, h), ctx = c.getContext("2d");
          ctx.save(); ctx.beginPath(); ctx.rect(left, 0, right-left, h); ctx.clip();
          ctx.translate(left-20, -20); ctx.fillStyle = "black";
          ctx.font = "400 " + fit.size + "px " + alias;
          ctx.fontKerning = "normal"; ctx.letterSpacing = fit.tracking + "px";
          ctx.wordSpacing = (fit.wordSpacing || 0) + "px";
          if (fit.offsets.length) {
            const chars = Array.from(text);
            chars.forEach((ch, j) => ctx.fillText(ch, fit.x +
              ctx.measureText(chars.slice(0, j).join("")).width + (fit.offsets[j] || 0), fit.baseline));
          } else ctx.fillText(text, fit.x, fit.baseline);
          ctx.restore();
          const pixels = ctx.getImageData(0, 0, w, h).data;
          let intersection = 0, predicted = 0, actual = 0;
          for (let y = 0; y < h; y++) for (let x = left; x < right; x++) {
            const k = (y*w+x)*4, a = target[k] < 235, b = pixels[k+3] > 127;
            actual += Number(a); predicted += Number(b); intersection += Number(a && b);
          }
          return { intersection, predicted, actual };
        });
      }
      const whole = await run(parts.join(" "), 0, w);
      const left = await run(parts[0], 0, boundary), right = await run(parts[1], boundary, w);
      const score = (...counts) => {
        const sum = key => counts.reduce((n, c) => n + c[key], 0);
        return sum("intersection") / Math.max(1, sum("actual") + sum("predicted") - sum("intersection"));
      };
      let same = { score: -1 }, separate = { score: -1 }, single = { score: -1 };
      for (let i = 0; i < aliases.length; i++) {
        if (score(whole[i]) > single.score) single = { score: score(whole[i]), face: i };
        for (let j = 0; j < aliases.length; j++) {
          const s = score(left[i], right[j]);
          if (i === j && s > same.score) same = { score: s, face: i };
          if (s > separate.score) separate = { score: s, faces: [i, j] };
        }
      }
      return { whole: single, same, separate, gain: separate.score - same.score };
    }, { image, parts: row.parts, boundary: row.boundary, aliases: faces.map(f => f.alias) });
    rows.push({ id: row.id, partition: row.partition, label: row.label, change: row.change, ...scores });
  }
} finally { await browser.close(); }
await fs.writeFile(outputPath, JSON.stringify({ candidates: manifest.candidates, cases: rows }, null, 2) + "\n");
