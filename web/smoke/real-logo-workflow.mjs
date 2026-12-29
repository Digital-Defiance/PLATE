/** Exercise the built PLATE editor on annotated full-size logos in Chromium.
 * Usage: node smoke/real-logo-workflow.mjs NEW_OUTPUT_DIR [--case CASE]
 * Google font requests are fulfilled from a local Google Fonts checkout.
 */
import { createServer } from "node:http";
import * as fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = fileURLToPath(new URL("../../", import.meta.url));
const dist = path.join(root, "web/dist");
const [outputArg, flag, wanted] = process.argv.slice(2);
if (!outputArg || (flag && (flag !== "--case" || !wanted))) throw new Error("Provide a new output directory and optionally --case NAME.");
const output = path.resolve(outputArg);
const fonts = process.env.GOOGLE_FONTS;
if (!fonts) throw new Error("Set GOOGLE_FONTS to the local Google Fonts checkout.");
const wavestead = process.env.WAVESTEAD_PNG;
const variantDir = process.env.PLATE_REAL_VARIANT_DIR;
const variants = variantDir ? JSON.parse(await fs.readFile(path.join(variantDir, "manifest.json"), "utf8")) : null;
const selectedCases = process.env.PLATE_REAL_CASES?.split(",");
const portableFamilies = process.env.PLATE_OPEN_FONTS_ONLY
  ? new Set(JSON.parse(await fs.readFile(path.join(root, "web/fonts/google-catalog.json"), "utf8")).map(row => row.family))
  : null;
const reviewed = process.env.PLATE_COMMONS_REVIEWED
  ? JSON.parse(await fs.readFile(path.join(root, "docs/commons-lettering-reviewed-v1.json"), "utf8")).cases
  : [];
const commonsCases = await Promise.all(reviewed.map(async entry => {
  const bytes = await fs.readFile(path.join(root, entry.image));
  return { id: "commons-" + entry.id, image: entry.image,
    box: [0, 0, bytes.readUInt32BE(16), bytes.readUInt32BE(20)], text: entry.text };
}));
const cases = [
  { id: "research-force-heading", image: "samples/fixtures/research_force_logo.jpeg", box: [40, 930, 1110, 1025], text: "RESEARCH FORCE" },
  { id: "research-force-tagline", image: "samples/fixtures/research_force_logo.jpeg", box: [165, 1060, 980, 1105], text: "INDEPENDENT RESEARCH. ON THE RECORD." },
  { id: "lantern-heading", image: "samples/fixtures/lantern_voting/source.jpeg", box: [205, 110, 805, 370], evaluation: [190, 110, 830, 370], text: "LANTERN" },
  { id: "lantern-line", image: "samples/fixtures/lantern_voting/source.jpeg", box: [220, 825, 805, 900], text: "VOTING LIBRARY" },
  ...(wavestead ? [{ id: "wavestead", image: path.resolve(wavestead), box: [710, 245, 2110, 490], text: "Wavestead" }] : []),
  ...commonsCases,
].filter(c => (!wanted || c.id === wanted) && (!selectedCases || selectedCases.includes(c.id)));
if (!cases.length) throw new Error("Unknown case or missing WAVESTEAD_PNG.");
await fs.mkdir(output, { mode: 0o700 });

const server = createServer(async (req, res) => {
  try {
    const url = new URL(req.url, "http://localhost");
    const file = path.resolve(dist, "." + (url.pathname === "/" ? "/index.html" : decodeURIComponent(url.pathname)));
    if (!file.startsWith(dist + path.sep)) throw new Error("Invalid path");
    const data = await fs.readFile(file);
    const type = /\.m?js$/.test(file) ? "text/javascript" : file.endsWith(".html") ? "text/html" :
      file.endsWith(".wasm") ? "application/wasm" : file.endsWith(".json") ? "application/json" : "application/octet-stream";
    res.writeHead(200, { "content-type": type }).end(data);
  } catch { res.writeHead(404).end(); }
});
await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
const origin = `http://127.0.0.1:${server.address().port}`;
const slug = s => s.toLowerCase().replace(/[^a-z0-9]/g, "");
const directories = new Map();
for (const section of ["ofl", "apache", "ufl"]) {
  try {
    for (const d of await fs.readdir(path.join(fonts, section), { withFileTypes: true }))
      if (d.isDirectory()) directories.set(d.name, path.join(fonts, section, d.name));
  } catch (error) { if (error.code !== "ENOENT") throw error; }
}
const weightNames = [["thin", 100], ["extralight", 200], ["light", 300], ["regular", 400], ["medium", 500],
  ["semibold", 600], ["bold", 700], ["extrabold", 800], ["black", 900]];
