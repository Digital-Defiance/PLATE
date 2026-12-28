import assert from "node:assert/strict";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { chromium } from "playwright";

const bundle = await build({ stdin: { contents: `
  export { replaceOutlines, matchesLetterColour, matchesCanvasColour, transformedEllipseBounds } from "./src/svg-text-replacement.ts";
  export { textGroup, fieldsFromFit } from "./src/text-editor.ts";
`, resolveDir: process.cwd() }, bundle: true, write: false, format: "iife", globalName: "PlateReplacement",
  logLevel: "error" });
const fixture = await readFile(fileURLToPath(new URL("../../samples/challenges/nested_editable_type.svg", import.meta.url)), "utf8");
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await page.setContent("<body></body>");
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  const ellipse = await page.evaluate(() => {
    const c = Math.SQRT1_2;
    return PlateReplacement.transformedEllipseBounds({ x: -2, y: -1, width: 4, height: 2 },
      { a: c, b: c, c: -c, d: c, e: 10, f: 20 });
  });
  assert.ok(Math.abs(ellipse.width - 2 * Math.sqrt(2.5)) < 1e-9);
  assert.ok(Math.abs(ellipse.height - ellipse.width) < 1e-9);
  assert.ok(Math.abs(ellipse.x + ellipse.width / 2 - 10) < 1e-9);
  assert.ok(Math.abs(ellipse.y + ellipse.height / 2 - 20) < 1e-9);
  assert.equal(await page.evaluate(() => PlateReplacement.matchesCanvasColour("rgb(12, 40, 44)", [0, 41, 45])), true);
  assert.equal(await page.evaluate(() => PlateReplacement.matchesCanvasColour("rgb(120, 203, 237)", [0, 41, 45])), false);
  const result = await page.evaluate(async fixture => {
    const parse = s => new DOMParser().parseFromString(s, "image/svg+xml");
    const serialize = d => new XMLSerializer().serializeToString(d);
    const fields = { words: "A B", family: "Roboto Flex", weight: "437", "font-style": "italic",
      size: "40", tracking: "1.25", x: "65", baseline: "80", curve: "0", arc: "",
      colour: "#182b42", spacing: "0, 1.2, -0.4", wordSpacing: 3.25, variations: '"wght" 437, "wdth" 92' };
    const doc = parse(fixture);
    const fitted = PlateReplacement.fieldsFromFit("A B", "#182b42", {
      family: "Roboto Flex", weight: "437", style: "italic", size: 40, tracking: 1.25,
      x: 65, baseline: 80, curve: 0, offsets: [0, 1.2, -0.4], wordSpacing: 3.25, stretch: 92, score: .9
    }, '"wght" 437, "wdth" 92');
    const fittedText = PlateReplacement.textGroup(doc, "fitted", fitted).querySelector("text");
    const fitPreserved = fittedText.getAttribute("word-spacing") === "3.25" &&
      fittedText.getAttribute("font-weight") === "437" && fittedText.getAttribute("font-stretch") === "92%" &&
      fittedText.getAttribute("style").includes('"wdth" 92') && fittedText.querySelector("tspan").hasAttribute("dx");
    const curved = PlateReplacement.textGroup(doc, "curved", { ...fitted, curve: "100", arc: "100,80,0,-1" });
    const curvePath = curved.querySelector("textPath");
    const curvePreserved = curvePath?.textContent === "A B" &&
      curved.querySelector("path")?.getAttribute("d")?.includes(" A ") &&
      curvePath.querySelector("tspan")?.hasAttribute("dx");
    const group = PlateReplacement.textGroup(doc, "live", fields);
    group.setAttribute("data-plate-text", "");
    const ok = PlateReplacement.replaceOutlines(doc, group, new Set(["letter-a", "letter-b"]));
    const text = doc.querySelector("text");
    const details = { family: text?.getAttribute("font-family"), weight: text?.getAttribute("font-weight"),
      style: text?.getAttribute("style"), spacing: text?.getAttribute("word-spacing"),
      dx: text?.querySelector("tspan")?.getAttribute("dx"), parent: group.parentElement?.id,
      order: Array.from(doc.getElementById("composition").children, n => n.id) };
    async function artPixels(d) {
      const copy = parse(serialize(d));
      copy.querySelectorAll("#letter-a,#letter-b,[data-plate-text]").forEach(n => n.remove());
      const image = new Image();
      image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(serialize(copy));
      await image.decode();
      const canvas = document.createElement("canvas"); canvas.width = 240; canvas.height = 120;
      const ctx = canvas.getContext("2d"); ctx.drawImage(image, 0, 0);
      return Array.from(ctx.getImageData(0, 0, 240, 120).data);
    }
    const before = await artPixels(parse(fixture)), after = await artPixels(doc);
    const unsafe = parse(fixture);
    unsafe.getElementById("letter-a").after(unsafe.getElementById("foreground"));
    const unsafeBefore = serialize(unsafe);
    const rejected = !PlateReplacement.replaceOutlines(unsafe, PlateReplacement.textGroup(unsafe, "other", fields),
      new Set(["letter-a", "letter-b"]));
    const transformed = parse(fixture);
    transformed.getElementById("lettering").setAttribute("transform", "translate(10)");
    const transformRejected = !PlateReplacement.replaceOutlines(transformed,
      PlateReplacement.textGroup(transformed, "other", fields), new Set(["letter-a", "letter-b"]));
    const leaf = parse(fixture);
    leaf.getElementById("letter-a").setAttribute("transform", "translate(2 0)");
    const leafAccepted = PlateReplacement.replaceOutlines(leaf, PlateReplacement.textGroup(leaf, "leaf", fields),
      new Set(["letter-a", "letter-b"]));
    const distant = parse(fixture);
    distant.getElementById("letter-a").after(distant.getElementById("foreground"));
    const bounds = new Map([["letter-a", { x: 65, y: 35, width: 34, height: 45 }],
      ["letter-b", { x: 106, y: 35, width: 21, height: 45 }],
      ["foreground", { x: 180, y: 90, width: 30, height: 10 }]]);
    const disjoint = PlateReplacement.replaceOutlines(distant, PlateReplacement.textGroup(distant, "other", fields),
      new Set(["letter-a", "letter-b"]), bounds, { x: 65, y: 35, width: 62, height: 45 });
    const overlap = parse(fixture);
    overlap.getElementById("letter-a").after(overlap.getElementById("foreground"));
    bounds.set("foreground", { x: 116, y: 73, width: 50, height: 14 });
    const orderedGroup = PlateReplacement.textGroup(overlap, "other", fields);
    const ordered = PlateReplacement.replaceOutlines(overlap, orderedGroup,
      new Set(["letter-a", "letter-b"]), bounds, { x: 65, y: 35, width: 62, height: 45 }, new Set(["foreground"]));
    const orderedAfterArt = !!(overlap.getElementById("foreground").compareDocumentPosition(orderedGroup) & Node.DOCUMENT_POSITION_FOLLOWING);
    const conflict = parse(fixture);
    conflict.getElementById("letter-a").after(conflict.getElementById("foreground"));
    bounds.set("foreground", { x: 90, y: 73, width: 36, height: 14 });
    const overlapRejected = !PlateReplacement.replaceOutlines(conflict, PlateReplacement.textGroup(conflict, "conflict", fields),
      new Set(["letter-a", "letter-b"]), bounds, { x: 65, y: 35, width: 62, height: 45 });
    const white = parse(fixture);
    const backdrop = white.getElementById("foreground");
    white.getElementById("letter-a").after(backdrop);
    backdrop.setAttribute("fill", "white");
    const whiteGroup = PlateReplacement.textGroup(white, "white-live", fields);
    const whiteAccepted = PlateReplacement.replaceOutlines(white, whiteGroup, new Set(["letter-a", "letter-b"]),
      bounds, { x: 65, y: 35, width: 62, height: 45 }, new Set(["foreground"]));
    const whiteBelowText = backdrop.compareDocumentPosition(whiteGroup) & Node.DOCUMENT_POSITION_FOLLOWING;
    const trailing = parse(fixture);
    const trailingGroup = PlateReplacement.textGroup(trailing, "trailing-live", fields);
    const trailingAccepted = PlateReplacement.replaceOutlines(trailing, trailingGroup, new Set(["letter-a", "letter-b"]),
      bounds, { x: 65, y: 35, width: 62, height: 45 }, new Set(["foreground"]));
    const trailingBelowText = !!(trailing.getElementById("foreground").compareDocumentPosition(trailingGroup) & Node.DOCUMENT_POSITION_FOLLOWING);
    const blocked = parse(fixture);
    const mask = blocked.createElementNS("http://www.w3.org/2000/svg", "rect");
    mask.id = "mask-after-art";
    blocked.getElementById("foreground").after(mask);
    const blockedBounds = new Map(bounds);
    blockedBounds.set("foreground", { x: 90, y: 73, width: 36, height: 14 });
    blockedBounds.set("mask-after-art", { x: 65, y: 35, width: 62, height: 45 });
    const trailingConflict = !PlateReplacement.replaceOutlines(blocked, PlateReplacement.textGroup(blocked, "blocked", fields),
      new Set(["letter-a", "letter-b"]), blockedBounds, { x: 65, y: 35, width: 62, height: 45 }, new Set(["mask-after-art"]));
    const colours = PlateReplacement.matchesLetterColour("rgb(24, 43, 66)", "#182b42") &&
      !PlateReplacement.matchesLetterColour("rgb(38, 143, 158)", "#182b42") &&
      !PlateReplacement.matchesLetterColour("url(#gradient)", "#182b42");
    return { ok, details, colours, fitPreserved, curvePreserved, identical: before.every((v, i) => v === after[i]), rejected,
      unchanged: unsafeBefore === serialize(unsafe), transformRejected, leafAccepted, disjoint, ordered, orderedAfterArt, overlapRejected,
      whiteAccepted, whiteBelowText, trailingAccepted, trailingBelowText, trailingConflict };
  }, fixture);
  assert.equal(result.ok, true);
  assert.deepEqual(result.details, { family: "Roboto Flex", weight: "437", style: 'font-variation-settings: "wght" 437, "wdth" 92;',
    spacing: "3.25", dx: "0  1.2  -0.4", parent: "lettering", order: ["disc", "lettering", "foreground"] });
  assert.ok(result.identical && result.rejected && result.unchanged && result.transformRejected && result.colours);
  assert.ok(result.disjoint && result.ordered && result.orderedAfterArt && result.overlapRejected);
  assert.ok(result.whiteAccepted && result.whiteBelowText);
  assert.ok(result.trailingAccepted && result.trailingBelowText && result.trailingConflict);
  assert.ok(result.leafAccepted);
  assert.ok(result.fitPreserved);
  assert.ok(result.curvePreserved);
  if (process.env.PLATE_TEXT_FIXTURE_OUTPUT) {
    const dir = process.env.PLATE_TEXT_FIXTURE_OUTPUT;
    await mkdir(dir, { recursive: false });
    for (const curve of [false, true]) {
      const svg = await page.evaluate(({ fixture, curve }) => {
        const doc = new DOMParser().parseFromString(fixture, "image/svg+xml");
        const fields = { words: "A B", family: "Arial", weight: "400", "font-style": "normal",
          size: "40", tracking: "1.25", x: "65", baseline: "80", curve: curve ? "100" : "0", arc: "100,80,0,-1",
          colour: "#182b42", spacing: "", wordSpacing: 3.25 };
        const group = PlateReplacement.textGroup(doc, "live", fields);
        PlateReplacement.replaceOutlines(doc, group, new Set(["letter-a", "letter-b"]));
        return new XMLSerializer().serializeToString(doc);
      }, { fixture, curve });
      await writeFile(`${dir}/${curve ? "curved" : "straight"}.svg`, svg);
    }
  }
  console.log("Nested artwork, paint order, fitted typography and unsafe-selection rejection verified.");
} finally { await browser.close(); }
