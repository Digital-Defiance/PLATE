import { substituteFace, type CatalogFamily, type SubstituteFace } from "./substitution-faces.js";
import { loadBundledStaticOflIndex, rankStaticOflFonts, type StaticOflIndex } from "./static-ofl-space.js";
import { decodeQueryVector } from "./variable-space.js";

interface Choice {
  family: string; style: string; original_iou: number; rewrite_iou: number;
  cases: number; sample: string; rewrite: string;
}
interface Source { id: string; family: string; style: string; choices: Choice[] }
interface Index { version: string; rows: Source[] }

interface OptionEntry {
  value: string;
  label: string;
  search: string;
  fontName: string;
}

const el = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const source = el<HTMLSelectElement>("source");
const searchEl = document.getElementById("search") as HTMLInputElement | null;
const sampleEl = document.getElementById("sample") as HTMLInputElement | null;
const cards = el<HTMLElement>("cards");
const status = el<HTMLElement>("status");
const original = el<HTMLButtonElement>("original");
const rewrite = el<HTMLButtonElement>("rewrite");

let rows: Source[] = [];
let staticIndex: StaticOflIndex | null = null;
let catalog: CatalogFamily[] = [];
let allOptions: OptionEntry[] = [];
let cropVec: Float32Array | null = null;
let rawVecParam = "";
let rawRequestedFont = "";
let changed = false;

function ensureStaticStylesheet(family: string, weight: string, style: "normal" | "italic"): void {
  const id = `sf-${family.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${weight}-${style}`;
  if (document.getElementById(id)) return;
  const enc = encodeURIComponent(family).replace(/%20/g, "+");
  const spec = style === "italic" ? `:ital,wght@1,${weight}` : `:wght@${weight}`;
  const link = document.createElement("link");
  link.id = id;
  link.rel = "stylesheet";
  link.href = `https://fonts.googleapis.com/css2?family=${enc}${spec}&display=swap`;
  document.head.append(link);
}

function useFace(face: SubstituteFace) {
  const params = new URLSearchParams(location.search);
  if (params.get("from") === "editor" && window.opener && !window.opener.closed) {
    window.opener.postMessage({ type: "plate:substitute", ...face }, location.origin);
    status.textContent = "Sent " + face.family + " to the PLATE editor. You can return to its tab.";
  } else {
    const query = new URLSearchParams({ substitute: face.family, weight: face.weight, style: face.style });
    location.href = "./?" + query.toString();
  }
}

function syncVarLink(fontName: string) {
  const varLink = document.querySelector<HTMLAnchorElement>('a[href^="./variable-finder.html"]');
  if (!varLink) return;
  const next = new URLSearchParams();
  if (fontName) next.set("font", fontName);
  if (new URLSearchParams(location.search).get("from") === "editor") next.set("from", "editor");
  if (sampleEl?.value.trim()) next.set("sample", sampleEl.value.trim());
  if (rawVecParam) next.set("vec", rawVecParam);
  varLink.href = next.size ? "./variable-finder.html?" + next.toString() : "./variable-finder.html";
}

function renderBenchmarkRow(row: Source) {
  original.hidden = false;
  rewrite.hidden = false;
  original.setAttribute("aria-pressed", String(!changed));
  rewrite.setAttribute("aria-pressed", String(changed));
  status.textContent = row.family + " · " + row.style + " — " + row.choices.length + " measured alternatives";
  syncVarLink(row.family);
  row.choices.forEach((choice, slot) => {
    const card = document.createElement("article");
    card.className = "card";
    const title = document.createElement("h2");
    title.textContent = choice.family + " · " + choice.style;
    const labels = document.createElement("div");
    labels.className = "labels";
    for (const label of ["Original", "Substitute"]) {
      const span = document.createElement("span"); span.textContent = label; labels.append(span);
    }
    const preview = document.createElement("div");
    preview.className = "preview";
    preview.style.backgroundImage = "url('./fonts/substitutions/previews/" + row.id + ".webp')";
    preview.style.backgroundPosition = "0 " + ((slot * 2 + Number(changed)) / 7 * 100) + "%";
    const sample = document.createElement("p");
    sample.className = "muted";
    sample.textContent = changed ? choice.rewrite : choice.sample;
    preview.setAttribute("role", "img");
    preview.setAttribute("aria-label", "Original and substitute comparison for " + sample.textContent);
    const scores = document.createElement("p");
    scores.className = "scores";
    scores.textContent = "Original text IoU " + choice.original_iou.toFixed(2) +
      " · Changed text IoU " + choice.rewrite_iou.toFixed(2) + " · " + choice.cases + " cases";
    const button = document.createElement("button");
    button.type = "button"; button.className = "primary"; button.textContent = "Use in PLATE";
    const face = substituteFace(choice.family, choice.style, catalog);
    button.disabled = !face;
    button.addEventListener("click", () => { if (face) useFace(face); });
    card.append(title, labels, preview, sample, scores, button);
    cards.append(card);
  });
}

