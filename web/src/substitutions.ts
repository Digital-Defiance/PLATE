import { substituteFace, type CatalogFamily, type SubstituteFace } from "./substitution-faces.js";
import { loadBundledStaticOflIndex, rankStaticOflFonts, type StaticOflIndex } from "./static-ofl-space.js";
import { decodeQueryVector } from "./variable-space.js";
import {
  buildFontLookupIndex,
  buildGoogleFontsSnippet,
  fontDownloadLink,
  rankSubstitutesForStyle,
  searchFontStyles,
  type FontIndexMeta,
  type FontSubstituteMatch,
  type LoadedFontLookupIndex,
} from "./font-lookup.js";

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
const suggestionsBox = document.getElementById("suggestions");
const sampleEl = document.getElementById("sample") as HTMLInputElement | null;
const freeOnlyEl = document.getElementById("free-only") as HTMLInputElement | null;
const dedupEl = document.getElementById("dedup-family") as HTMLInputElement | null;
const selectedBanner = document.getElementById("selected-banner");
const selectedNameEl = document.getElementById("selected-name");
const selectedMetaEl = document.getElementById("selected-meta");
const familyStylesHost = document.getElementById("family-styles");
const cards = el<HTMLElement>("cards");
const status = el<HTMLElement>("status");
const original = el<HTMLButtonElement>("original");
const rewrite = el<HTMLButtonElement>("rewrite");

let rows: Source[] = [];
let staticIndex: StaticOflIndex | null = null;
let lookupIndex: LoadedFontLookupIndex | null = null;
let catalog: CatalogFamily[] = [];
let allOptions: OptionEntry[] = [];
let cropVec: Float32Array | null = null;
let rawVecParam = "";
let rawRequestedFont = "";
let changed = false;
let activeLookupIdx = -1;
let activeSuggestionIdx = -1;

