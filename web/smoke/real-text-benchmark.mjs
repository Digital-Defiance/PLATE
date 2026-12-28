/** Measure automatic lettering proposals on the owner's real logo fixtures.
 * Run against a built site. Results are local and may contain private font names.
 */
import { createServer } from "node:http";
import { readFile, access, writeFile } from "node:fs/promises";
import path from "node:path";
import { chromium } from "playwright";

const dist = path.resolve(process.env.PLATE_DEMO_BUILD || "dist");
const root = path.resolve("..");
const cases = [
  { name: "research-force", file: path.join(root, "samples/fixtures/research_force_logo.jpeg"),
    expected: ["RESEARCH FORCE", "INDEPENDENT RESEARCH. ON THE RECORD."] },
  { name: "lantern", file: path.join(root, "samples/fixtures/lantern_voting/source.jpeg"),
    expected: ["LANTERN", "VOTING LIBRARY"] },
];
const wavestead = process.env.PLATE_WAVESTEAD;
try {
  if (!wavestead) throw new Error("No optional Wavestead fixture");
  await access(wavestead);
  cases.push({ name: "wavestead", file: wavestead, expected: ["Wavestead"] });
} catch { /* Optional fixture. */ }

const server = createServer(async (request, response) => {
  const url = new URL(request.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist + path.sep)) return response.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" : "application/octet-stream";
    response.writeHead(200, { "content-type": type }).end(await readFile(file));
  } catch { response.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 1100 } });
  page.on("pageerror", error => console.error(error));
  const results = [];
  for (const item of cases.filter(item => !process.env.PLATE_TEXT_BENCH_CASE ||
    item.name === process.env.PLATE_TEXT_BENCH_CASE)) {
    console.log(`Processing ${item.name}…`);
    await page.goto(`http://127.0.0.1:${server.address().port}/`);
    await page.locator("#file-input").setInputFiles(item.file);
    await page.locator("#text-editor").waitFor({ timeout: 180000 });
    await page.locator("#text-editor > details > summary").click();
    await page.waitForFunction(() => {
      const progress = document.querySelector("[data-reconstruction-progress]");
      const status = document.querySelector("[data-text-status]")?.textContent ?? "";
      return progress?.hidden && (document.querySelectorAll("[data-reconstruction-lines] input").length > 0 ||
        /Looking for lettering|Fitting detected lines/.test(status) === false && status.length > 0);
    }, null, { timeout: 120000 }).catch(() => console.error(`Lettering scan timed out: ${item.name}`));
    const lines = await page.locator("[data-reconstruction-lines] label").evaluateAll(labels => labels.map(label => ({
      text: label.textContent ?? "", fit: label.dataset.fitOverlap, unrefined: label.dataset.unrefinedOverlap,
    })));
    const proposals = lines.map(({ text: line, fit, unrefined }) => {
      const match = line.match(/“(.+?)” · (.+?) · (\d+)% (?:initial|estimated) ink overlap/);
      return match ? { text: match[1], family: match[2], inkOverlapPercent: Number(match[3]),
        spacingGainPoints: fit === undefined || unrefined === undefined ? null :
          Math.round((Number(fit) - Number(unrefined)) * 1000) / 10, detail: line } : { detail: line };
    });
    const normalize = text => text.toUpperCase().replace(/[^A-Z0-9]/g, "");
    const missing = item.expected.filter(text => !proposals.some(p => normalize(p.text ?? "") === normalize(text)));
    const row = { name: item.name, expected: item.expected, missing, proposals,
      status: await page.locator("[data-text-status]").textContent() };
    results.push(row);
    console.log(JSON.stringify(row));
  }
  if (process.env.PLATE_TEXT_BENCH_OUTPUT) {
    await writeFile(process.env.PLATE_TEXT_BENCH_OUTPUT, JSON.stringify(results, null, 2) + "\n");
  }
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