function renderStaticMatches(queryVec: ArrayLike<number>, label: string, fontName: string) {
  if (!staticIndex) return;
  original.hidden = true;
  rewrite.hidden = true;
  const hits = rankStaticOflFonts(queryVec, staticIndex, { top: 12, layoutWeight: 0.45 });
  const text = sampleEl?.value.trim() || "Handgloves 012345";
  status.textContent = `${label} — ${hits.length} closest static free Google Fonts OFL (${staticIndex.meta.family_count.toLocaleString("en-US")} families indexed)`;
  syncVarLink(fontName);
  for (const h of hits) {
    ensureStaticStylesheet(h.family, h.weight, h.style);
    const card = document.createElement("article");
    card.className = "card static-card";
    const title = document.createElement("h2");
    title.textContent = `${h.family} · ${h.weight}${h.style === "italic" ? "i" : ""}`;
    const preview = document.createElement("div");
    preview.className = "live";
    preview.style.fontFamily = `"${h.family}", sans-serif`;
    preview.style.fontWeight = h.weight;
    preview.style.fontStyle = h.style;
    preview.textContent = text;
    const scores = document.createElement("p");
    scores.className = "scores";
    scores.textContent = `${h.category || "OFL"} · d=${h.distance.toFixed(3)} (L=${h.layoutDist.toFixed(2)}, S=${h.styleDist.toFixed(2)})`;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "primary";
    button.textContent = "Use in PLATE";
    button.addEventListener("click", () => useFace({ family: h.family, weight: h.weight, style: h.style }));
    card.append(title, preview, scores, button);
    cards.append(card);
  }
}

function render() {
  cards.replaceChildren();
  const val = source.value;
  const idx = source.selectedIndex;
  el<HTMLButtonElement>("prev").disabled = idx <= 0;
  el<HTMLButtonElement>("next").disabled = idx < 0 || idx >= source.options.length - 1;
  if (val === "crop" && cropVec) {
    const label = rawRequestedFont ? `Measured lettering (near ${rawRequestedFont})` : "Measured lettering from editor";
    renderStaticMatches(cropVec, label, rawRequestedFont);
    return;
  }
  if (val.startsWith("static:") && staticIndex) {
    const sRow = Number(val.slice("static:".length));
    const style = staticIndex.meta.styles[sRow];
    if (!style) return;
    const fam = staticIndex.meta.families[style[0]] ?? "";
    const cat = staticIndex.meta.categories[style[0]] ?? "";
    const q = staticIndex.vectors.slice(sRow * staticIndex.meta.dim, (sRow + 1) * staticIndex.meta.dim);
    renderStaticMatches(q, `${fam}${cat ? ` (${cat})` : ""} · ${style[1]}${style[2] ? "i" : ""}`, fam);
    return;
  }
  const row = rows[Number(val)];
  if (!row) return;
  renderBenchmarkRow(row);
}

function populateOptions(preferredValue?: string) {
  const q = searchEl?.value.trim().toLowerCase() ?? "";
  const prev = preferredValue ?? source.value;
  source.replaceChildren();
  const filtered = q ? allOptions.filter(o => o.search.includes(q)) : allOptions;
  for (const o of filtered) {
    const opt = document.createElement("option");
    opt.value = o.value;
    opt.textContent = o.label;
    source.append(opt);
  }
  if (prev && filtered.some(o => o.value === prev)) {
    source.value = prev;
  } else if (filtered.length) {
    source.selectedIndex = 0;
  }
}

