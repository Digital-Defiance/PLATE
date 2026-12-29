import assert from "node:assert/strict";
import test from "node:test";

import { buildZip, crc32, utf8Bytes } from "../src/zip.js";
import { toCompactWebSvg, toComponentName, toReactJsx } from "../src/svg-export-modes.js";
import { buildHeadSnippet, buildWebManifest, createIconPackZip, iconPackFilename } from "../src/icon-pack.js";
import { countSvgDrawables, describeVectorSummary, formatByteSize } from "../src/vector-summary.js";
import {
  applySvgColorMap,
  buildDarkModeColorMap,
  extractSvgPalette,
  formatCssVariables,
  normalizeHex,
  replaceSvgColor,
} from "../src/palette-bar.js";

const SAMPLE_LAYERED_SVG = [
  `<?xml version="1.0" encoding="utf-8"?>`,
  `<!-- PLATE fonts: Inter -->`,
  `<svg xmlns="http://www.w3.org/2000/svg" xmlns:i="http://ns.adobe.com/AdobeIllustrator/10.0/" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" viewBox="0 0 120 80">`,
  `  <g id="layer-bg" i:layer="yes" inkscape:groupmode="layer" inkscape:label="Background" data-name="Background">`,
  `    <rect id="s0" data-name="Card" x="0" y="0" width="120" height="80" rx="8" fill="#ffffff"/>`,
  `  </g>`,
  `  <g id="layer-fg" i:layer="yes" inkscape:groupmode="layer" inkscape:label="Artwork" data-name="Artwork">`,
  `    <circle id="s1" data-name="Dot" cx="30" cy="40" r="16" fill="#0d6efd" stroke="#111827" stroke-width="2"/>`,
  `    <path id="s2" data-name="Curve" d="M 55 24 C 70 14 90 14 105 24 L 105 56 Z" fill="#0d6efd" fill-rule="evenodd"/>`,
  `    <g id="plate-live-text-1" data-plate-text="" data-name="HELLO" inkscape:label="HELLO">`,
  `      <text x="58" y="46" fill="#111827" font-family="Inter" font-size="14" font-weight="600" style="font-variation-settings: 'wght' 600;">HELLO</text>`,
  `    </g>`,
  `  </g>`,
  `</svg>`,
].join("\n");

interface FakeNode {
  attrs: Map<string, string>;
  getAttribute(name: string): string | null;
  setAttribute(name: string, value: string): void;
  querySelectorAll?(sel: string): FakeNode[];
}

function makeFakeEl(initial: Record<string, string>, children: FakeNode[] = []): FakeNode {
  const attrs = new Map(Object.entries(initial));
  return {
    attrs,
    getAttribute: (name) => attrs.get(name) ?? null,
    setAttribute: (name, value) => { attrs.set(name, value); },
    querySelectorAll: () => children,
  };
}

test("crc32 and buildZip write a valid PKZIP STORE archive with recoverable files", () => {
  assert.equal(crc32(utf8Bytes("123456789")), 0xcbf43926);

  const archive = buildZip([
    { name: "hello.txt", data: utf8Bytes("Hello PLATE!") },
    { name: "nested/icon.bin", data: new Uint8Array([0x89, 0x50, 0x4e, 0x47]) },
  ]);

  const view = new DataView(archive.buffer, archive.byteOffset, archive.byteLength);
  assert.equal(view.getUint32(0, true), 0x04034b50);
  const eocdOffset = archive.length - 22;
  assert.equal(view.getUint32(eocdOffset, true), 0x06054b50);
  assert.equal(view.getUint16(eocdOffset + 8, true), 2);
  assert.equal(view.getUint16(eocdOffset + 10, true), 2);

  const text = new TextDecoder().decode(archive);
  assert.ok(text.includes("hello.txt"));
  assert.ok(text.includes("Hello PLATE!"));
  assert.ok(text.includes("nested/icon.bin"));

  assert.throws(() => buildZip([{ name: "", data: new Uint8Array(0) }]), /non-empty|empty/i);
});

test("toCompactWebSvg strips XML preamble, comments, and Illustrator/Inkscape layer metadata", () => {
  const compact = toCompactWebSvg(SAMPLE_LAYERED_SVG);
  assert.ok(!compact.includes("<?xml"));
  assert.ok(!compact.includes("<!--"));
  assert.ok(!compact.includes("xmlns:i="));
  assert.ok(!compact.includes("xmlns:inkscape="));
  assert.ok(!compact.includes("i:layer="));
  assert.ok(!compact.includes("inkscape:label="));
  assert.ok(!compact.includes("data-name="));
  assert.ok(compact.startsWith("<svg "));
  assert.ok(compact.includes(`viewBox="0 0 120 80"`));
  assert.ok(compact.includes("HELLO"));
});