const loadedLinks = new Set<string>();
function ensureStaticStylesheet(family: string, weight: string, style: "normal" | "italic"): void {
  const key = `${family.toLowerCase()}|${weight}|${style}`;
  if (loadedLinks.has(key)) return;
  loadedLinks.add(key);
  const enc = encodeURIComponent(family).replace(/%20/g, "+");
  const spec = style === "italic" ? `:ital,wght@1,${weight}` : `:wght@${weight}`;
  const link = document.createElement("link");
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

function hideSuggestions() {
  if (suggestionsBox) suggestionsBox.hidden = true;
  activeSuggestionIdx = -1;
}

function appendBenchmarkCards(row: Source) {
  original.hidden = false;
  rewrite.hidden = false;
  original.setAttribute("aria-pressed", String(!changed));
  rewrite.setAttribute("aria-pressed", String(changed));
  row.choices.forEach((choice, slot) => {
    const card = document.createElement("article");
    card.className = "card benchmark-card";
    card.setAttribute("data-benchmark-family", choice.family);
    const head = document.createElement("div");
    head.className = "card-head";
    const title = document.createElement("strong");
    title.textContent = `${choice.family} · ${choice.style}`;
    const pill = document.createElement("span");
    pill.className = "pill free";
    pill.textContent = "Measured pair";
    head.append(title, pill);

    const labels = document.createElement("div");
    labels.className = "labels";
    for (const label of ["Original", "Substitute"]) {
      const span = document.createElement("span");
      span.textContent = label;
      labels.append(span);
    }
    const preview = document.createElement("div");
    preview.className = "preview";
    preview.style.backgroundImage = "url('./fonts/substitutions/previews/" + row.id + ".webp')";
    preview.style.backgroundPosition = "0 " + ((slot * 2 + Number(changed)) / 7 * 100) + "%";
    const sample = document.createElement("p");
    sample.className = "muted";
    sample.style.fontSize = ".85rem";
    sample.textContent = changed ? choice.rewrite : choice.sample;
    preview.setAttribute("role", "img");
    preview.setAttribute("aria-label", "Original and substitute comparison for " + sample.textContent);
    const scores = document.createElement("p");
    scores.className = "scores";
    scores.textContent = "Original text IoU " + choice.original_iou.toFixed(2) +
      " · Changed text IoU " + choice.rewrite_iou.toFixed(2) + " · " + choice.cases + " cases";
    const actions = document.createElement("div");
    actions.className = "card-actions";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "primary";
    button.textContent = "Use in PLATE";
    const face = substituteFace(choice.family, choice.style, catalog);
    button.disabled = !face;
    button.addEventListener("click", () => { if (face) useFace(face); });
    actions.append(button);
    const getLink = fontDownloadLink({
      familyName: choice.family,
      isFreeGoogle: Boolean(face) || catalog.some((f) => f.family.toLowerCase() === choice.family.toLowerCase()),
    });
    if (getLink) {
      const a = document.createElement("a");
      a.className = "btn-link";
      a.href = getLink.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = getLink.label;
      actions.append(a);
    }
    card.append(head, labels, preview, sample, scores, actions);
    cards.append(card);
  });
}

function appendEmbeddingCard(m: FontSubstituteMatch, text: string) {
  const styleStr: "normal" | "italic" = m.italic ? "italic" : "normal";
  if (m.isFreeGoogle) ensureStaticStylesheet(m.familyName, m.weight, styleStr);

  const card = document.createElement("article");
  card.className = "card";
  card.setAttribute("data-result-family", m.familyName);

  const head = document.createElement("div");
  head.className = "card-head";
  const title = document.createElement("strong");
  title.textContent = m.familyName;
  const pct = document.createElement("span");
  pct.className = m.isFreeGoogle ? "pill free" : "pill";
  pct.textContent = `${Math.round(m.similarity * 100)}% similar`;
  head.append(title, pct);

  const meta = document.createElement("div");
  meta.className = "muted";
  meta.style.fontSize = ".8rem";
  const parts = [m.styleName];
  if (m.category) parts.push(m.category);
  if (m.isFreeGoogle) parts.push("Free Google / OFL");
  else if (m.foundry) parts.push(m.foundry);
  meta.textContent = parts.join(" · ");

  const preview = document.createElement("div");
  preview.className = "live";
  const fallback = m.category.toLowerCase().includes("serif") && !m.category.toLowerCase().includes("sans")
    ? "serif"
    : m.category.toLowerCase().includes("mono")
    ? "monospace"
    : "sans-serif";
  preview.style.fontFamily = `${JSON.stringify(m.familyName)}, ${fallback}`;
  preview.style.fontWeight = m.weight;
  preview.style.fontStyle = styleStr;
  preview.textContent = text;

  const actions = document.createElement("div");
  actions.className = "card-actions";
  if (m.isFreeGoogle) {
    const useBtn = document.createElement("button");
    useBtn.type = "button";
    useBtn.className = "primary";
    useBtn.textContent = "Use in PLATE";
    useBtn.addEventListener("click", () => useFace({ family: m.familyName, weight: m.weight, style: styleStr }));

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.textContent = "Copy CSS";
    copyBtn.addEventListener("click", () => {
      const snippet = buildGoogleFontsSnippet(m);
      void navigator.clipboard?.writeText(snippet).then(() => {
        copyBtn.textContent = "Copied!";
        setTimeout(() => { copyBtn.textContent = "Copy CSS"; }, 1300);
      });
    });

    const vfLink = document.createElement("a");
    vfLink.className = "btn-link";
    const q = new URLSearchParams({ font: m.familyName, sample: text });
    vfLink.href = `./variable-finder.html?${q.toString()}`;
    vfLink.textContent = "Variable finder ↗";
    actions.append(useBtn, copyBtn, vfLink);
  } else {
    const findBtn = document.createElement("button");
    findBtn.type = "button";
    findBtn.textContent = "Find substitutes for this";
    findBtn.addEventListener("click", () => selectLookupStyle(m.index));
    actions.append(findBtn);
  }
  const getLink = fontDownloadLink(m);
  if (getLink) {
    const a = document.createElement("a");
    a.className = "btn-link";
    a.href = getLink.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = getLink.label;
    actions.append(a);
  }

  card.append(head, meta, preview, actions);
  cards.append(card);
}

function renderLookupStyle(styleIdx: number) {
  if (!lookupIndex || styleIdx < 0 || styleIdx >= lookupIndex.styles.length) return;
  cards.replaceChildren();
  const entry = lookupIndex.styles[styleIdx]!;
  const isFree = lookupIndex.google.families.has(entry.family_name);
  const text = sampleEl?.value.trim() || "Handgloves 012345";

  if (selectedBanner && selectedNameEl && selectedMetaEl && familyStylesHost) {
    selectedBanner.hidden = false;
    selectedNameEl.textContent = entry.style_name;
    const metaParts = [`Family: ${entry.family_name}`];
    if (entry.foundry) metaParts.push(entry.foundry);
    metaParts.push(isFree ? "Free Google Font (OFL)" : "Commercial / non-OFL reference");
    selectedMetaEl.textContent = metaParts.join(" · ");
    const sourceLink = fontDownloadLink({
      familyName: entry.family_name,
      isFreeGoogle: isFree,
      source: entry.source,
      slug: entry.slug,
    });
    if (sourceLink) {
      const a = document.createElement("a");
      a.href = sourceLink.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.style.marginLeft = ".55rem";
      a.textContent = sourceLink.label;
      selectedMetaEl.append(a);
    }

    familyStylesHost.replaceChildren();
    const famLower = entry.family_name.toLowerCase();
    const siblings: Array<{ idx: number; label: string }> = [];
    for (let i = 0; i < lookupIndex.styles.length; i++) {
      const s = lookupIndex.styles[i]!;
      if (s.family_name.toLowerCase() === famLower) {
        const short = s.style_name.replace(new RegExp(`^${entry.family_name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*`, "i"), "").trim() || s.style_name;
        siblings.push({ idx: i, label: short });
      }
    }
    if (siblings.length > 1) {
      for (const sib of siblings.slice(0, 12)) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chip";
        chip.textContent = sib.label;
        chip.setAttribute("aria-pressed", String(sib.idx === styleIdx));
        chip.addEventListener("click", () => selectLookupStyle(sib.idx));
        familyStylesHost.append(chip);
      }
    }
  }

  // If this font also has a measured Zenodo benchmark pair, show those WebP cards first!
  const entryFamLower = entry.family_name.toLowerCase();
  const benchRow = rows.find((r) => r.family.toLowerCase() === entryFamLower);
  if (benchRow) {
    appendBenchmarkCards(benchRow);
  } else {
    original.hidden = true;
    rewrite.hidden = true;
  }

  const freeOnly = freeOnlyEl?.checked ?? true;
  const dedupFamily = dedupEl?.checked ?? true;
  const t0 = performance.now();
  const matches = rankSubstitutesForStyle(lookupIndex, styleIdx, {
    top: 24,
    freeOnly,
    dedupFamily,
    excludeSameFamily: true,
  });
  const ms = (performance.now() - t0).toFixed(1);
  for (const m of matches) {
    appendEmbeddingCard(m, text);
  }

  syncVarLink(entry.family_name);
  const benchNote = benchRow ? `${benchRow.choices.length} measured benchmark pairs + ` : "";
  status.textContent = `${entry.style_name} — ${benchNote}${matches.length} ${freeOnly ? "free Google Fonts (OFL)" : "indexed"} matches (ranked in ${ms} ms)`;
}

