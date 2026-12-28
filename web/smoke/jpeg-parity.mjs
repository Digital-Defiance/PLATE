/**
 * End-to-end Chromium parity smoke test for JPEG decoding in the browser worker:
 * verifies that converting `samples/fixtures/research_force_logo.jpeg` (`smooth` + `2x`)
 * in Chromium produces the exact native `libjpeg-turbo` shape/anchor counts (`37` shapes,
 * `343` anchors) rather than Pyodide Pillow's IJG `libjpeg` 9 drift (`44` shapes, `390` anchors).
 */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { createServer } from "node:http";
import { readdir, readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const logoPath = fileURLToPath(new URL("../../samples/fixtures/research_force_logo.jpeg", import.meta.url));

const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist)) return res.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" :
      file.endsWith(".png") ? "image/png" : "application/octet-stream";
    res.writeHead(200, { "content-type": type }).end(await readFile(file));
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(origin);

  const files = await readdir(dist);
  const clientFile = files.find(f => f.startsWith("client-") && f.endsWith(".js"));
  assert.ok(clientFile, "missing built client bundle in web/dist");
  const jpegBytes = await readFile(logoPath);

  const out = await page.evaluate(async ({ clientFile, bytesArr }) => {
    const mod = await import(`./${clientFile}`);
    const client = new mod.PlateClient();
    try {
      const res = await client.convert({
        imageBytes: new Uint8Array(bytesArr),
        filename: "research_force_logo.jpeg",
        config: { preset: "smooth", upscale: 2.0 },
      });
      return { svg: res.svg, stats: res.stats };
    } finally {
      client.dispose();
    }
  }, { clientFile, bytesArr: Array.from(jpegBytes) });

  assert.equal(out.stats.shapes, 37, `expected 37 native libjpeg-turbo shapes, got ${out.stats.shapes}`);
  assert.equal(out.stats.anchors, 343, `expected 343 native libjpeg-turbo anchors, got ${out.stats.anchors}`);
  const sha = createHash("sha256").update(out.svg).digest("hex");
  console.log(`JPEG PARITY PASS: shapes=${out.stats.shapes} anchors=${out.stats.anchors} svg_sha256=${sha}`);
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