const served = new Map();
const appliedByImage = new Map();
async function fontCss(url) {
  const spec = new URL(url).searchParams.get("family") ?? "";
  const match = /^(.*):ital,wght@([01]),(\d+)$/.exec(spec);
  if (!match) return null;
  const [, family, italic, weight] = match;
  const dir = directories.get(slug(family));
  if (!dir) return null;
  const files = (await fs.readdir(dir)).filter(f => /\.(ttf|otf)$/i.test(f));
  const styled = files.filter(f => /italic|oblique/i.test(f) === (italic === "1"));
  const variable = styled.find(f => f.includes("wght"));
  const rank = f => {
    const n = slug(f.replace(/\.[^.]+$/, "").split("-").at(-1));
    return (weightNames.find(([label]) => n.startsWith(label)) ?? ["regular", 400])[1];
  };
  // Match longer names first so ExtraBold does not resolve as Bold.
  const chosen = variable ?? styled.sort((a, b) => Math.abs(rank(a) - +weight) - Math.abs(rank(b) - +weight))[0];
  if (!chosen) return null;
  const bytes = await fs.readFile(path.join(dir, chosen));
  served.set(spec, chosen);
  return `@font-face{font-family:${JSON.stringify(family)};font-style:${italic === "1" ? "italic" : "normal"};font-weight:${weight};src:url(data:font/ttf;base64,${bytes.toString("base64")}) format("truetype");}`;
}

