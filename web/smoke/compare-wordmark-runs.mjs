/** Compare whole-word and manually annotated split-run native finalists.
 * Usage from web/: node smoke/compare-wordmark-runs.mjs annotations.json input.json results.json new-output-dir
 * Input images are padded by 20 pixels, as in the multirun pilot.
 */
import fs from "node:fs/promises";
import path from "node:path";
import { build } from "esbuild";
import { chromium } from "playwright";

const [annotationsPath, inputPath, resultsPath, output] = process.argv.slice(2);
const fullMask = process.argv.includes("--full-mask");
const sameFaceControl = process.argv.includes("--same-face-control");
if (!output) throw new Error("Provide annotations, input, results and a new output directory.");
const annotations = JSON.parse(await fs.readFile(annotationsPath, "utf8"));
const inputs = new Map(JSON.parse(await fs.readFile(inputPath, "utf8")).map(r => [r.text, r]));
const results = new Map(JSON.parse(await fs.readFile(resultsPath, "utf8")).cases.map(r => [r.text, r]));
const bundle = await build({ entryPoints: ["src/text-fit.ts"], bundle: true, write: false,
  format: "iife", globalName: "PlateFit" });
await fs.mkdir(output);
const browser = await chromium.launch(), rows = [];
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  for (const [index, annotation] of annotations.entries()) {
    const source = (await fs.readFile(annotation.source)).toString("base64");
    async function candidate(text, box) {
      const entry = inputs.get(text), fit = results.get(text)?.methods.native[0];
      if (!entry || !fit) throw new Error("Missing fit: " + text);
      const face = entry.faces.find(f => f.key === fit.key);
      return { text, box, face: { variation: face.variation,
        bytes: (await fs.readFile(face.path)).toString("base64") },
        image: (await fs.readFile(entry.image)).toString("base64"), family: fit.family, key: fit.key };
    }
    const whole = await candidate(annotation.text, annotation.box);
    const parts = await Promise.all(annotation.parts.map(p => candidate(p.text, p.box)));
    const result = await page.evaluate(async ({ source, whole, parts, fullMask, sameFaceControl }) => {
      const image = async bytes => {
        const img = new Image(); img.src = "data:image/png;base64," + bytes; await img.decode(); return img;
      };
      const src = await image(source);
      const canvas = (w, h) => { const c = document.createElement("canvas"); c.width = w; c.height = h; return c; };
      const sourceCanvas = canvas(src.width, src.height), sourceCtx = sourceCanvas.getContext("2d");
      sourceCtx.drawImage(src, 0, 0);
      async function render(runs) {
        const mask = canvas(src.width, src.height), visual = canvas(src.width, src.height);
        const mc = mask.getContext("2d"), vc = visual.getContext("2d");
        mc.fillStyle = vc.fillStyle = "white";
        mc.fillRect(0, 0, src.width, src.height); vc.fillRect(0, 0, src.width, src.height);
        for (const [i, run] of runs.entries()) {
          const target = await image(run.image);
          const box = { x: 0, y: 0, width: target.width, height: target.height };
          const line = PlateFit.detectStraight(target, box);
          if (!line && !fullMask) throw new Error("No straight target: " + run.text);
          const alias = "RunFace" + i;
          const font = new FontFace(alias, Uint8Array.from(atob(run.face.bytes), c => c.charCodeAt(0)),
            { variationSettings: run.face.variation || "normal" });
          await font.load(); document.fonts.add(font);
          const fit = PlateFit.fitFonts(target, box, run.text, [{ family: alias, weight: "400" }],
            fullMask ? undefined : line.target, fullMask ? "black" : line.colour).fits[0];
          if (!fit) throw new Error("No fit: " + run.text);
          const [x, y, right, bottom] = run.box;
          for (const [ctx, colour] of [[mc, "black"], [vc, fullMask ? "black" : line.colour]]) {
            ctx.save(); ctx.beginPath(); ctx.rect(x, y, right - x, bottom - y); ctx.clip();
            ctx.translate(x - 20, y - 20);
            ctx.fillStyle = colour; ctx.font = "400 " + fit.size + "px " + alias;
            ctx.fontKerning = "normal"; ctx.letterSpacing = fit.tracking + "px";
            if (fullMask) ctx.wordSpacing = (fit.wordSpacing || 0) + "px";
            if (fit.offsets.length) {
              const chars = Array.from(run.text);
              chars.forEach((ch, j) => ctx.fillText(ch, fit.x +
                ctx.measureText(chars.slice(0, j).join("")).width + (fit.offsets[j] || 0), fit.baseline));
            } else ctx.fillText(run.text, fit.x, fit.baseline);
            ctx.restore();
          }
          document.fonts.delete(font);
        }
        const a = sourceCtx.getImageData(0, 0, src.width, src.height).data;
        const b = mc.getImageData(0, 0, src.width, src.height).data;
        let intersection = 0, union = 0;
        for (let j = 0; j < a.length; j += 4) {
          const targetInk = a[j] < 235, fittedInk = b[j] < 235;
          if (targetInk || fittedInk) union++;
          if (targetInk && fittedInk) intersection++;
        }
        return { iou: intersection / Math.max(1, union), png: visual.toDataURL("image/png") };
      }
      const result = { whole: await render([whole]), split: await render(parts) };
      if (sameFaceControl) result.sameFace = await render(parts.map(part => ({ ...part, face: whole.face })));
      return result;
    }, { source, whole, parts, fullMask, sameFaceControl });
    for (const method of Object.keys(result)) {
      await fs.writeFile(path.join(output, index + "-" + method + ".png"),
        Buffer.from(result[method].png.split(",")[1], "base64"));
    }
    rows.push({ text: annotation.text, whole: { key: whole.key, family: whole.family, iou: result.whole.iou },
      split: { parts: parts.map(p => ({ text: p.text, key: p.key, family: p.family })), iou: result.split.iou },
      ...(sameFaceControl ? { sameFace: { key: whole.key, family: whole.family, iou: result.sameFace.iou } } : {}) });
  }
} finally { await browser.close(); }
await fs.writeFile(path.join(output, "summary.json"), JSON.stringify({
  threshold: "grayscale < 235", rows,
  note: fullMask
    ? "Common binary ink mask. Text divisions are manual. Split runs have extra degrees of freedom."
    : "Manual boxes and a common binary ink mask. Split runs have extra degrees of freedom."
}, null, 2) + "\n");
