/** Exercise the browser's actual OCR crops and selection rule without tracing. */
import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createServer } from "node:http";
import { build } from "esbuild";
import { chromium } from "playwright";

const [variants, output] = process.argv.slice(2);
if (!variants || !output) throw new Error("Provide the variants directory and a new JSONL output path.");
const web = fileURLToPath(new URL("../", import.meta.url));
const bundle = await build({
  stdin: { contents: `export { detectStraight, lineOcrCanvas } from "./src/text-fit.ts";
    export { readLine, tryGrayscaleReading, preferGrayscaleReading } from "./src/text-ocr.ts";`,
    resolveDir: web, sourcefile: "ocr-bench.ts" },
  bundle: true, format: "esm", platform: "browser", write: false,
});
const cases = [
  { case: "research-force-heading", source: 0, box: [40, 930, 1110, 1025], word: "RESEARCH FORCE" },
  { case: "research-force-tagline", source: 0, box: [165, 1060, 980, 1105], word: "INDEPENDENT RESEARCH. ON THE RECORD." },
  { case: "lantern-line", source: 1, box: [220, 825, 805, 900], word: "VOTING LIBRARY" },
];
const conditions = ["clean", "jpeg35", "half", "quarter"];
const server = createServer(async (req, res) => {
  try {
    const pathname = new URL(req.url, "http://localhost").pathname;
    if (pathname === "/") return res.end("<!doctype html><title>PLATE OCR benchmark</title>");
    if (pathname === "/bench.js") {
      res.setHeader("content-type", "text/javascript");
      return res.end(bundle.outputFiles[0].contents);
    }
    const input = /^\/input\/(clean|jpeg35|half|quarter)\/([01])\.png$/.exec(pathname);
    if (input) return res.end(await fs.readFile(path.join(variants, input[1], `source-${input[2]}.png`)));
    if (!/^\/ocr\/[a-zA-Z0-9_.-]+$/.test(pathname)) throw new Error("Invalid asset");
    const file = path.join(web, "dist", pathname);
    res.setHeader("content-type", file.endsWith(".wasm") ? "application/wasm" :
      file.endsWith(".js") ? "text/javascript" : "application/octet-stream");
    res.end(await fs.readFile(file));
  } catch { res.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(origin);
  const rows = [];
  for (const condition of conditions) for (const item of cases) {
    const result = await page.evaluate(async ({ origin, condition, item }) => {
      const { detectStraight, lineOcrCanvas, readLine, tryGrayscaleReading, preferGrayscaleReading } =
        await import(origin + "/bench.js");
      const image = new Image();
      image.src = `/input/${condition}/${item.source}.png`;
      await image.decode();
      const [x, y, right, bottom] = item.box;
      const region = { x, y, width: right - x, height: bottom - y };
      const straight = detectStraight(image, region);
      const binary = lineOcrCanvas(image, region, straight?.target);
      const gray = lineOcrCanvas(image, region, straight?.target, straight?.colour, "gray");
      const first = await readLine(binary);
      const second = await readLine(gray);
      const selected = tryGrayscaleReading(first) && preferGrayscaleReading(first, second) ? second : first;
      return { first, second, selected };
    }, { origin, condition, item });
    rows.push({ condition, case: item.case, word: item.word, ...result });
  }
  await fs.writeFile(output, rows.map(row => JSON.stringify(row)).join("\n") + "\n", { flag: "wx" });
} finally {
  await browser?.close();
  await new Promise(resolve => server.close(resolve));
}