let browser;
const results = [];
try {
  browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1500, height: 1100 }, acceptDownloads: true });
  await context.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin === origin) return route.continue();
    // PLATE's pinned Pyodide runtime and wheels normally come from this CDN.
    if (url.hostname === "cdn.jsdelivr.net") return route.continue();
    if (url.hostname === "fonts.googleapis.com") {
      const css = await fontCss(url.href);
      return route.fulfill({ status: css ? 200 : 404, contentType: "text/css", body: css ?? "" });
    }
    return route.abort();
  });
  const page = await context.newPage();
  await page.addInitScript(() => {
    const OriginalWorker = window.Worker;
    window.__plateWorkerErrors = [];
    window.Worker = class extends OriginalWorker {
      constructor(...args) {
        super(...args);
        this.addEventListener("message", event => {
          if (event.data?.type === "error" || event.data?.kind === "error")
            window.__plateWorkerErrors.push(event.data);
        });
      }
    };
  });
  page.on("pageerror", error => console.error("Page error:", error.message));
  page.on("requestfailed", request => console.error("Request failed:", request.url(), request.failure()?.errorText));
  let currentImage = "";
  const input = name => page.locator(`[data-text="${name}"]`);
  const status = () => page.locator("#text-editor [data-text-status]").textContent();
  async function settled() {
    await page.waitForFunction(() => {
      const s = document.querySelector("#text-editor [data-text-status]")?.textContent ?? "";
      return s && !/Reading this region|Checking the font|Identifying the font|first search loads/.test(s);
    }, null, { timeout: 180000 });
  }
  async function select(box) {
    await input("select").click();
    const img = page.locator("#source-preview img");
    await img.scrollIntoViewIfNeeded();
    const rect = await img.boundingBox();
    const [w, h] = await img.evaluate(el => [el.naturalWidth, el.naturalHeight]);
    const at = (x, y) => [rect.x + rect.width * x / w, rect.y + rect.height * y / h];
    const [l, t, r, b] = box;
    await page.mouse.move(...at(l, t));
    await page.mouse.down();
    await page.mouse.move(...at(r, b), { steps: 8 });
    await page.mouse.up();
    await settled();
  }
  async function fields() {
    return page.evaluate(() => {
      const value = name => document.querySelector(`[data-text="${name}"]`)?.value ?? "";
      return Object.fromEntries(["words", "family", "weight", "font-style", "size", "tracking", "curve", "spacing"].map(n => [n, value(n)]));
    });
  }
  async function capture(box, kind, file) {
    // Render the actual SVG subtree at source-pixel resolution in the same document.
    const valid = await page.evaluate(({ box, kind }) => {
      const [x, y, r, b] = box;
      const host = document.createElement("div");
      host.id = "bench-capture";
      Object.assign(host.style, { position: "fixed", top: "0", left: "0", zIndex: "2147483647", background: "white",
        width: (r-x)+"px", height: (b-y)+"px", overflow: "hidden" });
      if (kind === "source") {
        const canvas = document.createElement("canvas");
        canvas.width = r-x; canvas.height = b-y;
        const ctx = canvas.getContext("2d");
        ctx.fillStyle = "white"; ctx.fillRect(0, 0, r-x, b-y);
        ctx.drawImage(document.querySelector("#source-preview img"), x, y, r-x, b-y, 0, 0, r-x, b-y);
        host.append(canvas);
      } else {
        const original = kind === "draft" ? document.querySelector("#source-preview .text-overlay") :
          document.querySelector("#svg-preview > svg");
        if (!original) return false;
        let svg = original.cloneNode(true);
        if (kind === "draft") {
          const group = svg.querySelector("#plate-text-draft");
          if (!group) return false;
          group.style.opacity = "1";
          const text = group.querySelector("text");
          if (text) { text.setAttribute("fill", "black"); text.style.fill = "black"; }
          svg.replaceChildren(group);
          svg.removeAttribute("class");
          svg.removeAttribute("style");
        }
        if (kind === "selected") {
          if (!svg.querySelector("[data-text-selected]")) return false;
          for (const shape of svg.querySelectorAll("path,rect,circle,ellipse,polygon,polyline,line,text,image,use")) {
            if (shape.closest("defs")) continue;
            if (!shape.hasAttribute("data-text-selected")) shape.remove();
            else { shape.setAttribute("fill", "black"); shape.style.fill = "black"; shape.style.opacity = "1"; }
          }
        } else if (kind === "text") {
          const groups = [...svg.querySelectorAll("[data-plate-text]")];
          const last = groups.at(-1);
          if (!last) return false;
          // Replacement text can now remain inside its original layer.
          // Isolate the text group itself, including its baseline definitions.
          svg.replaceChildren(last);
          const text = last.querySelector("text");
          if (text) { text.setAttribute("fill", "black"); text.style.fill = "black"; }
        }
        svg.setAttribute("viewBox", `${x} ${y} ${r-x} ${b-y}`);
        svg.setAttribute("width", String(r-x)); svg.setAttribute("height", String(b-y));
        Object.assign(svg.style, { width: (r-x)+"px", height: (b-y)+"px", maxWidth: "none", maxHeight: "none", display: "block" });
        host.append(svg);
      }
      document.body.append(host);
      return true;
    }, { box, kind });
    if (!valid) return false;
    try { await page.locator("#bench-capture").screenshot({ path: file, animations: "disabled" }); }
    finally { await page.locator("#bench-capture").evaluate(el => el.remove()); }
    return true;
  }
  for (const item of cases) {
    const row = { case: item.id, reference: item.text, box: item.box, image: item.image,
      ...(variants ? { inputVariant: variants.condition } : {}) };
    results.push(row);
    try {
      if (currentImage !== item.image) {
        const inputFile = variants ? path.join(variantDir, variants.files[item.image]) : path.resolve(root, item.image);
        const timeout = Number(process.env.PLATE_REAL_LOAD_TIMEOUT ?? 300000);
        for (let attempt = 0; ; attempt++) {
          try {
            await page.goto(origin);
            await page.waitForFunction(() => Boolean(window.__plateApp), null, { timeout });
            await page.locator("#file-input").setInputFiles(inputFile);
            await page.locator("#text-editor").waitFor({ timeout });
            await page.locator("#text-editor > details > summary").click();
            if (portableFamilies) await page.locator("[data-open-fonts-only]").check();
            break;
          } catch (error) {
            console.error("Image initialization failed:", String(error),
              "Worker errors:", await page.evaluate(() => window.__plateWorkerErrors).catch(() => []),
              "Messages:", await page.locator("#messages").innerText().catch(() => ""),
              "Preview:", await page.locator("#preview-status").innerText().catch(() => ""));
            if (attempt >= 1) throw error;
          }
        }
        currentImage = item.image;
      }
      await select(item.box);
      row.initial = await fields();
      row.initialStatus = await status();
      const evaluation = item.evaluation ?? item.box;
      row.evaluation = evaluation;
      row.selectedCaptured = await capture(evaluation, "selected", path.join(output, item.id + "-selected.png"));
      await capture(evaluation, "source", path.join(output, item.id + "-source.png"));
      if (!row.initial.words && process.env.PLATE_REAL_MANUAL_FALLBACK) {
        await input("words").fill(item.text);
        row.manualFallback = true;
      }
      if (row.initial.words || row.manualFallback) {
        await input("suggest").click();
        await settled();
        row.suggested = await fields();
        row.suggestionStatus = await status();
        row.suggestions = await page.locator("[data-font-results] button").allTextContents();
        if (process.env.PLATE_COMPARE_CANDIDATES) {
          const buttons = page.locator("[data-font-results] button");
          row.candidateComparisons = [];
          const count = await buttons.count();
          for (let i = 0; i < count; i++) {
            await buttons.nth(i).click();
            const fit = await fields();
            const filename = item.id + "-candidate-" + i + ".png";
            const captured = await capture(item.evaluation ?? item.box, "draft", path.join(output, filename));
            row.candidateComparisons.push({ rank: i + 1, fit, filename, captured });
          }
          // Return to the first suggestion before continuing the workflow.
          if (count) await buttons.first().click();
        }
        if (process.env.PLATE_COMPARE_MORE) {
          const more = page.locator("[data-compare-more-fonts]");
          if (await more.isVisible()) {
            const before = await fields();
            await more.click();
            await settled();
            row.extended = await fields();
            if (JSON.stringify(before) !== JSON.stringify(row.extended)) throw new Error("Expanded search changed the current fit");
            row.extendedStatus = await status();
            row.extendedSuggestions = await page.locator("[data-font-results] button").allTextContents();
          }
        }
        if (process.env.PLATE_TRIAL_FONT) {
          const family = process.env.PLATE_TRIAL_FONT;
          if (process.env.PLATE_TRIAL_WEIGHT) await input("weight").selectOption(process.env.PLATE_TRIAL_WEIGHT);
          await input("family").fill(family);
          await input("family").press("Tab");
          await page.waitForFunction(name => document.querySelector("[data-text-status]")?.textContent.includes("Fitted " + name + "."),
            family, { timeout: 60000 });
          row.trial = await fields();
        }
        if (row.initial.words !== item.text) {
          await input("words").fill(item.text);
          await input("fit").click();
          await input("suggest").click();
          await settled();
        }
        row.corrected = await fields();
        row.correctedStatus = await status();
        if (portableFamilies && !portableFamilies.has(row.corrected.family)) {
          throw new Error(`Portable fitting selected a non-Google family: ${row.corrected.family}`);
        }
        if (process.env.PLATE_REAL_SELECT_ALL && item.id.startsWith("commons-")) {
          // These reviewed inputs contain a wordmark alone. The UI still
          // requires an explicit selection before applying the replacement.
          await input("select-all-outlines").click();
          row.explicitWholeWordmarkSelection = true;
        }
        row.selectionDiagnostics = await page.locator("#svg-preview > svg").evaluate(root => {
          const paint = [...root.querySelectorAll("path,rect,circle,ellipse,polygon,polyline,line,text,image,use")]
            .filter(n => !n.closest("defs,clipPath,mask,pattern,symbol"));
          const chosen = paint.filter(n => n.hasAttribute("data-text-selected"));
          const first = paint.indexOf(chosen[0]), last = paint.indexOf(chosen.at(-1));
          const whites = paint.filter(n => getComputedStyle(n).fill === "rgb(255, 255, 255)").map(n => {
            const b = n.getBBox();
            const enclosing = chosen.filter(letter => {
              const a = letter.getBBox();
              return b.x > a.x && b.y > a.y && b.x + b.width < a.x + a.width && b.y + b.height < a.y + a.height;
            }).map(letter => letter.id);
            return { id: n.id, box: [b.x, b.y, b.width, b.height], enclosing };
          });
          return { selected: chosen.map(n => n.id), whites, viewBox: root.getAttribute("viewBox"), between: first < 0 ? [] :
            paint.slice(first, last + 1).filter(n => !chosen.includes(n)).map(n => ({ id: n.id, fill: getComputedStyle(n).fill })),
            ancestors: chosen.map(n => {
              const attrs = [];
              for (let p = n.parentElement; p && p !== root; p = p.parentElement)
                attrs.push([...p.attributes].map(a => a.name).join(","));
              return attrs;
            }) };
        });
        if (await input("apply").isEnabled()) {
          await input("apply").click();
          row.applyStatus = await status();
          row.applied = await page.locator("#svg-preview [data-plate-text]").evaluateAll(
            (nodes, text) => nodes.some(node => node.textContent === text), item.text);
          if (!row.applied) row.error = "Replacement refused: " + row.applyStatus;
          row.rendered = await capture(evaluation, "text", path.join(output, item.id + "-text.png"));
          await capture(evaluation, "result", path.join(output, item.id + "-result.png"));
          const saving = page.waitForEvent("download", { timeout: 30000 });
          await page.locator("#download-button").click();
          const download = await saving;
          await download.saveAs(path.join(output, item.id + ".svg"));
          row.downloaded = true;
          const svg = await fs.readFile(path.join(output, item.id + ".svg"), "utf8");
          row.liveTextRuns = await page.evaluate(source => {
            const doc = new DOMParser().parseFromString(source, "image/svg+xml");
            if (doc.querySelector("parsererror")) throw new Error("Downloaded SVG is invalid");
            return [...doc.querySelectorAll("text")].map(node => node.textContent ?? "");
          }, svg);
          const prior = appliedByImage.get(item.image) ?? [];
          row.preservedPriorRuns = prior.every(text => row.liveTextRuns.includes(text));
          if (!row.preservedPriorRuns || !row.liveTextRuns.includes(item.text)) {
            throw new Error("Downloaded SVG lost a current or previously applied text run");
          }
          appliedByImage.set(item.image, [...prior, item.text]);
        } else row.error = "Keep this line was disabled";
      } else row.error = "No OCR text";
    } catch (error) { row.error = String(error); }
    await fs.writeFile(path.join(output, "results.json"), JSON.stringify({ cases: results, servedFonts: Object.fromEntries(served) }, null, 2));
    console.log(item.id, row.error ?? `${row.initial?.words} → ${row.corrected?.family}`);
  }
  if (process.env.PLATE_REQUIRE_COMBINED) {
    if (results.some(row => !row.applied || !row.downloaded || !row.preservedPriorRuns || row.error) ||
      ![...appliedByImage.values()].some(runs => runs.length >= 2)) {
      throw new Error("Combined export did not preserve every requested text run");
    }
  }
  await context.close();
} finally {
  if (browser) await browser.close();
  await new Promise(resolve => server.close(resolve));
}