function selectLookupStyle(styleIdx: number, updateUrl = true) {
  if (!lookupIndex || styleIdx < 0 || styleIdx >= lookupIndex.styles.length) return;
  activeLookupIdx = styleIdx;
  const entry = lookupIndex.styles[styleIdx]!;
  if (searchEl) searchEl.value = entry.style_name;
  hideSuggestions();
  renderLookupStyle(styleIdx);

  if (updateUrl) {
    const url = new URL(location.href);
    url.searchParams.set("font", entry.style_name);
    history.replaceState(null, "", url.pathname + url.search);
  }
}

function renderStaticMatches(queryVec: ArrayLike<number>, label: string, fontName: string) {
  if (!staticIndex) return;
  if (selectedBanner) selectedBanner.hidden = true;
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
    const actions = document.createElement("div");
    actions.className = "card-actions";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "primary";
    button.textContent = "Use in PLATE";
    button.addEventListener("click", () => useFace({ family: h.family, weight: h.weight, style: h.style }));
    actions.append(button);
    const getLink = fontDownloadLink({ familyName: h.family, isFreeGoogle: true });
    if (getLink) {
      const a = document.createElement("a");
      a.className = "btn-link";
      a.href = getLink.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = getLink.label;
      actions.append(a);
    }
    card.append(title, preview, scores, actions);
    cards.append(card);
  }
}