test("toReactJsx and toComponentName emit valid TypeScript React SVG components", () => {
  assert.equal(toComponentName("research-force_logo.png"), "ResearchForceLogo");
  assert.equal(toComponentName("2x.svg"), "Svg2x");
  assert.equal(toComponentName(""), "PlateGraphic");

  const jsx = toReactJsx(SAMPLE_LAYERED_SVG, toComponentName("brand-badge.png"));
  assert.ok(jsx.includes("export function BrandBadge(props: React.SVGProps<SVGSVGElement>)"));
  assert.ok(jsx.includes("{...props}"));
  assert.ok(jsx.includes(`strokeWidth="2"`));
  assert.ok(jsx.includes(`fillRule="evenodd"`));
  assert.ok(jsx.includes(`fontFamily="Inter"`));
  assert.ok(jsx.includes(`style={{ fontVariationSettings: "'wght' 600" }}`));
  assert.ok(!jsx.includes("stroke-width="));
  assert.ok(!jsx.includes("inkscape:"));
});

test("createIconPackZip bundles favicon.svg, 4 square PNGs, site.webmanifest, and head-tags.html", async () => {
  assert.equal(iconPackFilename("research_logo.jpeg"), "research_logo-icons.zip");
  assert.equal(iconPackFilename(""), "plate-icons.zip");

  const calls: number[] = [];
  const fakePng = (size: number) => new Uint8Array([0x89, 0x50, 0x4e, 0x47, size & 0xff]);
  const pack = await createIconPackZip(
    SAMPLE_LAYERED_SVG,
    "my-app.png",
    { google: [], uploaded: null },
    async (_svg, size) => {
      calls.push(size);
      return fakePng(size);
    },
  );
  assert.equal(pack.filename, "my-app-icons.zip");
  assert.deepEqual(calls, [32, 180, 192, 512]);

  const view = new DataView(pack.zipBytes.buffer, pack.zipBytes.byteOffset, pack.zipBytes.byteLength);
  assert.equal(view.getUint32(0, true), 0x04034b50);
  const eocdOffset = pack.zipBytes.length - 22;
  assert.equal(view.getUint16(eocdOffset + 10, true), 7);

  const decoded = new TextDecoder().decode(pack.zipBytes);
  for (const entry of [
    "favicon.svg",
    "favicon-32x32.png",
    "apple-touch-icon.png",
    "icon-192.png",
    "icon-512.png",
    "site.webmanifest",
    "head-tags.html",
  ]) {
    assert.ok(decoded.includes(entry), `missing ${entry} in zip`);
  }
  assert.ok(buildWebManifest("my-app").includes(`"/icon-512.png"`));
  assert.ok(buildHeadSnippet("my-app").includes(`rel="apple-touch-icon"`));
});

test("describeVectorSummary produces plain-English labels and detailed hover tooltips", () => {
  assert.equal(formatByteSize(512), "512 B");
  assert.equal(formatByteSize(2560), "2.5 KB");

  const counts = countSvgDrawables(SAMPLE_LAYERED_SVG);
  assert.equal(counts.shapes, 3);
  assert.equal(counts.liveText, 1);

  const summary = describeVectorSummary(SAMPLE_LAYERED_SVG, {
    shapes: 3,
    anchors: 5,
    primitives: 2,
    paths: 1,
  });
  assert.match(summary.label, /^3 editable shapes · 1 live text line · Simple shapes · /);
  assert.match(summary.tooltip, /2 true geometric primitives/);
  assert.match(summary.tooltip, /5 curve points/);
});

test("palette-bar extracts solid hex swatches, replaces colors, generates dark-mode variants, and formats CSS tokens", () => {
  assert.equal(normalizeHex("#abc"), "#aabbcc");
  assert.equal(normalizeHex("#0D6EFD"), "#0d6efd");
  assert.equal(normalizeHex("url(#grad-1)"), null);
  assert.equal(normalizeHex("none"), null);

  const card = makeFakeEl({ fill: "#ffffff" });
  const dot = makeFakeEl({ fill: "#0d6efd", stroke: "#111827" });
  const curve = makeFakeEl({ fill: "#0D6EFD" });
  const text = makeFakeEl({ fill: "#111827" });
  const stop = makeFakeEl({ "stop-color": "#0d6efd" });
  const root = makeFakeEl({}, [card, dot, curve, text, stop]) as unknown as Element;

  const swatches = extractSvgPalette(root);
  assert.deepEqual(
    swatches.map(s => [s.hex, s.count]),
    [
      ["#0d6efd", 3],
      ["#111827", 2],
      ["#ffffff", 1],
    ],
  );

  const replaced = replaceSvgColor(root, "#0d6efd", "#e11d48");
  assert.equal(replaced, 3);
  assert.equal(dot.getAttribute("fill"), "#e11d48");
  assert.equal(stop.getAttribute("stop-color"), "#e11d48");

  const updatedPalette = extractSvgPalette(root);
  const darkMap = buildDarkModeColorMap(updatedPalette);
  const mappedBg = darkMap.get("#ffffff")!;
  const mappedInk = darkMap.get("#111827")!;
  assert.ok(mappedBg && mappedBg !== "#ffffff");
  assert.ok(mappedInk && mappedInk !== "#111827");

  applySvgColorMap(root, darkMap);
  assert.equal(card.getAttribute("fill"), mappedBg);
  assert.equal(text.getAttribute("fill"), mappedInk);

  const css = formatCssVariables(swatches);
  assert.ok(css.startsWith(":root {"));
  assert.ok(css.includes("--brand-1: #0d6efd;"));
  assert.ok(css.includes("--brand-2: #111827;"));
});
