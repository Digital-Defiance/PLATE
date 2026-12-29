/**
 * Standalone "Identify font" client-side service (`identify-font.html`).
 *
 * Zero Pyodide cold-start, zero server uploads:
 *   1. Accepts a dropped/picked/pasted image or synthesizes a 1-click multi-line
 *      sample wordmark canvas.
 *   2. Auto-detects lettering line regions (`findLineCandidates`) and reads them
 *      locally with 18-language Tesseract WASM (`text-ocr.ts`), while allowing
 *      click-to-switch or drag-to-crop any custom region on the image.
 *   3. Combines local FontID recognition (when bundled) with 126-dim glyph
 *      geometry search across 2,728 OFL variable-font presets (`variable-space`)
 *      and 6,410 static Google Fonts cuts (`static-ofl-space`), then measures
 *      true source-ink pixel overlap (`fitFonts` / `fitRotatedLine` / `fitOnArc`).
 *   4. Lets the user scrub an overlay slider or red/blue ink-diff view, fine-tune
 *      or auto-fit variable axes (`autoFitAxes`), copy the Google Fonts `<link>` +
 *      CSS snippet, or download a clean standalone SVG or transparent PNG wordmark.
 */

import { OCR_LANGUAGES, isOcrLanguageChoice, resolveOcrLanguage } from "./ocr-language.js";
import type { OcrLanguage } from "./ocr-language.js";
import { coverageForText } from "./google-coverage.js";
import type { GoogleCoverageIndex } from "./google-coverage.js";
import {
  cropLine,
  detectArc,
  detectStraight,
  findLineCandidates,
  fitFonts,
  fitOnArc,
  fitRotatedLine,
  fontFamily,
  lineLetterImage,
  lineOcrCanvas,
  renderArcDiffCanvas,
  renderDiffCanvas,
  rotatedLineOcrCanvas,
  unrollArc,
  unrollArcImage,
} from "./text-fit.js";
import type { Arc, ArcDetection, FontChoice, LineDetection, Region, TextFit } from "./text-fit.js";
import { canvasToLuma, describeLineCrop, loadBundledVariableIndex } from "./crop-descriptors.js";
import { encodeQueryVector, rankVariableFonts } from "./variable-space.js";
import type { VariableAxisSpec } from "./variable-space.js";
import { loadBundledStaticOflIndex, rankStaticOflFonts } from "./static-ofl-space.js";
import {
  autoFitAxes,
  defaultAxisValues,
  formatAxisValues,
  parseVariationValues,
  pickEditableAxes,
} from "./inline-axes.js";
import { fieldsFromFit, textGroup } from "./text-editor.js";
import { embedSvgFonts, svgToPng } from "./png-export.js";
import { saveSvg } from "./download.js";
import type { DocumentLike as DownloadDoc } from "./download.js";
import { toCompactWebSvg } from "./svg-export-modes.js";
import { parseGoogleCatalog } from "./font-lookup.js";

interface DetectedLineItem {
  region: Region;
  words: string;
  confidence: number;
}

interface RankedCandidate {
  choice: FontChoice;
  fit: TextFit;
  colour: string;
  isVariable: boolean;
  category: string;
  axes: VariableAxisSpec[];
  axisValues: Record<string, number>;
  variations: string;
  weightRange?: [number, number];
}

interface CommercialHitInfo {
  name: string;
  foundry?: string;
}

const byId = <T extends HTMLElement>(id: string): T => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Missing #${id}`);
  return el as T;
};

/** Generate a crisp 2-line synthetic specimen PNG so visitors can test in 1 click. */
async function createSampleWordmarkBlob(): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = 920;
  canvas.height = 300;
  const ctx = canvas.getContext("2d")!;

  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  // Subtle decorative badge accent on left so line detection also demonstrates artwork isolation.
  ctx.fillStyle = "#0d6efd";
  ctx.beginPath();
  ctx.arc(74, 112, 34, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.arc(74, 112, 14, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = "#122033";
  ctx.font = "700 68px Georgia, 'Times New Roman', serif";
  ctx.fillText("RESEARCH FORCE", 136, 134);

  ctx.fillStyle = "#243b55";
  ctx.font = "600 44px 'Helvetica Neue', Arial, sans-serif";
  ctx.fillText("Open Font Matcher", 140, 222);

  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("Could not build sample image."))), "image/png");
  });
}

function buildStandaloneWordmarkSvg(
  region: Region,
  words: string,
  colour: string,
  fit: TextFit,
  variations: string,
): string {
  const doc = new DOMParser().parseFromString(
    `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="${region.x} ${region.y} ${region.width} ${region.height}" width="${region.width}" height="${region.height}"></svg>`,
    "image/svg+xml",
  );
  const fields = fieldsFromFit(words, colour, fit, variations);
  const group = textGroup(doc, "wordmark", fields);
  doc.documentElement.append(group);
  return toCompactWebSvg(new XMLSerializer().serializeToString(doc));
}

function formatGoogleCssSnippet(candidate: RankedCandidate): string {
  const italic = (candidate.choice.style ?? "normal") === "italic" ? 1 : 0;
  const famParam = encodeURIComponent(candidate.choice.family).replaceAll("%20", "+");
  const wghtSpec = candidate.weightRange && candidate.weightRange[0] < candidate.weightRange[1]
    ? `${candidate.weightRange[0]}..${candidate.weightRange[1]}`
    : candidate.choice.weight;
  const href = `https://fonts.googleapis.com/css2?family=${famParam}:ital,wght@${italic},${wghtSpec}&display=swap`;
  const lines = [
    `<link rel="stylesheet" href="${href}">`,
    `font-family: ${fontFamily(candidate.choice.family)}, ${candidate.category || "sans-serif"};`,
    `font-weight: ${candidate.choice.weight};`,
  ];
  if ((candidate.choice.style ?? "normal") === "italic") {
    lines.push(`font-style: italic;`);
  }
  if (candidate.variations) {
    lines.push(`font-variation-settings: ${candidate.variations};`);
  }
  return lines.join("\n");
}