function renderDropdownSelection() {
  activeLookupIdx = -1;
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
  if (selectedBanner) selectedBanner.hidden = true;
  appendBenchmarkCards(row);
  // Also append closest embedding matches for this benchmark family when available!
  if (lookupIndex) {
    const hit = searchFontStyles(lookupIndex, `${row.family} ${row.style}`, { limit: 1 })[0]
      ?? searchFontStyles(lookupIndex, row.family, { limit: 1 })[0];
    if (hit) {
      const matches = rankSubstitutesForStyle(lookupIndex, hit.index, {
        top: 12,
        freeOnly: freeOnlyEl?.checked ?? true,
        dedupFamily: dedupEl?.checked ?? true,
        excludeSameFamily: true,
      });
      const text = sampleEl?.value.trim() || "Handgloves 012345";
      for (const m of matches) appendEmbeddingCard(m, text);
    }
  }
  status.textContent = `${row.family} · ${row.style} — ${row.choices.length} measured benchmark alternatives`;
  syncVarLink(row.family);
}

function renderSuggestions(query: string) {
  if (!suggestionsBox || !lookupIndex) return;
  const hits = searchFontStyles(lookupIndex, query, { limit: 25 });
  suggestionsBox.replaceChildren();
  if (!hits.length) {
    hideSuggestions();
    return;
  }
  activeSuggestionIdx = -1;
  hits.forEach((h, i) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "suggestion-item";
    btn.setAttribute("role", "option");
    btn.setAttribute("data-suggestion-idx", String(i));
    btn.setAttribute("data-style-name", h.entry.style_name);

    const left = document.createElement("span");
    const nameEl = document.createElement("strong");
    nameEl.textContent = h.entry.style_name;
    left.append(nameEl);
    if (h.entry.foundry) {
      const sub = document.createElement("span");
      sub.className = "muted";
      sub.style.fontSize = ".8rem";
      sub.textContent = ` · ${h.entry.foundry}`;
      left.append(sub);
    }

    const badge = document.createElement("span");
    badge.className = h.isFreeGoogle ? "pill free" : "pill commercial";
    badge.textContent = h.isFreeGoogle ? "Free OFL" : "Commercial";
    btn.append(left, badge);
    btn.addEventListener("click", () => selectLookupStyle(h.index));
    suggestionsBox.append(btn);
  });
  suggestionsBox.hidden = false;
}

function runSearchQuery(raw: string, updateUrl = true) {
  if (lookupIndex) {
    const hit = searchFontStyles(lookupIndex, raw, { limit: 1 })[0];
    if (hit) {
      selectLookupStyle(hit.index, updateUrl);
      return;
    }
  }
  // Fall back to benchmark / static OFL dropdown filter
  const q = raw.trim().toLowerCase();
  const opt = allOptions.find((o) => o.search.includes(q));
  if (opt) {
    source.value = opt.value;
    renderDropdownSelection();
  } else {
    status.textContent = `No indexed font matched “${raw}”. Try a shorter family name.`;
  }
}

function populateOptions(preferredValue?: string) {
  const prev = preferredValue ?? source.value;
  source.replaceChildren();
  for (const o of allOptions) {
    const opt = document.createElement("option");
    opt.value = o.value;
    opt.textContent = o.label;
    source.append(opt);
  }
  if (prev && allOptions.some((o) => o.value === prev)) {
    source.value = prev;
  } else if (allOptions.length) {
    source.selectedIndex = 0;
  }
}

function stepOption(delta: number) {
  const next = source.selectedIndex + delta;
  if (next >= 0 && next < source.options.length) {
    source.selectedIndex = next;
    renderDropdownSelection();
  }
}