function stepOption(delta: number) {
  const next = source.selectedIndex + delta;
  if (next >= 0 && next < source.options.length) {
    source.selectedIndex = next;
    render();
  }
}

source.addEventListener("change", render);
searchEl?.addEventListener("input", () => { populateOptions(); render(); });
sampleEl?.addEventListener("input", () => { if (!source.value.match(/^\d+$/)) render(); });
el("prev").addEventListener("click", () => stepOption(-1));
el("next").addEventListener("click", () => stepOption(1));
original.addEventListener("click", () => { changed = false; render(); });
rewrite.addEventListener("click", () => { changed = true; render(); });

async function init() {
  try {
    const [indexResponse, catalogResponse, sIdx] = await Promise.all([
      fetch(new URL("./fonts/substitutions/index.json", import.meta.url)),
      fetch(new URL("./fonts/google-catalog.json", import.meta.url)),
      loadBundledStaticOflIndex(location.href),
    ]);
    if (!indexResponse.ok || !catalogResponse.ok) throw new Error("Benchmark unavailable");
    const index = await indexResponse.json() as Index;
    catalog = await catalogResponse.json() as CatalogFamily[];
    staticIndex = sIdx;
    rows = index.rows;
    if (!rows.length) throw new Error("No benchmark entries");

    const params = new URLSearchParams(location.search);
    rawRequestedFont = params.get("font")?.trim() ?? "";
    const fontLower = rawRequestedFont.toLowerCase();
    const requestedSample = params.get("sample")?.trim() ?? "";
    if (requestedSample && sampleEl) sampleEl.value = requestedSample;
    rawVecParam = params.get("vec")?.trim() ?? "";
    cropVec = rawVecParam && staticIndex ? decodeQueryVector(rawVecParam, staticIndex.meta.dim) : null;

    allOptions = [];
    if (cropVec) {
      const label = rawRequestedFont
        ? `Measured lettering (near ${rawRequestedFont})`
        : "Measured lettering from editor";
      allOptions.push({ value: "crop", label, search: label.toLowerCase(), fontName: rawRequestedFont });
    }
    const benchmarkFamilies = new Set<string>();
    rows.forEach((row, i) => {
      benchmarkFamilies.add(row.family.toLowerCase());
      allOptions.push({
        value: String(i),
        label: `${row.family} · ${row.style} (measured)`,
        search: `${row.family} ${row.style} measured benchmark`.toLowerCase(),
        fontName: row.family,
      });
    });
    if (staticIndex) {
      const seenFam = new Set<number>();
      staticIndex.meta.styles.forEach(([famId, weight, isItal], styleRow) => {
        if (seenFam.has(famId)) return;
        seenFam.add(famId);
        const fam = staticIndex!.meta.families[famId] ?? "";
        if (!fam || benchmarkFamilies.has(fam.toLowerCase())) return;
        const cat = staticIndex!.meta.categories[famId] ?? "";
        allOptions.push({
          value: `static:${styleRow}`,
          label: `${fam}${cat ? ` (${cat})` : ""} · ${weight}${isItal ? "i" : ""} (OFL)`,
          search: `${fam} ${cat} static ofl`.toLowerCase(),
          fontName: fam,
        });
      });
    }

    let initialVal = allOptions[0]?.value ?? "0";
    const benchMatch = fontLower ? rows.findIndex(r => r.family.toLowerCase() === fontLower) : -1;
    const staticMatch = fontLower && staticIndex
      ? staticIndex.meta.styles.findIndex(([famId]) => (staticIndex!.meta.families[famId] ?? "").toLowerCase() === fontLower)
      : -1;
    if (cropVec) initialVal = "crop";
    else if (benchMatch >= 0) initialVal = String(benchMatch);
    else if (staticMatch >= 0) initialVal = `static:${staticMatch}`;

    populateOptions(initialVal);
    source.disabled = false;
    render();
    if (fontLower && !cropVec && benchMatch < 0 && staticMatch < 0) {
      status.textContent = `“${rawRequestedFont}” is not in the static OFL index — showing ${rows[0]!.family} instead. Use the search box or open from the PLATE editor to match by lettering shape.`;
    }
  } catch {
    status.textContent = "The font benchmark could not be loaded. Please reload the page.";
  }
}
void init();
