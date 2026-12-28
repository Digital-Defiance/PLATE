/** End-to-end check against the built site: npm run build, add the wheel, then npm run smoke:text. */
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { chromium } from "playwright";

const dist = fileURLToPath(new URL("../dist/", import.meta.url));
const server = createServer(async (request, response) => {
  const url = new URL(request.url, "http://localhost");
  const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : url.pathname));
  if (!file.startsWith(dist)) return response.writeHead(404).end();
  try {
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" : "application/octet-stream";
    const bytes = await readFile(file);
    response.writeHead(200, { "content-type": type }).end(bytes);
  } catch {
    response.writeHead(404).end();
  }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
let browser;
try {
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 1000 }, acceptDownloads: true });
  page.on("pageerror", error => console.error(error));
  page.on("requestfailed", request => console.error(request.url(), request.failure()?.errorText));
  const requests = [];
  page.on("request", request => requests.push({ url: request.url(), method: request.method() }));
  await page.goto(origin);
  assert.equal(await page.locator("#text-editor").isVisible(), false);
  const image = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 800;
    canvas.height = 340;
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, 800, 340);
    context.fillStyle = "#172643";
    context.font = "bold 58px Arial";
    context.fillText("VOTING LIBRARY", 105, 135);
    context.fillText("EDITABLE", 112, 287);
    context.fillStyle = "#d93d46";
    context.fillRect(665, 64, 57, 57);
    return canvas.toDataURL().split(",")[1];
  });
  await page.locator("#file-input").setInputFiles({ name: "type-test.png", mimeType: "image/png",
    buffer: Buffer.from(image, "base64") });
  await page.locator("#text-editor").waitFor({ timeout: 180000 }).catch(async error => {
    throw new Error(`Conversion did not finish. ${await page.locator("#messages").textContent()}`, { cause: error });
  });
  await page.locator("#text-editor > details > summary").click();
  console.log("Converted the synthetic source.");
  // Preview background: view only, behind both previews.
  const backdrop = () => page.locator("#svg-preview").evaluate(el => [getComputedStyle(el).backgroundColor, getComputedStyle(el).backgroundImage]);
  await page.locator('#preview-backdrop [data-backdrop="#ffffff"]').click();
  assert.deepEqual(await backdrop(), ["rgb(255, 255, 255)", "none"]);
  await page.locator("#backdrop-colour").fill("#336699");
  assert.deepEqual(await page.locator("#source-preview").evaluate(el => getComputedStyle(el).backgroundColor), "rgb(51, 102, 153)");
  await page.locator('#preview-backdrop [data-backdrop="checker"]').click();
  assert.notEqual((await backdrop())[1], "none");
  // Lines of lettering are found and read right after conversion, with PLATE's own OCR files.
  await page.waitForFunction(() => document.querySelectorAll("#source-preview [data-found]").length >= 2, null, { timeout: 90000 });
  const found = await page.locator("#source-preview [data-found]").evaluateAll(nodes => nodes.map(n => n.getAttribute("data-found")));
  assert.deepEqual(found.sort(), ["EDITABLE", "VOTING LIBRARY"]);
  assert.ok(requests.filter(request => request.url.includes("/ocr/")).every(request => request.url.startsWith(`${origin}/`)));
  assert.equal(await page.locator("#text-editor > details").getAttribute("open"), "");
  const input = name => page.locator(`[data-text="${name}"]`);
  const selectRegion = async (x0, y0, x1, y1) => {
    await input("select").click();
    const source = page.locator("#source-preview img");
    await source.scrollIntoViewIfNeeded();
    const rect = await source.boundingBox();
    await page.mouse.move(rect.x + rect.width * x0 / 800, rect.y + rect.height * y0 / 340);
    await page.mouse.down();
    await page.mouse.move(rect.x + rect.width * x1 / 800, rect.y + rect.height * y1 / 340, { steps: 5 });
    await page.mouse.up();
  };
  const start = requests.length;
  await selectRegion(80, 70, 638, 153);
  await page.waitForFunction(() => document.querySelector('[data-text="words"]').value === "VOTING LIBRARY",
    null, { timeout: 90000 }).catch(async error => {
    const status = await page.locator("#text-editor [data-text-status]").textContent();
    const recognized = await input("words").inputValue();
    throw new Error(`OCR did not complete. ${status} Text: ${recognized}. Requests: ${JSON.stringify(requests.slice(start))}`, { cause: error });
  });
  const ocrRequests = requests.slice(start);
  assert.ok(ocrRequests.some(request => request.url.endsWith("eng.traineddata.gz")));
  // Automatic fitting can fetch Google font files while OCR is running.
  assert.ok(ocrRequests.every(request => {
    const url = new URL(request.url);
    return request.method === "GET" && (request.url.startsWith(`${origin}/`) ||
      ["fonts.googleapis.com", "fonts.gstatic.com"].includes(url.hostname));
  }), JSON.stringify(ocrRequests));
  assert.ok(ocrRequests.filter(request => request.url.includes("/ocr/"))
    .every(request => request.url.startsWith(`${origin}/`)));
  // A second OCR pass offers an alternative without overwriting the current text.
  await input("ocr").click();
  await page.waitForFunction(() => !document.querySelector('[data-text="ocr"]').disabled, null, { timeout: 90000 });
  assert.equal(await input("words").inputValue(), "VOTING LIBRARY");
  // Georgia where installed; otherwise any other installed font from the picker.
  const pick = await input("font-picker").evaluate(select => {
    const names = [...select.options].map(option => option.value).filter(Boolean);
    return names.includes("Georgia") ? "Georgia" : names.find(name => !/^(serif|sans-serif|monospace|Arial)$/.test(name)) ?? names[0];
  });
  await input("font-picker").selectOption(pick);
  assert.match(await page.locator("#text-editor [data-text-status]").textContent(), new RegExp(`Fitted ${pick}`));
  assert.equal(await page.locator(".text-overlay text[data-name=\"Live text\"]").getAttribute("font-family"), pick);
  await input("family").fill("Arial");
  await input("family").press("Tab");
  await input("weight").selectOption("700");
  await input("fit").click();
  const fit = await page.locator("#text-editor [data-text-status]").textContent();
  const overlap = Number(fit.match(/overlap (\d+)%/)?.[1]);
  assert.ok(overlap >= 85, fit);
  assert.ok(await page.locator("#svg-preview [data-text-selected]").count() >= 10);
  await input("words").fill("Voting library");
  await input("select-all-outlines").click();
  const selectionAudit = await page.locator("#svg-preview > svg").evaluate(root => {
    const paint = [...root.querySelectorAll("path,rect,circle,ellipse,polygon,polyline,line,text,image,use")];
    const chosen = paint.filter(n => n.hasAttribute("data-text-selected"));
    return paint.slice(paint.indexOf(chosen[0]), paint.indexOf(chosen.at(-1)) + 1)
      .filter(n => !chosen.includes(n)).map(n => {
        const b = n.getBBox();
        return { id: n.id, fill: getComputedStyle(n).fill, box: [b.x, b.y, b.width, b.height] };
      });
  });
  await input("apply").click();
  if (!await page.locator("#svg-preview text").count()) {
    throw new Error("Text replacement refused. " + await page.locator("#text-editor [data-text-status]").textContent()
      + " Intervening: " + JSON.stringify(selectionAudit));
  }
  assert.equal(await page.locator("#svg-preview text").textContent(), "Voting library");
  // Keeping a line moves straight on to the next line PLATE found, with its outlines selected.
  assert.equal(await input("words").inputValue(), "EDITABLE");
  assert.match(await page.locator("#text-editor [data-text-status]").textContent(), /^Kept “Voting library”\. Next: “EDITABLE”\./);
  assert.ok(await page.locator("#svg-preview [data-text-selected]").count() >= 6);

  await selectRegion(83, 225, 460, 304);
  await input("words").fill("EDITABLE");
  await input("select-all-outlines").click();
  const suppliedFont = process.env.PLATE_TEXT_FONT;
  if (suppliedFont) {
    await page.getByText("Use your own font", { exact: true }).click();
    await input("font-file").setInputFiles(suppliedFont);
    await page.waitForFunction(() => !document.querySelector('[data-text="embed"]').disabled);
    await input("embed").check();
  }
  await input("fit").click();
  await page.getByText("Adjust placement and spacing", { exact: true }).click();
  await input("curve").fill("400");
  await input("spacing").fill("0, -1, 1");
  await input("apply").click();
  assert.equal(await page.locator("#svg-preview textPath").textContent(), "EDITABLE");
  await page.getByRole("button", { name: "Edit “Voting library”" }).click();
  assert.equal(await input("words").inputValue(), "Voting library");
  assert.equal(await input("apply").textContent(), "Save text changes");
  await input("words").fill("VOTING LIBRARY");
  await input("apply").click();
  assert.deepEqual((await page.locator("#svg-preview text").allTextContents()).sort(), ["EDITABLE", "VOTING LIBRARY"]);
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download SVG" }).click();
  const download = await downloading;
  const svg = await readFile(await download.path(), "utf8");
  assert.equal(download.suggestedFilename(), "type-test.svg");
  const valid = await page.evaluate(svg => {
    const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
    const curve = doc.querySelector("textPath");
    const id = curve?.getAttribute("href")?.slice(1);
    return !doc.querySelector("parsererror") && doc.querySelectorAll("text").length === 2 &&
      doc.getElementById(id)?.localName === "path" &&
      curve.querySelector("tspan")?.getAttribute("dx")?.trim().split(/\s+/).join(" ") === "0 -1 1" &&
      !!doc.querySelector('[fill="#d93d46"]');
  }, svg);
  assert.equal(valid, true);
  if (suppliedFont) assert.match(svg, /@font-face\{[^}]+;src:url\(data:font\//);
  if (process.env.PLATE_TEXT_SCREENSHOT) await page.screenshot({ path: process.env.PLATE_TEXT_SCREENSHOT, fullPage: true });
  await input("undo").click();
  assert.deepEqual((await page.locator("#svg-preview text").allTextContents()).sort(), ["EDITABLE", "Voting library"]);
  await input("undo").click();
  assert.equal(await page.locator("#svg-preview textPath").count(), 0);
  await input("undo").click();
  assert.equal(await page.locator("#svg-preview text").count(), 0);
  // Switch language and read a new accented line using the same-origin model.
  await page.locator("[data-ocr-language]").selectOption("fra");
  const frenchImage = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 800; canvas.height = 340;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "white"; ctx.fillRect(0, 0, 800, 340);
    ctx.fillStyle = "#172643"; ctx.font = "bold 58px Arial";
    ctx.fillText("ÉCOLE FRANÇAISE", 105, 135);
    return canvas.toDataURL().split(",")[1];
  });
  const oldSource = await page.locator("#source-preview img").getAttribute("src");
  await page.locator("#file-input").setInputFiles({ name: "french.png", mimeType: "image/png",
    buffer: Buffer.from(frenchImage, "base64") });
  await page.waitForFunction(old => {
    const img = document.querySelector("#source-preview img");
    return img?.complete && img.naturalWidth && img.getAttribute("src") !== old;
  }, oldSource, { timeout: 180000 });
  const frenchStart = requests.length;
  await selectRegion(80, 65, 710, 155);
  await page.waitForFunction(() => document.querySelector('[data-text="words"]').value === "ÉCOLE FRANÇAISE",
    null, { timeout: 90000 });
  assert.ok(requests.slice(frenchStart).some(request => request.url.endsWith("fra.traineddata.gz")) ||
    requests.some(request => request.url.endsWith("fra.traineddata.gz")));
  await input("family").fill("Arial");
  await input("family").press("Tab");
  await input("fit").click();
  await input("select-all-outlines").click();
  await input("apply").click();
  assert.equal(await page.locator("#svg-preview text").textContent(), "ÉCOLE FRANÇAISE");
  console.log(`Local OCR, ${overlap}% font fit, manual text correction before and after replacement, SVG download and undo verified.`);
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
