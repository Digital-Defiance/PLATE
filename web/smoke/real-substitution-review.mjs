// Build an offline, blinded review packet using PLATE's actual text fitter.
// Usage: node smoke/real-substitution-review.mjs manifest.json /tmp/review.html
import fs from "node:fs/promises";
import path from "node:path";
import crypto from "node:crypto";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { chromium } from "playwright";

const [manifestPath, output] = process.argv.slice(2);
if (!manifestPath || !output) throw new Error("Provide a manifest and a new output HTML path.");
const base = path.dirname(path.resolve(manifestPath));
const manifest = JSON.parse(await fs.readFile(manifestPath, "utf8"));
if (!Array.isArray(manifest.cases) || !manifest.cases.length) throw new Error("No cases.");
const keyPath = output + ".private-key.json";
for (const file of [output, keyPath]) {
  try { await fs.access(file); throw new Error("Output exists: " + file); }
  catch (error) { if (error.code !== "ENOENT") throw error; }
}
const bundle = await build({ entryPoints: [fileURLToPath(new URL("../src/text-fit.ts", import.meta.url))],
  bundle: true, write: false, format: "iife", globalName: "PlateFit" });
const browser = await chromium.launch();
const cards = [], key = {};
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  for (const [index, item] of manifest.cases.entries()) {
    if (!Array.isArray(item.candidates) || item.candidates.length !== 3 ||
        !Array.isArray(item.region) || item.region.length !== 4 ||
        !item.text || !item.rewrite) throw new Error("Invalid case " + index);
    const file = path.resolve(base, item.image);
    const bytes = await fs.readFile(file);
    const mime = /\.jpe?g$/i.test(file) ? "image/jpeg" : "image/png";
    const candidates = await Promise.all(item.candidates.map(async (candidate, n) => ({
      name: candidate.name, weight: candidate.weight || "400", style: candidate.style || "normal",
      font: (await fs.readFile(path.resolve(base, candidate.path))).toString("base64"),
      alias: "reviewface" + n,
    })));
    // Deterministic shuffle, with the answer key kept outside the review packet.
    const seed = crypto.createHash("sha256").update(bytes).update(item.text).digest();
    for (let n = 2; n > 0; n--) {
      const j = seed[n] % (n + 1);
      [candidates[n], candidates[j]] = [candidates[j], candidates[n]];
    }
    const result = await page.evaluate(async ({ imageData, mime, region, text, rewrite, candidates }) => {
      const image = new Image();
      image.src = "data:" + mime + ";base64," + imageData;
      await image.decode();
      const [x, y, width, height] = region;
      if (region.some(v => !Number.isInteger(v)) || x < 0 || y < 0 || width < 1 || height < 1 ||
          x + width > image.width || y + height > image.height) throw new Error("Invalid crop");
      const box = { x, y, width, height };
      const line = PlateFit.detectStraight(image, box);
      if (!line) throw new Error("No straight lettering detected in crop");
      const canvas = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; };
      const source = canvas(width, height), sc = source.getContext("2d");
      sc.fillStyle = "white"; sc.fillRect(0, 0, width, height);
      sc.drawImage(image, x, y, width, height, 0, 0, width, height);
      const previews = [];
      for (const candidate of candidates) {
        const data = Uint8Array.from(atob(candidate.font), c => c.charCodeAt(0));
        const face = new FontFace(candidate.alias, data, { weight: candidate.weight, style: candidate.style });
        await face.load(); document.fonts.add(face);
        const font = { family: candidate.alias, weight: candidate.weight, style: candidate.style };
        const fit = PlateFit.fitFonts(image, box, text, [font], line.target, line.colour).fits[0];
        if (!fit) throw new Error("Could not fit candidate");
        const render = (words, expand) => {
          const probe = canvas(1, 1).getContext("2d");
          const fontCss = (font.style === "italic" ? "italic " : "") + font.weight + " " + fit.size + "px " + font.family;
          probe.font = fontCss;
          const w = expand ? Math.min(8192, Math.max(width, Math.ceil(probe.measureText(words).width +
            Math.abs(fit.tracking) * words.length + Math.max(0, fit.x - x) + 20))) : width;
          const c = canvas(w, height), ctx = c.getContext("2d");
          ctx.fillStyle = "white"; ctx.fillRect(0, 0, w, height);
          ctx.fillStyle = line.colour; ctx.font = fontCss; ctx.fontKerning = "normal";
          ctx.letterSpacing = fit.tracking + "px";
          if (!expand && fit.offsets.length) {
            const chars = Array.from(words);
            chars.forEach((ch, i) => {
              const prefix = chars.slice(0, i).join("");
              ctx.fillText(ch, fit.x - x + ctx.measureText(prefix).width + (fit.offsets[i] || 0), fit.baseline - y);
            });
          } else ctx.fillText(words, fit.x - x, fit.baseline - y);
          return c.toDataURL("image/png");
        };
        previews.push({ name: candidate.name, score: fit.score, original: render(text, false), rewrite: render(rewrite, true) });
        document.fonts.delete(face);
      }
      return { source: source.toDataURL("image/png"), previews };
    }, { imageData: bytes.toString("base64"), mime, region: item.region, text: item.text,
      rewrite: item.rewrite, candidates });
    const id = String(index + 1).padStart(3, "0");
    key[id] = { source_sha256: crypto.createHash("sha256").update(bytes).digest("hex"),
      candidates: result.previews.map(({ name, score }) => ({ name, score })) };
    cards.push({ id, text: item.text, rewrite: item.rewrite, source: result.source,
      candidates: result.previews.map(({ original, rewrite }) => ({ original, rewrite })) });
  }
} finally { await browser.close(); }
const packet = crypto.createHash("sha256").update(JSON.stringify(key)).digest("hex");
const template = await fs.readFile(new URL("../../scripts/real_substitution_review.html", import.meta.url), "utf8");
const payload = JSON.stringify({ packet, cards }).replaceAll("<", "\\u003c");
await fs.writeFile(keyPath, JSON.stringify({ packet, cases: key }, null, 2) + "\n", { flag: "wx", mode: 0o600 });
await fs.writeFile(output, template.replace("__DATA__", () => payload), { flag: "wx", mode: 0o600 });
console.log("Review:", output, "\nKeep private:", keyPath);