async function mountIdentifyFontPage(): Promise<void> {
  const dropZone = byId<HTMLElement>("drop-zone");
  const fileInput = byId<HTMLInputElement>("file-input");
  const chooseBtn = byId<HTMLButtonElement>("choose-btn");
  const trySampleBtn = byId<HTMLButtonElement>("try-sample");
  const statusEl = byId<HTMLElement>("status");
  const workspace = byId<HTMLElement>("workspace");
  const stageInner = byId<HTMLElement>("stage-inner");
  const sourceImage = byId<HTMLImageElement>("source-image");
  const boxesLayer = byId<HTMLElement>("boxes-layer");
  const dragBox = byId<HTMLElement>("drag-box");
  const lineChips = byId<HTMLElement>("line-chips");
  const wordsInput = byId<HTMLInputElement>("words-input");
  const ocrLangSelect = byId<HTMLSelectElement>("ocr-lang");
  const styleSelect = byId<HTMLSelectElement>("style-select");
  const rematchBtn = byId<HTMLButtonElement>("rematch-btn");
  const rereadBtn = byId<HTMLButtonElement>("reread-btn");

  const activeFontHeading = byId<HTMLElement>("active-font-heading");
  const activeOverlap = byId<HTMLElement>("active-overlap");
  const cropPreview = byId<HTMLImageElement>("crop-preview");
  const overlaySvgHost = byId<HTMLElement>("overlay-svg-host");
  const diffCanvasHost = byId<HTMLCanvasElement>("diff-canvas");
  const overlaySlider = byId<HTMLInputElement>("overlay-slider");
  const overlayPct = byId<HTMLElement>("overlay-pct");
  const diffToggle = byId<HTMLButtonElement>("diff-toggle");
  const axisSection = byId<HTMLElement>("axis-section");
  const axisControls = byId<HTMLElement>("axis-controls");
  const autofitBtn = byId<HTMLButtonElement>("autofit-btn");
  const copyCssBtn = byId<HTMLButtonElement>("copy-css-btn");
  const downloadSvgBtn = byId<HTMLButtonElement>("download-svg-btn");
  const downloadPngBtn = byId<HTMLButtonElement>("download-png-btn");
  const embedFontCheck = byId<HTMLInputElement>("embed-font-check");
  const openVarFinder = byId<HTMLAnchorElement>("open-variable-finder");
  const cssSnippet = byId<HTMLElement>("css-snippet");

  const resultsSection = byId<HTMLElement>("results-section");
  const resultsSummary = byId<HTMLElement>("results-summary");
  const matchCards = byId<HTMLElement>("match-cards");
  const commercialCallout = byId<HTMLElement>("commercial-callout");

  // Populate OCR language dropdown
  const autoOpt = document.createElement("option");
  autoOpt.value = "auto";
  autoOpt.textContent = "Auto (browser)";
  ocrLangSelect.append(autoOpt);
  for (const [code, label] of Object.entries(OCR_LANGUAGES)) {
    const opt = document.createElement("option");
    opt.value = code;
    opt.textContent = label;
    ocrLangSelect.append(opt);
  }
  ocrLangSelect.value = "eng";

  // Lazy-loaded catalogs
  let googleCatalogPromise: Promise<Set<string>> | null = null;
  let coveragePromise: Promise<GoogleCoverageIndex | null> | null = null;

  const getGoogleFamilies = (): Promise<Set<string>> => {
    if (!googleCatalogPromise) {
      googleCatalogPromise = fetch(new URL("./fonts/google-catalog.json", import.meta.url))
        .then((r) => (r.ok ? r.json() : []))
        .then((raw) => parseGoogleCatalog(raw).families)
        .catch(() => new Set<string>());
    }
    return googleCatalogPromise;
  };

  const getCoverage = (): Promise<GoogleCoverageIndex | null> => {
    if (!coveragePromise) {
      coveragePromise = fetch(new URL("./fonts/google-coverage.json", import.meta.url))
        .then((r) => (r.ok ? (r.json() as Promise<GoogleCoverageIndex>) : null))
        .catch(() => null);
    }
    return coveragePromise;
  };

  let currentObjectUrl: string | null = null;
  let sourceFilename = "wordmark.png";
  let lines: DetectedLineItem[] = [];
  let activeRegion: Region | null = null;
  let activeDetection: ArcDetection | null = null;
  let activeStraight: LineDetection | null = null;
  let activeArc: Arc | null = null;
  let rankedCandidates: RankedCandidate[] = [];
  let selectedIdx = 0;
  let showDiff = false;
  let jobToken = 0;
  let encodedQueryVec = "";

  const setStatus = (msg: string): void => {
    statusEl.textContent = msg;
  };

  const currentLanguage = (): OcrLanguage => {
    const v = ocrLangSelect.value;
    return isOcrLanguageChoice(v) ? resolveOcrLanguage(v, navigator.languages) : "eng";
  };

  const renderLineBoxes = (): void => {
    boxesLayer.replaceChildren();
    lineChips.replaceChildren();
    const iw = sourceImage.naturalWidth || 1;
    const ih = sourceImage.naturalHeight || 1;

    lines.forEach((item, idx) => {
      const isSelected = activeRegion !== null &&
        item.region.x === activeRegion.x &&
        item.region.y === activeRegion.y &&
        item.region.width === activeRegion.width &&
        item.region.height === activeRegion.height;

      const box = document.createElement("button");
      box.type = "button";
      box.className = "line-box";
      box.setAttribute("data-line-box", String(idx));
      box.setAttribute("data-active", isSelected ? "true" : "false");
      box.title = item.words || `Line ${idx + 1}`;
      box.style.left = `${(item.region.x / iw) * 100}%`;
      box.style.top = `${(item.region.y / ih) * 100}%`;
      box.style.width = `${(item.region.width / iw) * 100}%`;
      box.style.height = `${(item.region.height / ih) * 100}%`;
      box.addEventListener("click", (e) => {
        e.stopPropagation();
        void selectRegion(item.region, item.words, false);
      });
      boxesLayer.append(box);

      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip";
      chip.setAttribute("aria-pressed", isSelected ? "true" : "false");
      chip.textContent = item.words ? `“${item.words}”` : `Line ${idx + 1}`;
      chip.addEventListener("click", () => {
        void selectRegion(item.region, item.words, false);
      });
      lineChips.append(chip);
    });
  };

  const updateCropBackdrop = (region: Region): void => {
    const { canvas } = cropLine(sourceImage, region, 900);
    cropPreview.src = canvas.toDataURL("image/png");
  };

  const refitSingleCandidate = (cand: RankedCandidate, words: string): RankedCandidate => {
    if (!activeRegion) return cand;
    const wghtVal = cand.axisValues.wght;
    const wdthVal = cand.axisValues.wdth;
    const nextChoice: FontChoice = {
      ...cand.choice,
      weight: typeof wghtVal === "number" ? String(Math.round(wghtVal)) : cand.choice.weight,
      ...(typeof wdthVal === "number" ? { stretch: Math.round(wdthVal) } : {}),
      ...(cand.variations ? { variations: cand.variations } : {}),
    };
    let nextFit = cand.fit;
    let colour = cand.colour;
    try {
      if (activeArc && activeDetection) {
        const fits = fitOnArc(document, activeRegion, activeDetection.target, activeArc, activeDetection, words, [nextChoice], false);
        if (fits[0]) nextFit = fits[0];
      } else if (activeStraight && Math.abs(activeStraight.angle) >= 1.5) {
        const res = fitRotatedLine(sourceImage, activeRegion, words, [nextChoice], activeStraight, false);
        if (res.fits[0]) { nextFit = res.fits[0]; colour = res.colour; }
      } else {
        const res = fitFonts(sourceImage, activeRegion, words, [nextChoice], activeStraight?.target, activeStraight?.colour, false);
        if (res.fits[0]) { nextFit = res.fits[0]; colour = res.colour; }
      }
    } catch {
      // Keep prior fit if region ink was empty.
    }
    return {
      ...cand,
      choice: nextChoice,
      fit: nextFit,
      colour,
    };
  };

  const renderActiveComparison = (): void => {
    const cand = rankedCandidates[selectedIdx];
    const words = wordsInput.value.trim();
    if (!cand || !activeRegion || !words) {
      activeFontHeading.textContent = "2. Pixel-overlap comparison";
      activeOverlap.hidden = true;
      overlaySvgHost.replaceChildren();
      diffCanvasHost.hidden = true;
      cropPreview.hidden = false;
      overlaySvgHost.hidden = false;
      axisSection.hidden = true;
      copyCssBtn.disabled = true;
      downloadSvgBtn.disabled = true;
      downloadPngBtn.disabled = true;
      cssSnippet.hidden = true;
      return;
    }

    const pct = Math.max(0, Math.min(100, Math.round(cand.fit.score * 100)));
    activeFontHeading.textContent = `${cand.choice.family} (${cand.isVariable ? "Variable OFL" : `Static ${cand.choice.weight}`})`;
    activeOverlap.textContent = `${pct}% ink overlap`;
    activeOverlap.className = pct >= 68 ? "pill good" : "pill";
    activeOverlap.hidden = false;

    // Live overlay SVG positioned directly over the cropped source image!
    const overlayColour = "#0b84ff";
    const svgMarkup = buildStandaloneWordmarkSvg(activeRegion, words, overlayColour, cand.fit, cand.variations);
    overlaySvgHost.innerHTML = svgMarkup;
    const svgEl = overlaySvgHost.querySelector("svg");
    if (svgEl) {
      svgEl.style.width = "100%";
      svgEl.style.height = "100%";
      svgEl.style.opacity = String(Number(overlaySlider.value) / 100);
    }

    if (showDiff) {
      try {
        const diff = activeArc && activeDetection
          ? renderArcDiffCanvas(document, activeRegion, activeDetection.target, activeArc, words, cand.fit)
          : renderDiffCanvas(sourceImage, activeRegion, words, cand.fit, activeStraight?.target, activeStraight?.colour, 720);
        diffCanvasHost.width = diff.width;
        diffCanvasHost.height = diff.height;
        const dctx = diffCanvasHost.getContext("2d")!;
        dctx.clearRect(0, 0, diff.width, diff.height);
        dctx.drawImage(diff, 0, 0);
        diffCanvasHost.hidden = false;
        cropPreview.hidden = true;
        overlaySvgHost.hidden = true;
      } catch {
        diffCanvasHost.hidden = true;
        cropPreview.hidden = false;
        overlaySvgHost.hidden = false;
      }
    } else {
      diffCanvasHost.hidden = true;
      cropPreview.hidden = false;
      overlaySvgHost.hidden = false;
    }

    const snippet = formatGoogleCssSnippet(cand);
    cssSnippet.textContent = snippet;
    cssSnippet.hidden = false;
    copyCssBtn.disabled = false;
    downloadSvgBtn.disabled = false;
    downloadPngBtn.disabled = false;

    const vfUrl = new URL("./variable-finder.html", window.location.href);
    vfUrl.searchParams.set("sample", words);
    if (cand.isVariable) vfUrl.searchParams.set("font", cand.choice.family);
    if (encodedQueryVec) vfUrl.searchParams.set("vec", encodedQueryVec);
    openVarFinder.href = vfUrl.pathname + vfUrl.search;
  };

  const renderAxisControls = (): void => {
    const cand = rankedCandidates[selectedIdx];
    const words = wordsInput.value.trim();
    if (!cand || !cand.isVariable || !cand.axes.length) {
      axisSection.hidden = true;
      axisControls.replaceChildren();
      return;
    }
    const editable = pickEditableAxes(cand.axes, 4);
    if (!editable.length) {
      axisSection.hidden = true;
      axisControls.replaceChildren();
      return;
    }
    axisSection.hidden = false;
    axisControls.replaceChildren();

    for (const axis of editable) {
      const label = document.createElement("label");
      const head = document.createElement("span");
      head.style.display = "flex";
      head.style.justifyContent = "space-between";
      const tagSpan = document.createElement("strong");
      tagSpan.textContent = axis.tag;
      const valSpan = document.createElement("span");
      const curVal = cand.axisValues[axis.tag] ?? axis.default;
      valSpan.textContent = String(Math.round(curVal * 10) / 10);
      head.append(tagSpan, valSpan);

      const slider = document.createElement("input");
      slider.type = "range";
      slider.min = String(axis.min);
      slider.max = String(axis.max);
      slider.step = axis.max - axis.min >= 20 ? "1" : "0.5";
      slider.value = String(curVal);
      slider.setAttribute("data-axis-tag", axis.tag);

      slider.addEventListener("input", () => {
        const v = Number(slider.value);
        valSpan.textContent = String(Math.round(v * 10) / 10);
        cand.axisValues[axis.tag] = v;
        cand.variations = formatAxisValues(cand.axisValues);
        rankedCandidates[selectedIdx] = refitSingleCandidate(cand, words);
        renderActiveComparison();
        renderMatchCards();
      });

      label.append(head, slider);
      axisControls.append(label);
    }
  };

  const renderMatchCards = (): void => {
    matchCards.replaceChildren();
    const words = wordsInput.value.trim() || "Sample";
    rankedCandidates.forEach((cand, idx) => {
      const card = document.createElement("button");
      card.type = "button";
      card.className = "match-card";
      card.setAttribute("data-match-card", cand.choice.family);
      card.setAttribute("data-selected", idx === selectedIdx ? "true" : "false");

      const head = document.createElement("div");
      head.className = "match-head";
      const title = document.createElement("strong");
      title.textContent = cand.choice.family;
      const pct = Math.max(0, Math.min(100, Math.round(cand.fit.score * 100)));
      const scorePill = document.createElement("span");
      scorePill.className = pct >= 68 ? "pill good" : "pill";
      scorePill.textContent = `${pct}% match`;
      head.append(title, scorePill);

      const meta = document.createElement("div");
      meta.className = "muted";
      meta.style.fontSize = "0.8rem";
      meta.textContent = `${cand.isVariable ? "Variable OFL" : "Static OFL"} · weight ${cand.choice.weight}${(cand.choice.style ?? "normal") === "italic" ? " italic" : ""}${cand.category ? ` · ${cand.category}` : ""}`;

      const specimen = document.createElement("div");
      specimen.className = "match-specimen";
      specimen.textContent = words;
      specimen.style.fontFamily = `${fontFamily(cand.choice.family)}, sans-serif`;
      specimen.style.fontWeight = cand.choice.weight;
      specimen.style.fontStyle = cand.choice.style ?? "normal";
      if (cand.variations) {
        specimen.style.fontVariationSettings = cand.variations;
      }

      card.append(head, meta, specimen);
      card.addEventListener("click", () => {
        selectedIdx = idx;
        renderMatchCards();
        renderAxisControls();
        renderActiveComparison();
      });
      matchCards.append(card);
    });
  };

  async function readWordsForRegion(region: Region): Promise<{ words: string; confidence: number }> {
    const det = detectArc(sourceImage, region);
    const straight = det ? null : detectStraight(sourceImage, region);
    const ocrCanvas = det
      ? unrollArc(document, region, det)
      : straight && Math.abs(straight.angle) >= 1.5
      ? rotatedLineOcrCanvas(sourceImage, region, straight)
      : lineOcrCanvas(sourceImage, region, straight?.target, straight?.colour);
    const { readLine } = await import("./text-ocr.js");
    return readLine(ocrCanvas, "single", currentLanguage());
  }

  async function matchFontsForActiveRegion(): Promise<void> {
    if (!activeRegion) return;
    const words = wordsInput.value.trim();
    if (!words) {
      setStatus("Type the letters shown in the selected crop, or click “Re-read OCR”.");
      return;
    }
    const token = ++jobToken;
    const preferredStyle: "normal" | "italic" = styleSelect.value === "italic" ? "italic" : "normal";
    setStatus(`Measuring free Google Fonts (OFL) against “${words}”…`);

    activeDetection = detectArc(sourceImage, activeRegion);
    activeArc = activeDetection?.arc ?? null;
    activeStraight = activeDetection ? null : detectStraight(sourceImage, activeRegion);

    const letterCanvas = activeArc && activeDetection
      ? unrollArcImage(sourceImage, activeRegion, activeDetection)
      : activeStraight
      ? lineLetterImage(sourceImage, activeRegion, activeStraight)
      : cropLine(sourceImage, activeRegion, 1024).canvas;

    const [googleFamilies, coverage, varIndex, staticIndex] = await Promise.all([
      getGoogleFamilies(),
      getCoverage(),
      loadBundledVariableIndex(import.meta.url),
      loadBundledStaticOflIndex(import.meta.url),
    ]);
    if (token !== jobToken) return;

    const coversWords = (familyName: string): boolean => {
      if (!googleFamilies.has(familyName)) return true;
      return coverageForText(coverage?.families[familyName], words, coverage?.unicode_families?.[familyName]) !== "missing";
    };

    const luma = canvasToLuma(letterCanvas);
    const desc = luma ? describeLineCrop({ ...luma, words }) : null;
    encodedQueryVec = desc && desc.measuredGlyphs > 0 ? encodeQueryVector(desc.vector) : "";

    // Optional FontID check (both for direct Google Font hits & commercial identification callout)
    const commercialHits: CommercialHitInfo[] = [];
    const fontIdGoogleFamilies: string[] = [];
    try {
      const avail = await fetch(new URL("./fonts/fontid/available.json", import.meta.url))
        .then((r) => (r.ok ? (r.json() as Promise<{ available: boolean }>) : { available: false }))
        .catch(() => ({ available: false }));
      if (avail.available && token === jobToken) {
        const fontIdUrl = new URL("./fontid.js", import.meta.url).href;
        const { identify, matchName } = (await import(fontIdUrl)) as typeof import("./fontid.js");
        const usableSet = new Set([...googleFamilies].filter(coversWords));
        const hits = await identify(letterCanvas, usableSet, 8, words, currentLanguage());
        for (const h of hits) {
          if (googleFamilies.has(h.family_name) && coversWords(h.family_name)) {
            if (!fontIdGoogleFamilies.includes(h.family_name)) fontIdGoogleFamilies.push(h.family_name);
          } else if (commercialHits.length < 3) {
            commercialHits.push({ name: matchName(h), ...(h.foundry ? { foundry: h.foundry } : {}) });
          }
        }
      }
    } catch {
      // Proceed cleanly with 126-dim Variable + Static OFL geometry search.
    }
    if (token !== jobToken) return;

    // Gather candidate specifications from Variable Space + Static OFL Space + FontID Google hits
    interface PendingFace {
      family: string;
      weight: string;
      style: "normal" | "italic";
      stretch?: number;
      isVariable: boolean;
      category: string;
      axes: VariableAxisSpec[];
      axisValues: Record<string, number>;
      variations: string;
      weightRange?: [number, number];
    }

    const pending: PendingFace[] = [];
    const seenKey = new Set<string>();
    const addPending = (p: PendingFace) => {
      const k = `${p.family.toLowerCase()}|${p.weight}|${p.style}`;
      if (seenKey.has(k)) return;
      seenKey.add(k);
      pending.push(p);
    };

    const varByLower = new Map(
      (varIndex?.meta.fonts ?? []).map((f) => [f.family.toLowerCase(), f]),
    );

    for (const fam of fontIdGoogleFamilies.slice(0, 4)) {
      const vEntry = varByLower.get(fam.toLowerCase());
      if (vEntry) {
        const wght = vEntry.axes.find((a) => a.tag === "wght");
        const vals = defaultAxisValues(vEntry.axes);
        addPending({
          family: fam,
          weight: String(Math.round(vals.wght ?? 400)),
          style: preferredStyle,
          isVariable: true,
          category: vEntry.category,
          axes: vEntry.axes,
          axisValues: vals,
          variations: formatAxisValues(vals),
          ...(wght ? { weightRange: [Math.max(100, Math.round(wght.min)), Math.min(900, Math.round(wght.max))] } : {}),
        });
      } else {
        addPending({
          family: fam,
          weight: "400",
          style: preferredStyle,
          isVariable: false,
          category: "",
          axes: [],
          axisValues: {},
          variations: "",
        });
      }
    }

    if (desc && varIndex) {
      const varMatches = rankVariableFonts(desc.vector, varIndex, {
        top: 12,
        layoutWeight: 0.45,
        dedupLatin: true,
        flareGate: true,
        preferSerifCategory: true,
      });
      let addedVar = 0;
      for (const m of varMatches) {
        if (addedVar >= 5) break;
        const catalogName = [...googleFamilies].find((g) => g.toLowerCase() === m.family.toLowerCase()) ?? m.family;
        if (!coversWords(catalogName)) continue;
        const wght = m.axes.find((a) => a.tag === "wght");
        const axisValues = { ...defaultAxisValues(m.axes), ...(m.presetAxes ?? {}) };
        const w = typeof axisValues.wght === "number" ? String(Math.max(100, Math.min(900, Math.round(axisValues.wght)))) : "400";
        const wdth = typeof axisValues.wdth === "number" ? Math.round(axisValues.wdth) : undefined;
        addPending({
          family: catalogName,
          weight: w,
          style: preferredStyle,
          ...(wdth !== undefined ? { stretch: wdth } : {}),
          isVariable: true,
          category: m.category,
          axes: m.axes,
          axisValues,
          variations: formatAxisValues(axisValues),
          ...(wght ? { weightRange: [Math.max(100, Math.round(wght.min)), Math.min(900, Math.round(wght.max))] } : {}),
        });
        addedVar++;
      }
    }

    if (desc && staticIndex) {
      const staticMatches = rankStaticOflFonts(desc.vector, staticIndex, {
        top: 14,
        layoutWeight: 0.45,
        flareGate: true,
        preferSerifCategory: true,
        preferredStyle,
      });
      let addedStatic = 0;
      for (const s of staticMatches) {
        if (addedStatic >= 5) break;
        if (varByLower.has(s.family.toLowerCase())) continue;
        const catalogName = [...googleFamilies].find((g) => g.toLowerCase() === s.family.toLowerCase()) ?? s.family;
        if (!coversWords(catalogName)) continue;
        addPending({
          family: catalogName,
          weight: s.weight,
          style: s.style,
          isVariable: false,
          category: s.category,
          axes: [],
          axisValues: {},
          variations: "",
        });
        addedStatic++;
      }
    }

    // Load web fonts in parallel (with graceful fallback to local system faces if offline)
    const gfUrl = new URL("./google-fonts.js", import.meta.url).href;
    const { loadGoogleFace } = (await import(gfUrl)) as typeof import("./google-fonts.js");
    const loadedSpecs: PendingFace[] = [];
    await Promise.all(
      pending.map(async (spec) => {
        try {
          await loadGoogleFace({
            family: spec.family,
            weight: spec.weight,
            style: spec.style,
            ...(spec.weightRange ? { weightRange: spec.weightRange } : {}),
          });
          loadedSpecs.push(spec);
        } catch {
          // Skip unloadable face when offline
        }
      }),
    );
    if (token !== jobToken) return;

    // Offline / sandbox fallback so tests without internet still rank real available faces cleanly
    if (!loadedSpecs.length) {
      for (const fallback of [
        { family: "Georgia", weight: "700", category: "serif" },
        { family: "Arial", weight: "700", category: "sans-serif" },
        { family: "Times New Roman", weight: "400", category: "serif" },
        { family: "Verdana", weight: "600", category: "sans-serif" },
      ]) {
        loadedSpecs.push({
          family: fallback.family,
          weight: fallback.weight,
          style: preferredStyle,
          isVariable: false,
          category: fallback.category,
          axes: [],
          axisValues: {},
          variations: "",
        });
      }
    }

    const choices: FontChoice[] = loadedSpecs.map((s) => ({
      family: s.family,
      weight: s.weight,
      style: s.style,
      ...(s.stretch !== undefined ? { stretch: s.stretch } : {}),
      ...(s.variations ? { variations: s.variations } : {}),
    }));

    let fits: TextFit[] = [];
    let inkColour = activeStraight?.colour ?? "#152030";
    try {
      if (activeArc && activeDetection) {
        fits = fitOnArc(document, activeRegion, activeDetection.target, activeArc, activeDetection, words, choices, false);
      } else if (activeStraight && Math.abs(activeStraight.angle) >= 1.5) {
        const res = fitRotatedLine(sourceImage, activeRegion, words, choices, activeStraight, false);
        fits = res.fits;
        inkColour = res.colour;
      } else {
        const res = fitFonts(sourceImage, activeRegion, words, choices, activeStraight?.target, activeStraight?.colour, false);
        fits = res.fits;
        inkColour = res.colour;
      }
    } catch (err) {
      setStatus(err instanceof Error ? err.message : "No clear lettering was found in this selection.");
      return;
    }
    if (token !== jobToken) return;

    const specByKey = new Map(
      loadedSpecs.map((s) => [`${s.family.toLowerCase()}|${s.weight}|${s.style}`, s]),
    );
    rankedCandidates = fits.slice(0, 8).map((fit) => {
      const key = `${fit.family.toLowerCase()}|${fit.weight}|${fit.style ?? "normal"}`;
      const spec = specByKey.get(key) ?? loadedSpecs.find((s) => s.family.toLowerCase() === fit.family.toLowerCase())!;
      const parsedAxes = spec.axes.length
        ? (fit.variations ? parseVariationValues(fit.variations, spec.axes) : spec.axisValues)
        : {};
      const variations = spec.axes.length ? formatAxisValues(parsedAxes) : "";
      return {
        choice: {
          family: fit.family,
          weight: fit.weight,
          style: fit.style ?? "normal",
          ...(fit.stretch !== undefined ? { stretch: fit.stretch } : {}),
          ...(variations ? { variations } : {}),
        },
        fit,
        colour: inkColour,
        isVariable: spec.isVariable,
        category: spec.category,
        axes: spec.axes,
        axisValues: parsedAxes,
        variations,
        ...(spec.weightRange ? { weightRange: spec.weightRange } : {}),
      };
    });

    selectedIdx = 0;
    resultsSection.hidden = rankedCandidates.length === 0;
    resultsSummary.textContent = `${rankedCandidates.length} measured free options · sorted by source-ink pixel overlap`;
    renderMatchCards();
    renderAxisControls();
    renderActiveComparison();

    if (commercialHits.length) {
      const names = commercialHits.map((h) => (h.foundry ? `${h.name} (${h.foundry})` : h.name)).join(", ");
      commercialCallout.textContent = `Likely commercial / non-OFL reference detected: ${names}. All cards above are 100%-free open-source replacements ranked by actual pixel overlap on your lettering.`;
      commercialCallout.hidden = false;
    } else {
      commercialCallout.hidden = true;
    }

    const best = rankedCandidates[0];
    if (best) {
      setStatus(`Best free match for “${words}”: ${best.choice.family} (${Math.round(best.fit.score * 100)}% ink overlap). Click any card below to compare or download.`);
    } else {
      setStatus("No matching fonts could be fitted on that crop. Try dragging a tighter box around a single line.");
    }
  }

  async function selectRegion(region: Region, knownWords: string, runOcr: boolean): Promise<void> {
    activeRegion = region;
    renderLineBoxes();
    updateCropBackdrop(region);
    if (runOcr || !knownWords.trim()) {
      setStatus("Reading lettering on your device…");
      try {
        const reading = await readWordsForRegion(region);
        wordsInput.value = reading.words.trim() || knownWords;
      } catch {
        wordsInput.value = knownWords;
      }
    } else {
      wordsInput.value = knownWords;
    }
    await matchFontsForActiveRegion();
  }

  async function loadImageBlob(blob: Blob, filename: string): Promise<void> {
    const token = ++jobToken;
    sourceFilename = filename || "wordmark.png";
    if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
    currentObjectUrl = URL.createObjectURL(blob);
    sourceImage.src = currentObjectUrl;
    await sourceImage.decode();
    if (token !== jobToken) return;

    workspace.hidden = false;
    resultsSection.hidden = true;
    setStatus("Detecting text lines…");

    const rawCandidates = findLineCandidates(sourceImage, 6);
    const regions = rawCandidates.length
      ? rawCandidates.map((c) => c.region)
      : [{
          x: Math.round(sourceImage.naturalWidth * 0.05),
          y: Math.round(sourceImage.naturalHeight * 0.1),
          width: Math.max(16, Math.round(sourceImage.naturalWidth * 0.9)),
          height: Math.max(16, Math.round(sourceImage.naturalHeight * 0.8)),
        }];

    setStatus(`Reading ${regions.length} detected ${regions.length === 1 ? "line" : "lines"} with local OCR…`);
    lines = regions.map((region) => ({ region, words: "", confidence: 0 }));
    activeRegion = regions[0] ?? null;
    renderLineBoxes();

    try {
      const { readLines } = await import("./text-ocr.js");
      const ocrCanvases = regions.map((region) => {
        const det = detectArc(sourceImage, region);
        const straight = det ? null : detectStraight(sourceImage, region);
        return det
          ? unrollArc(document, region, det)
          : straight && Math.abs(straight.angle) >= 1.5
          ? rotatedLineOcrCanvas(sourceImage, region, straight)
          : lineOcrCanvas(sourceImage, region, straight?.target, straight?.colour);
      });
      const readings = await readLines(ocrCanvases, "single", currentLanguage());
      if (token !== jobToken) return;
      lines = regions.map((region, i) => ({
        region,
        words: readings[i]?.words?.trim() ?? "",
        confidence: readings[i]?.confidence ?? 0,
      }));
    } catch {
      // Allow manual typing even if OCR fails on decorative art
    }
    if (token !== jobToken) return;

    const firstWithText = lines.find((l) => l.words.length > 0) ?? lines[0];
    renderLineBoxes();
    if (firstWithText) {
      await selectRegion(firstWithText.region, firstWithText.words, false);
    }
  }

  // Drag-to-crop custom selection on #stage-inner
  let dragStart: { x: number; y: number } | null = null;
  stageInner.addEventListener("pointerdown", (e) => {
    if ((e.target as HTMLElement).closest("[data-line-box]")) return;
    const rect = sourceImage.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    stageInner.setPointerCapture(e.pointerId);
    dragStart = {
      x: Math.max(0, Math.min(rect.width, e.clientX - rect.left)),
      y: Math.max(0, Math.min(rect.height, e.clientY - rect.top)),
    };
    dragBox.style.left = `${dragStart.x}px`;
    dragBox.style.top = `${dragStart.y}px`;
    dragBox.style.width = "0px";
    dragBox.style.height = "0px";
    dragBox.hidden = false;
  });

  stageInner.addEventListener("pointermove", (e) => {
    if (!dragStart) return;
    const rect = sourceImage.getBoundingClientRect();
    const cx = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
    const cy = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
    const left = Math.min(dragStart.x, cx);
    const top = Math.min(dragStart.y, cy);
    dragBox.style.left = `${left}px`;
    dragBox.style.top = `${top}px`;
    dragBox.style.width = `${Math.abs(cx - dragStart.x)}px`;
    dragBox.style.height = `${Math.abs(cy - dragStart.y)}px`;
  });

  stageInner.addEventListener("pointerup", (e) => {
    if (!dragStart) return;
    const start = dragStart;
    dragStart = null;
    dragBox.hidden = true;
    const rect = sourceImage.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const cx = Math.max(0, Math.min(rect.width, e.clientX - rect.left));
    const cy = Math.max(0, Math.min(rect.height, e.clientY - rect.top));
    const bw = Math.abs(cx - start.x);
    const bh = Math.abs(cy - start.y);
    if (bw < 12 || bh < 10) return;

    const scaleX = sourceImage.naturalWidth / rect.width;
    const scaleY = sourceImage.naturalHeight / rect.height;
    const customRegion: Region = {
      x: Math.max(0, Math.floor(Math.min(start.x, cx) * scaleX)),
      y: Math.max(0, Math.floor(Math.min(start.y, cy) * scaleY)),
      width: Math.min(sourceImage.naturalWidth, Math.ceil(bw * scaleX)),
      height: Math.min(sourceImage.naturalHeight, Math.ceil(bh * scaleY)),
    };
    lines.unshift({ region: customRegion, words: "", confidence: 0 });
    void selectRegion(customRegion, "", true).then(() => {
      if (lines[0] && lines[0].region === customRegion) {
        lines[0].words = wordsInput.value.trim();
        renderLineBoxes();
      }
    });
  });

  // Intake controls: file picker, drag-drop, global clipboard paste, and 1-click sample
  chooseBtn.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => {
    const f = fileInput.files?.[0];
    if (f) void loadImageBlob(f, f.name);
    fileInput.value = "";
  });

  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.setAttribute("data-dragover", "true");
  });
  dropZone.addEventListener("dragleave", () => dropZone.setAttribute("data-dragover", "false"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.setAttribute("data-dragover", "false");
    const f = e.dataTransfer?.files?.[0];
    if (f) void loadImageBlob(f, f.name);
  });

  window.addEventListener("paste", (e) => {
    const items = e.clipboardData?.items;
    if (!items) return;
    for (const item of Array.from(items)) {
      if (item.type.startsWith("image/")) {
        const f = item.getAsFile();
        if (f) {
          e.preventDefault();
          void loadImageBlob(f, f.name || "pasted-wordmark.png");
          return;
        }
      }
    }
  });

  trySampleBtn.addEventListener("click", () => {
    trySampleBtn.disabled = true;
    void createSampleWordmarkBlob()
      .then((blob) => loadImageBlob(blob, "sample-wordmark.png"))
      .finally(() => { trySampleBtn.disabled = false; });
  });

  rematchBtn.addEventListener("click", () => { void matchFontsForActiveRegion(); });
  wordsInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      void matchFontsForActiveRegion();
    }
  });
  styleSelect.addEventListener("change", () => { void matchFontsForActiveRegion(); });
  rereadBtn.addEventListener("click", () => {
    if (activeRegion) void selectRegion(activeRegion, "", true);
  });

  overlaySlider.addEventListener("input", () => {
    overlayPct.textContent = `${overlaySlider.value}%`;
    const svgEl = overlaySvgHost.querySelector("svg");
    if (svgEl) svgEl.style.opacity = String(Number(overlaySlider.value) / 100);
  });

  diffToggle.addEventListener("click", () => {
    showDiff = !showDiff;
    diffToggle.setAttribute("aria-pressed", showDiff ? "true" : "false");
    renderActiveComparison();
  });

  autofitBtn.addEventListener("click", () => {
    const cand = rankedCandidates[selectedIdx];
    const words = wordsInput.value.trim();
    if (!cand || !cand.isVariable || !cand.axes.length || !activeRegion || !words) return;
    const result = autoFitAxes(cand.axes, cand.axisValues, (trialValues) => {
      const trialVar = formatAxisValues(trialValues);
      const trialCand: RankedCandidate = {
        ...cand,
        axisValues: trialValues,
        variations: trialVar,
      };
      return refitSingleCandidate(trialCand, words).fit.score;
    });
    cand.axisValues = result.values;
    cand.variations = result.variations;
    rankedCandidates[selectedIdx] = refitSingleCandidate(cand, words);
    renderAxisControls();
    renderMatchCards();
    renderActiveComparison();
    setStatus(
      result.improved
        ? `Auto-fitted ${cand.choice.family} axes (${Math.round(result.initialScore * 100)}% → ${Math.round(result.score * 100)}% ink overlap).`
        : `Axes are already at peak overlap (${Math.round(result.score * 100)}%).`,
    );
  });

  copyCssBtn.addEventListener("click", () => {
    const cand = rankedCandidates[selectedIdx];
    if (!cand) return;
    const snippet = formatGoogleCssSnippet(cand);
    void navigator.clipboard?.writeText(snippet).then(() => {
      copyCssBtn.textContent = "Copied CSS!";
      setTimeout(() => { copyCssBtn.textContent = "Copy Google Fonts CSS"; }, 1400);
    });
  });

  const buildExportWordmarkSvg = async (cand: RankedCandidate, words: string, embedFont: boolean): Promise<string> => {
    const rawSvg = buildStandaloneWordmarkSvg(activeRegion!, words, cand.colour, cand.fit, cand.variations);
    if (!embedFont) return rawSvg;
    try {
      return await embedSvgFonts(rawSvg, {
        google: new Set([cand.choice.family]),
        uploaded: null,
      });
    } catch {
      return rawSvg;
    }
  };

  downloadSvgBtn.addEventListener("click", () => {
    const cand = rankedCandidates[selectedIdx];
    const words = wordsInput.value.trim();
    if (!cand || !activeRegion || !words) return;
    const orig = downloadSvgBtn.textContent ?? "Download SVG wordmark";
    downloadSvgBtn.disabled = true;
    downloadSvgBtn.textContent = "Preparing SVG…";
    const base = sourceFilename.replace(/\.[^.]+$/, "") || "wordmark";
    const slug = cand.choice.family.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    void buildExportWordmarkSvg(cand, words, embedFontCheck.checked)
      .then((svg) => {
        saveSvg(document as unknown as DownloadDoc, svg, `${base}-${slug}.svg`);
      })
      .finally(() => {
        downloadSvgBtn.textContent = orig;
        downloadSvgBtn.disabled = false;
      });
  });

  downloadPngBtn.addEventListener("click", () => {
    const cand = rankedCandidates[selectedIdx];
    const words = wordsInput.value.trim();
    if (!cand || !activeRegion || !words) return;
    const orig = downloadPngBtn.textContent ?? "Download PNG";
    downloadPngBtn.disabled = true;
    downloadPngBtn.textContent = "Rendering PNG…";
    const base = sourceFilename.replace(/\.[^.]+$/, "") || "wordmark";
    const slug = cand.choice.family.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    const rawSvg = buildStandaloneWordmarkSvg(activeRegion, words, cand.colour, cand.fit, cand.variations);
    void svgToPng(
      rawSvg,
      2,
      {
        google: new Set([cand.choice.family]),
        uploaded: null,
      },
    )
      .then((blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `${base}-${slug}.png`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 10_000);
      })
      .finally(() => {
        downloadPngBtn.textContent = orig;
        downloadPngBtn.disabled = false;
      });
  });
}

if (typeof document !== "undefined" && typeof window !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => { void mountIdentifyFontPage(); }, { once: true });
  } else {
    void mountIdentifyFontPage();
  }
}