source.addEventListener("change", renderDropdownSelection);
searchEl?.addEventListener("input", () => renderSuggestions(searchEl.value));
searchEl?.addEventListener("keydown", (e) => {
  const items = suggestionsBox
    ? Array.from(suggestionsBox.querySelectorAll<HTMLButtonElement>(".suggestion-item"))
    : [];
  if (e.key === "ArrowDown" && items.length) {
    e.preventDefault();
    activeSuggestionIdx = (activeSuggestionIdx + 1) % items.length;
    items.forEach((n, i) => n.setAttribute("data-active", String(i === activeSuggestionIdx)));
    items[activeSuggestionIdx]?.scrollIntoView({ block: "nearest" });
  } else if (e.key === "ArrowUp" && items.length) {
    e.preventDefault();
    activeSuggestionIdx = (activeSuggestionIdx - 1 + items.length) % items.length;
    items.forEach((n, i) => n.setAttribute("data-active", String(i === activeSuggestionIdx)));
    items[activeSuggestionIdx]?.scrollIntoView({ block: "nearest" });
  } else if (e.key === "Enter") {
    e.preventDefault();
    if (activeSuggestionIdx >= 0 && items[activeSuggestionIdx]) {
      items[activeSuggestionIdx]!.click();
    } else if (searchEl.value.trim()) {
      runSearchQuery(searchEl.value.trim());
    }
  } else if (e.key === "Escape") {
    hideSuggestions();
  }
});
document.addEventListener("click", (e) => {
  if (!(e.target as HTMLElement).closest(".search-wrap")) hideSuggestions();
});
document.querySelectorAll<HTMLButtonElement>("[data-quick-font]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const q = btn.getAttribute("data-quick-font") ?? "";
    if (q) runSearchQuery(q);
  });
});
freeOnlyEl?.addEventListener("change", () => {
  if (activeLookupIdx >= 0) renderLookupStyle(activeLookupIdx);
  else renderDropdownSelection();
});
dedupEl?.addEventListener("change", () => {
  if (activeLookupIdx >= 0) renderLookupStyle(activeLookupIdx);
  else renderDropdownSelection();
});
sampleEl?.addEventListener("input", () => {
  if (activeLookupIdx >= 0) renderLookupStyle(activeLookupIdx);
  else if (!source.value.match(/^\d+$/)) renderDropdownSelection();
});
el("prev").addEventListener("click", () => stepOption(-1));
el("next").addEventListener("click", () => stepOption(1));
original.addEventListener("click", () => {
  changed = false;
  if (activeLookupIdx >= 0) renderLookupStyle(activeLookupIdx);
  else renderDropdownSelection();
});
rewrite.addEventListener("click", () => {
  changed = true;
  if (activeLookupIdx >= 0) renderLookupStyle(activeLookupIdx);
  else renderDropdownSelection();
});

async function init() {
  try {
    const [indexResponse, catalogResponse, sIdx, fiMeta, fiVec] = await Promise.all([
      fetch(new URL("./fonts/substitutions/index.json", import.meta.url)),
      fetch(new URL("./fonts/google-catalog.json", import.meta.url)),
      loadBundledStaticOflIndex(location.href),
      fetch(new URL("./fonts/fontid/index.json", import.meta.url)).then((r) => (r.ok ? r.json() as Promise<FontIndexMeta> : null)).catch(() => null),
      fetch(new URL("./fonts/fontid/index.i8.bin", import.meta.url)).then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null),
    ]);
    if (!indexResponse.ok || !catalogResponse.ok) throw new Error("Benchmark unavailable");
    const index = await indexResponse.json() as Index;
    catalog = await catalogResponse.json() as CatalogFamily[];
    staticIndex = sIdx;
    rows = index.rows;
    if (!rows.length) throw new Error("No benchmark entries");

    if (fiMeta && fiVec) {
      lookupIndex = buildFontLookupIndex(fiMeta, fiVec, catalog);
    }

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

    populateOptions(allOptions[0]?.value ?? "0");
    source.disabled = false;

    if (cropVec) {
      source.value = "crop";
      renderDropdownSelection();
      return;
    }
    if (fontLower && lookupIndex) {
      const hit = searchFontStyles(lookupIndex, rawRequestedFont, { limit: 1 })[0];
      if (hit) {
        selectLookupStyle(hit.index, false);
        return;
      }
    }
    if (fontLower) {
      const benchMatch = rows.findIndex((r) => r.family.toLowerCase() === fontLower);
      const staticMatch = staticIndex
        ? staticIndex.meta.styles.findIndex(([famId]) => (staticIndex!.meta.families[famId] ?? "").toLowerCase() === fontLower)
        : -1;
      if (benchMatch >= 0) source.value = String(benchMatch);
      else if (staticMatch >= 0) source.value = `static:${staticMatch}`;
    }
    renderDropdownSelection();
  } catch {
    status.textContent = "The font benchmark could not be loaded. Please reload the page.";
  }
}
void init();
