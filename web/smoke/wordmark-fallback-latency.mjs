/** Time the editor fitter in Chromium on saved baseline and fallback manifests.
 * Usage from web/: node smoke/wordmark-fallback-latency.mjs baseline.json fallback.json output.json
 */
import { readFile, writeFile } from "node:fs/promises";
import { performance } from "node:perf_hooks";
import { build } from "esbuild";
import { chromium } from "playwright";

const [baselinePath, fallbackPath, output] = process.argv.slice(2);
if (!baselinePath || !fallbackPath || !output) throw new Error("Provide two manifests and an output path.");
const baseline = JSON.parse(await readFile(baselinePath, "utf8"));
const fallback = new Map(JSON.parse(await readFile(fallbackPath, "utf8")).map(e => [e.text, e]));
const bundle = await build({ entryPoints: ["src/text-fit.ts"], bundle: true, write: false,
  format: "iife", globalName: "PlateFit" });

function quantile(values, q) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b), index = (sorted.length - 1) * q;
  return sorted[Math.floor(index)] + (sorted[Math.ceil(index)] - sorted[Math.floor(index)]) * (index % 1);
}
function facesFor(entry) {
  return entry.methods.combined.map(key => {
    const face = entry.faces.find(f => f.key === key);
    if (!face || face.missing.length) throw new Error("Missing face " + key);
    return face;
  });
}
async function encode(face) {
  return { key: face.key, variation: face.variation, bytes: (await readFile(face.path)).toString("base64") };
}
const browser = await chromium.launch(), rows = [];
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  for (const [index, entry] of baseline.entries()) {
    const original = facesFor(entry);
    const expanded = fallback.has(entry.text) ? facesFor(fallback.get(entry.text)) : [];
    const oldKeys = new Set(original.map(f => f.key));
    const extra = expanded.filter(f => !oldKeys.has(f.key));
    const image = (await readFile(entry.image)).toString("base64");
    const faces = await Promise.all(original.map(encode));
    const additional = await Promise.all(extra.map(encode));
    const row = await page.evaluate(async ({ image, faces, additional, text, index, hasFallback }) => {
      const img = new Image(); img.src = "data:image/png;base64," + image; await img.decode();
      const box = { x: 0, y: 0, width: img.naturalWidth, height: img.naturalHeight };
      const line = PlateFit.detectStraight(img, box);
      if (!line) throw new Error("No line detected");
      const loaded = [];
      async function load(group, prefix) {
        const start = performance.now(), fonts = [];
        for (const [i, face] of group.entries()) {
          const alias = "Latency" + index + prefix + i;
          const font = new FontFace(alias, Uint8Array.from(atob(face.bytes), c => c.charCodeAt(0)),
            { variationSettings: face.variation || "normal" });
          await font.load(); document.fonts.add(font); loaded.push(font);
          fonts.push({ family: alias, weight: "400" });
        }
        return { fonts, ms: performance.now() - start };
      }
      function fit(fonts) {
        const start = performance.now();
        const result = PlateFit.fitFonts(img, box, text, fonts, line.target, line.colour).fits;
        return { ms: performance.now() - start, score: result[0]?.score ?? null };
      }
      try {
        const original = await load(faces, "Base");
        const warm = fit(original.fonts);
        if (warm.score === null) throw new Error("No baseline fit");
        const baseRuns = Array.from({ length: 3 }, () => fit(original.fonts).ms);
        const triggered = warm.score < .6;
        let extraLoad = 0, extraRuns = [], extraScore = null;
        if (triggered && hasFallback && additional.length) {
          const group = await load(additional, "Extra"); extraLoad = group.ms;
          extraScore = fit(group.fonts).score;
          extraRuns = Array.from({ length: 3 }, () => fit(group.fonts).ms);
        }
        return { triggered, hasFallback, score: warm.score, extraScore, baselineLoadMs: original.ms,
          extraLoadMs: extraLoad, baseRuns, extraRuns, extraFaces: triggered ? additional.length : 0 };
      } finally { for (const font of loaded) document.fonts.delete(font); }
    }, { image, faces, additional, text: entry.text, index, hasFallback: fallback.has(entry.text) });
    if (row.triggered && !row.hasFallback) throw new Error("No expanded data for triggered case " + entry.text);
    rows.push({ text: entry.text, ...row });
  }
} finally { await browser.close(); }
const median = a => quantile(a, .5);
const stats = a => ({ p50: quantile(a, .5), p95: quantile(a, .95) });
const triggered = rows.filter(r => r.triggered);
const summary = {
  cases: rows.length, triggered: triggered.length,
  baselineWarmFitMs: stats(rows.map(r => median(r.baseRuns))),
  incrementalWarmFitMsTriggered: stats(triggered.map(r => median(r.extraRuns) || 0)),
  totalWarmFitMs: stats(rows.map(r => median(r.baseRuns) + (median(r.extraRuns) || 0))),
  baselineFontLoadMs: stats(rows.map(r => r.baselineLoadMs)),
  extraFontLoadMsTriggered: stats(triggered.map(r => r.extraLoadMs)),
  additionalFaces: rows.reduce((n, r) => n + r.extraFaces, 0)
};
await writeFile(output, JSON.stringify({ summary, rows,
  scope: "Chromium fitFonts timings, three warm runs per group. Excludes atlas retrieval, Node file reads, image decode and editor UI." }, null, 2) + "\n");
console.log(JSON.stringify(summary, null, 2));
