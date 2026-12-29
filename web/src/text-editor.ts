import type { ConvertResult, LayerInfo } from "./protocol.js";
import type { FontSources } from "./png-export.js";
import type { FontHit } from "./fontid.js";
import { isOcrLanguageChoice, OCR_LANGUAGES, resolveOcrLanguage, suggestOcrLanguage } from "./ocr-language.js";
import type { OcrLanguage } from "./ocr-language.js";
import { assessTextFit, shiftCharacter } from "./letter-quality.js";
import { coverageForText } from "./google-coverage.js";
import type { GoogleCoverageIndex } from "./google-coverage.js";
import { catalogFace, localFontFallbacks, referenceWeights, withCurrentFace } from "./font-fallback.js";
import { arcFromFields, arcPath, arcStartOffset, arcToFields, cropLine, detectArc, detectStraight, findLineCandidates, fitFonts, fitOnArc, fitRotatedLine, fontFamily, lineLetterImage, lineOcrCanvas, onArcBand, onLineBand, regionTarget, renderArcDiffCanvas, renderDiffCanvas, rotatedLineOcrCanvas, rotatedTransform, unrollArc, unrollArcImage } from "./text-fit.js";
import type { Arc, ArcDetection, FontChoice, Region, TextFit, LineDetection, LineCandidate } from "./text-fit.js";
import { canvasToLuma, describeLineCrop, loadBundledVariableIndex } from "./crop-descriptors.js";
import { encodeQueryVector, rankVariableFonts } from "./variable-space.js";
import type { VariableFontEntry } from "./variable-space.js";
import { loadBundledStaticOflIndex, rankStaticOflFonts } from "./static-ofl-space.js";
import { autoFitAxes, defaultAxisValues, formatAxisValues, parseVariationValues, pickEditableAxes } from "./inline-axes.js";
import { buildFontHintText, buildFontLinkTag, upsertFontHintComment } from "./font-hints.js";
import { matchesCanvasColour, matchesLetterColour, replaceOutlines, transformedEllipseBounds } from "./svg-text-replacement.js";
import type { Bounds } from "./svg-text-replacement.js";

const SVG = "http://www.w3.org/2000/svg";
const ADOBE = "http://ns.adobe.com/AdobeIllustrator/10.0/";
const INK = "http://www.inkscape.org/namespaces/inkscape";
const XLINK = "http://www.w3.org/1999/xlink";
const SHAPES = "path[id],rect[id],circle[id],ellipse[id],polygon[id]";
// Candidates for "Find similar fonts"; only the ones installed on this device are tried.
const FONTS = ["Arial", "Arial Black", "Arial Narrow", "Helvetica", "Helvetica Neue", "Avenir", "Avenir Next",
  "Futura", "Gill Sans", "Optima", "Verdana", "Trebuchet MS", "Tahoma", "Impact", "Franklin Gothic Medium",
  "DIN Alternate", "DIN Condensed", "Georgia", "Times New Roman", "Baskerville", "Big Caslon", "Hoefler Text",
  "Palatino", "Didot", "Bodoni 72", "Iowan Old Style", "Charter", "Cochin", "Superclarendon", "Rockwell",
  "American Typewriter", "Copperplate", "Cooper Black", "Courier New", "Menlo", "Marker Felt", "Noteworthy",
  "Snell Roundhand", "Brush Script MT", "Segoe UI", "Calibri", "Cambria", "Constantia", "Bookman Old Style",
  "Century Schoolbook", "Roboto", "Open Sans", "Lato", "Montserrat", "Source Sans 3", "Merriweather",
  "Playfair Display", "Oswald", "DejaVu Sans", "DejaVu Serif", "Liberation Sans", "Liberation Serif",
  "Nimbus Sans", "Nimbus Roman", "URW Bookman", "C059", "P052", "serif", "sans-serif", "monospace"];
/** Four usable fonts are fitted first. A fifth shows there are more to compare. */
const FIRST_USABLE = 5;
/** Name each Adobe Fonts listing of a match, with its own link. */
function appendLinks(label: HTMLElement, links: { name: string; url: string }[]): void {
  links.forEach(({ name, url }, i) => {
    const link = label.ownerDocument.createElement("a");
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = name;
    label.append(i ? ", " : " Adobe Fonts: ", link);
  });
}
const RUN_FIELDS = ["words", "family", "weight", "font-style", "size", "tracking", "x", "baseline", "curve", "arc", "colour", "spacing"] as const;
interface Run {
  region: Region;
  fields: Record<(typeof RUN_FIELDS)[number], string> & { variations?: string; wordSpacing?: number; angle?: number; stretch?: number };
  embedded: boolean;
}
interface TextRevision {
  result: ConvertResult;
  runs: Map<string, Run>;
}
interface FoundLine {
  region: Region;
  words: string;
  confidence: number;
  fontHits?: Promise<FontHit[]>;
  suggestion?: string;
  proposal?: { fields: Run["fields"]; score: number; outlines: Set<string>; included: boolean; safe: boolean;
    alternatives: { fields: Run["fields"]; score: number; unrefinedScore: number }[];
    unrefinedScore: number; fontIndex: number; adjusted: boolean;
    detection: ArcDetection | null; straight: LineDetection | null };
}

function element(doc: Document, tag: string, attrs: Record<string, string> = {}) {
  const node = doc.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
  return node;
}

/** A cheap fingerprint of an image, to reuse the lines found in it after a re-conversion. */
function fingerprint(img: HTMLImageElement) {
  const canvas = img.ownerDocument.createElement("canvas");
  canvas.width = canvas.height = 12;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(img, 0, 0, 12, 12);
  return `${img.naturalWidth}x${img.naturalHeight}:` + Array.from(ctx.getImageData(0, 0, 12, 12).data, v => v >> 4).join("");
}

function overlap(a: Region, b: Region) {
  const ix = Math.max(0, Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x));
  const iy = Math.max(0, Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y));
  return ix * iy / Math.max(1, Math.min(a.width * a.height, b.width * b.height));
}

function contains(r: Region, box: Bounds) {
  return box.width + box.height > 0 && box.x >= r.x - 1 && box.y >= r.y - 1 &&
    box.x + box.width <= r.x + r.width + 1 && box.y + box.height <= r.y + r.height + 1;
}

function base64(buffer: ArrayBuffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(binary);
}

const VARIATION_RE = /^"[A-Za-z0-9 ]{4}" -?\d+(?:\.\d+)?(?:, "[A-Za-z0-9 ]{4}" -?\d+(?:\.\d+)?)*$/;
function sanitizeVariations(raw: string | null | undefined): string {
  const s = (raw ?? "").trim();
  return s && VARIATION_RE.test(s) ? s : "";
}
function variationAxisValue(variations: string, tag: string): number | null {
  const match = new RegExp(`"${tag}"\\s+(-?\\d+(?:\\.\\d+)?)`).exec(variations);
  if (!match) return null;
  const val = Number(match[1]);
  return Number.isFinite(val) ? val : null;
}
function formatAxisNum(value: number, span: number): string {
  return span >= 10 ? String(Math.round(value)) : value.toFixed(1);
}

export function textGroup(doc: Document, id: string, fields: Run["fields"]) {
  const words = fields.words.trim().replace(/\s+/g, " ");
  const wrapped = element(doc, "g", { id, "data-name": words });
  const textAttrs: Record<string, string> = { "data-name": "Live text", fill: fields.colour,
    "font-family": fields.family, "font-size": fields.size, "font-weight": fields.weight,
    "font-style": fields["font-style"] || "normal", "letter-spacing": fields.tracking, "font-kerning": "normal" };
  if (typeof fields.wordSpacing === "number" && Math.abs(fields.wordSpacing) > 0.01) {
    textAttrs["word-spacing"] = String(Math.round(fields.wordSpacing * 100) / 100);
  }
  if (typeof fields.stretch === "number" && fields.stretch >= 50 && fields.stretch <= 200) {
    textAttrs["font-stretch"] = `${fields.stretch}%`;
  }
  const cleanVar = sanitizeVariations(fields.variations);
  if (cleanVar) textAttrs.style = `font-variation-settings: ${cleanVar};`;
  const text = element(doc, "text", textAttrs);
  let run = text;
  const x = Number(fields.x), baseline = Number(fields.baseline);
  const arc = arcFromFields(Number(fields.curve), fields.arc);
  if (arc) {
    const pathId = `${id}-baseline`;
    const defs = element(doc, "defs");
    defs.append(element(doc, "path", { id: pathId, d: arcPath(arc) }));
    wrapped.append(defs);
    run = element(doc, "textPath", { href: `#${pathId}`,
      startOffset: String(Math.round(arcStartOffset(arc, x) * 100) / 100) });
    run.setAttributeNS(XLINK, "xlink:href", `#${pathId}`);
    text.append(run);
  } else {
    text.setAttribute("x", String(x));
    text.setAttribute("y", String(baseline));
    const xf = rotatedTransform(fields.angle, x, baseline);
    if (xf) text.setAttribute("transform", xf);
  }
  const spacing = fields.spacing.trim();
  if (spacing && /^-?\d+(?:\.\d+)?(?:[ ,]+-?\d+(?:\.\d+)?)*$/.test(spacing)) {
    const span = element(doc, "tspan", { dx: spacing.replaceAll(",", " ") });
    run.append(span);
    run = span;
  }
  run.textContent = words;
  wrapped.append(text);
  return wrapped;
}

/** Preserve the fitted instance and layout when preparing a bulk proposal. */
export function fieldsFromFit(words: string, colour: string, fit: TextFit, variations = ""): Run["fields"] {
  const n = (value: number) => String(Math.round(value * 100) / 100);
  return {
    words, family: fit.family, weight: fit.weight, "font-style": fit.style ?? "normal",
    size: n(fit.size), tracking: n(fit.tracking), x: n(fit.x), baseline: n(fit.baseline),
    curve: n(fit.curve ?? 0), arc: fit.arc ?? "", colour, spacing: fit.offsets.map(n).join(", "),
    ...(typeof fit.wordSpacing === "number" ? { wordSpacing: fit.wordSpacing } : {}),
    ...(typeof fit.stretch === "number" ? { stretch: fit.stretch } : {}),
    ...(variations ? { variations } : {}),
    ...(typeof fit.angle === "number" && Math.abs(fit.angle) >= 0.05 ? { angle: Math.round(fit.angle * 100) / 100 } : {}),
  };
}

/** Replace only the selected outline nodes, retaining the rest of the artwork. */
function insertTextGroup(doc: Document, id: string, fields: Run["fields"], ids: Set<string>,
  bounds: ReadonlyMap<string, Bounds>, measure: (group: Element) => Bounds | null, backgrounds: ReadonlySet<string>) {
  const group = textGroup(doc, id, fields);
  group.setAttribute("data-plate-text", "");
  group.setAttributeNS(INK, "inkscape:label", fields.words);
  return replaceOutlines(doc, group, ids, bounds, measure(group), backgrounds);
}

function layerTree(root: Element): LayerInfo[] {
  return Array.from(root.children).filter(node => node.localName !== "defs" && node.localName !== "style")
    .map((node, order) => ({
      name: node.getAttribute("data-name") || node.id || node.textContent?.trim() || node.localName,
      kind: node.getAttributeNS(ADOBE, "layer") === "yes" ? "layer" : node.localName === "g" ? "group" : "shape",
      order,
      ...(node.localName === "g" ? { children: layerTree(node) } : {}),
    }));
}

export class TextEditor {
  private root: ConvertResult | null = null;
  private region: Region | null = null;
  private drafts: TextRevision[] = [];
  private editing: string | null = null;
  private selected = new Set<string>();
  private generation = 0;
  private drawing = false;
  private corner: { x: number; y: number } | null = null;
  private overlay: SVGSVGElement | null = null;
  private resize: ResizeObserver;
  private font: { face: FontFace; data: ArrayBuffer; mime: string } | null = null;
  private fontLoad = 0;
  private ocrBusy = false;
  private alternateRead: { words: string; previous: string; generation: number; curveKey: string } | null = null;
  private fontSearch = 0;
  private googleFamilies = new Set<string>();
  private googleCategories = new Map<string, string>();
  private variableFamilies = new Set<string>();
  private variableFonts = new Map<string, VariableFontEntry>();
  private variationSettings = "";
  private activeAxesFamily = "";
  private wordSpacing = 0;
  private fittedStretch: number | undefined;
  private googleVariants = new Map<string, string[]>();
  private coverageIndex: Promise<GoogleCoverageIndex | null> | null = null;
  private finderWindow: Window | null = null;
  private detection: ArcDetection | null = null;
  /** The letters of a straight line, apart from other shapes in the box. */
  private straight: LineDetection | null = null;
  /** Lines of lettering PLATE found by itself, confirmed by reading them. */
  private found: FoundLine[] = [];
  private correcting: FoundLine | null = null;
  private character = 0;
  private foundKey = "";
  private scanning = 0;
  private lastCurve = 0;
  private readonly stop = new AbortController();
  private readonly imagePane: HTMLElement;
  private readonly svgPane: HTMLElement;

  constructor(private readonly shell: HTMLElement,
    private readonly update: (result: ConvertResult, edited: boolean) => void) {
    const doc = shell.ownerDocument;
    this.imagePane = doc.getElementById("source-preview")!;
    this.svgPane = doc.getElementById("svg-preview")!;
    const options = { signal: this.stop.signal };
    void fetch(new URL("./fonts/google-catalog.json", import.meta.url)).then(r => r.ok ? r.json() : [])
      .then((rows: { family: string; variants?: string[]; category?: string }[]) => {
        if (this.stop.signal.aborted) return;
        const list = doc.getElementById("google-font-families");
        for (const { family, variants, category } of rows) {
          this.googleFamilies.add(family);
          if (variants) this.googleVariants.set(family, variants);
          if (category) this.googleCategories.set(family, category);
          const option = doc.createElement("option");
          option.value = family;
          list?.append(option);
        }
        const params = new URLSearchParams(doc.defaultView?.location.search);
        const family = params.get("substitute");
        if (family && this.googleFamilies.has(family)) {
          this.chooseSubstitute(family, params.get("weight"), params.get("style"), params.get("variations"));
        }
      }).catch(() => {});
    void fetch(new URL("./fonts/variable/variable-index.json", import.meta.url))
      .then(r => r.ok ? r.json() as Promise<{ fonts?: VariableFontEntry[] }> : null)
      .then(meta => {
        if (this.stop.signal.aborted || !meta?.fonts) return;
        for (const f of meta.fonts) {
          this.variableFamilies.add(f.family.toLowerCase());
          this.variableFonts.set(f.family.toLowerCase(), f);
        }
        this.renderVariableAxes();
      }).catch(() => {});
    this.resize = new ResizeObserver(() => this.paint());
    this.resize.observe(this.imagePane);
    this.imagePane.addEventListener("load", () => this.paint(), { ...options, capture: true });
    this.imagePane.addEventListener("pointerdown", event => this.start(event), options);
    this.imagePane.addEventListener("pointermove", event => this.drag(event), options);
    this.imagePane.addEventListener("pointerup", event => this.end(event), options);
    this.imagePane.addEventListener("pointercancel", () => { this.corner = null; }, options);
    this.svgPane.addEventListener("click", event => {
      const target = event.target as Element;
      const group = target.closest("[data-plate-text]");
      if (group && this.drafts.at(-1)?.runs.has(group.id)) {
        this.edit(group.id);
        return;
      }
      if (!this.region || !this.shellOpen() || this.editing) return;
      const node = target.closest(SHAPES);
      if (!node || node.closest("defs")) return;
      if (this.selected.has(node.id)) this.selected.delete(node.id);
      else this.selected.add(node.id);
      this.mark();
    }, options);
    this.button("select").addEventListener("click", () => this.select(), options);
    this.button("select-all-outlines").addEventListener("click", () => {
      if (!this.region) return;
      const backgrounds = this.canvasBackgrounds();
      const bounds = this.artworkBounds();
      // Traced contours can extend a few pixels beyond the source canvas.
      const box = { x: this.region.x - 4, y: this.region.y - 4,
        width: this.region.width + 8, height: this.region.height + 8 };
      this.selected = new Set(Array.from(this.svgPane.querySelectorAll<SVGGraphicsElement>(SHAPES))
        .filter(node => !node.closest("defs, [data-plate-text]") && !backgrounds.has(node.id) &&
          contains(box, bounds.get(node.id) ?? node.getBBox())).map(node => node.id));
      this.mark();
      this.status("All shapes in the box are selected. Inspect the SVG preview and deselect any artwork before keeping the line.");
    }, options);
    this.button("ocr").addEventListener("click", () => void this.ocr(true), options);
    const language = this.shell.querySelector<HTMLSelectElement>("[data-ocr-language]")!;
    try {
      const saved = doc.defaultView?.localStorage.getItem("plate-ocr-language");
      if (saved && isOcrLanguageChoice(saved)) language.value = saved;
    } catch { /* Storage can be disabled. */ }
    language.addEventListener("change", () => this.languageChanged(), options);
    const openFontsToggle = this.shell.querySelector<HTMLInputElement>("[data-open-fonts-only]");
    if (openFontsToggle) {
      try {
        if (doc.defaultView?.localStorage.getItem("plate-open-fonts-only") === "1") {
          openFontsToggle.checked = true;
        }
      } catch { /* Storage can be disabled. */ }
      openFontsToggle.addEventListener("change", () => {
        try {
          doc.defaultView?.localStorage.setItem("plate-open-fonts-only", openFontsToggle.checked ? "1" : "0");
        } catch { /* Storage can be disabled. */ }
        this.status(openFontsToggle.checked
          ? "Using portable open fonts only (Google OFL)."
          : "Including local system fonts alongside Google OFL.");
      }, options);
    }
    this.shell.querySelector("[data-ocr-language-suggestion]")!.addEventListener("click", () => {
      const suggested = suggestOcrLanguage(this.words, this.readingLanguage);
      if (suggested) { language.value = suggested; this.languageChanged(); }
    }, options);
    this.button("use-ocr-alternate").addEventListener("click", () => this.useAlternateRead(), options);
    this.button("fit").addEventListener("click", () => this.fit(false), options);
    this.shell.querySelector("[data-auto-fit-axes]")?.addEventListener("click", () => void this.autoFitVariableAxes(), options);
    this.shell.querySelector("[data-reset-axes]")?.addEventListener("click", () => this.resetVariableAxes(), options);
    this.shell.querySelector("[data-open-variable-finder]")?.addEventListener("click", () => {
      const url = new URL("./variable-finder.html", import.meta.url);
      url.searchParams.set("font", this.family);
      url.searchParams.set("from", "editor");
      if (this.variationSettings) url.searchParams.set("variations", this.variationSettings);
      this.finderWindow = doc.defaultView?.open(url.href, "_blank") ?? null;
      if (!this.finderWindow) this.status("Allow pop-ups to open the variable font finder.");
    }, options);
    this.button("suggest").addEventListener("click", () => void this.findGoogleFonts(true), options);
    this.shell.querySelector("[data-compare-more-fonts]")?.addEventListener("click",
      () => void this.findGoogleFonts(true, true), options);
    this.button("substitutions").addEventListener("click", () => {
      const url = new URL("./substitutions.html", import.meta.url);
      url.searchParams.set("font", this.family);
      url.searchParams.set("from", "editor");
      this.finderWindow = doc.defaultView?.open(url.href, "_blank") ?? null;
      if (!this.finderWindow) this.status("Allow pop-ups to open the font finder.");
    }, options);
    doc.defaultView?.addEventListener("message", event => {
      if (event.origin !== doc.location.origin || event.source !== this.finderWindow) return;
      const data: unknown = event.data;
      if (!data || typeof data !== "object") return;
      const message = data as Record<string, unknown>;
      if (message.type !== "plate:substitute" || typeof message.family !== "string" ||
          !this.googleFamilies.has(message.family)) return;
      this.chooseSubstitute(message.family, typeof message.weight === "string" ? message.weight : null,
        typeof message.style === "string" ? message.style : null,
        typeof message.variations === "string" ? message.variations : null);
    }, options);
    this.button("apply").addEventListener("click", () => this.apply(), options);
    this.button("undo").addEventListener("click", () => this.undo(), options);
    this.button("accept-proposals").addEventListener("click", () => this.acceptProposals(), options);
    this.button("close-correction").addEventListener("click", () => this.closeCorrection(), options);
    this.button("use-corrected").addEventListener("click", () => {
      if (this.correcting?.proposal?.safe) this.correcting.proposal.included = true;
      this.closeCorrection();
    }, options);
    this.button("letter-left").addEventListener("click", () => this.shiftLetter(-1), options);
    this.button("letter-right").addEventListener("click", () => this.shiftLetter(1), options);
    this.button("letter-reset").addEventListener("click", () => {
      const proposal = this.correcting?.proposal;
      if (!proposal) return;
      proposal.fields.spacing = proposal.alternatives[proposal.fontIndex]!.fields.spacing;
      proposal.safe = this.canReplace(proposal.fields, proposal.outlines);
      proposal.adjusted = false;
      proposal.included = false;
      this.showReview();
    }, options);
    this.input("correction-font").addEventListener("change", () => {
      const proposal = this.correcting?.proposal;
      const index = Number(this.input("correction-font").value);
      const choice = proposal?.alternatives[index];
      if (!proposal || !choice) return;
      proposal.fields = { ...choice.fields };
      proposal.score = choice.score;
      proposal.unrefinedScore = choice.unrefinedScore;
      proposal.fontIndex = index;
      proposal.adjusted = false;
      proposal.safe = this.canReplace(proposal.fields, proposal.outlines);
      proposal.included = false;
      this.showReview();
    }, options);
    this.button("select-all-proposals").addEventListener("click", () => {
      for (const line of this.found) if (line.proposal?.safe && !this.keptRun(line.region)) line.proposal.included = true;
      this.showReview();
    }, options);
    this.input("compare").addEventListener("input", () => this.moveCompare(), options);
    const reviewDialog = this.shell.querySelector<HTMLDialogElement>("[data-review-dialog]")!;
    const reviewPanel = this.shell.querySelector<HTMLElement>("[data-reconstruction-review]")!;
    this.button("expand-review").addEventListener("click", () => {
      reviewDialog.append(reviewPanel);
      reviewDialog.showModal();
    }, options);
    this.button("close-review").addEventListener("click", () => reviewDialog.close(), options);
    reviewDialog.addEventListener("close", () => reviewDialog.before(reviewPanel), options);
    const picker = this.input("font-picker");
    for (const family of this.availableFonts()) {
      const option = doc.createElement("option");
      option.value = family;
      option.textContent = family;
      picker.append(option);
    }
    picker.value = this.family;
    picker.addEventListener("change", () => {
      if (!picker.value) return;
      this.fontSearch++;
      this.set("family", picker.value);
      this.variationSettings = "";
      this.wordSpacing = 0;
      this.fittedStretch = undefined;
      this.renderVariableAxes();
      if (this.region && this.words) this.fit(false, true);
      this.paint();
      this.controls();
    }, options);
    this.input("font-file").addEventListener("change", () => void this.loadFont(), options);
    this.input("family").addEventListener("input", () => { this.fontSearch++; this.syncFont(); this.renderVariableAxes(); }, options);
    this.input("family").addEventListener("change", () => {
      this.variationSettings = "";
      this.wordSpacing = 0;
      this.fittedStretch = undefined;
      this.renderVariableAxes();
      if (this.region && this.words && this.validFamily) void this.useTypedFont();
    }, options);
    this.input("words").addEventListener("change", () => {
      if (!this.editing && this.region && this.words && this.validFamily) {
        this.status("Text updated. Use Fit to original if you want to refit the current font.");
      }
    }, options);
    this.input("words").addEventListener("input", () => { this.fontSearch++; this.clearAlternateRead(); }, options);
    this.input("font-style").addEventListener("change", () => {
      this.fontSearch++;
      if (this.region && this.words) {
        if (this.googleFamilies.has(this.family)) void this.useTypedFont();
        else this.fit(false);
      }
    }, options);
    this.input("weight").addEventListener("change", () => {
      this.fontSearch++;
      if (this.region && this.words && this.validFamily) {
        if (this.googleFamilies.has(this.family)) void this.useTypedFont();
        else this.fit(false);
      }
    }, options);
    this.input("curve").addEventListener("input", () => this.curveChanged(), options);
    this.shell.querySelector("details")!.addEventListener("toggle", () => {
      if (!this.shellOpen()) this.finishDrawing();
      this.paint();
      this.mark();
      // Reading and font matching download large files, so they wait until someone opens the editor.
      if (this.shellOpen() && this.root) void this.scan();
    }, options);
    this.shell.addEventListener("input", () => {
      this.paint();
      this.controls();
    }, options);
  }

  private input(name: string) { return this.shell.querySelector<HTMLInputElement>(`[data-text="${name}"]`)!; }
  private button(name: string) { return this.shell.querySelector<HTMLButtonElement>(`[data-text="${name}"]`)!; }
  private shellOpen() { return this.shell.querySelector("details")!.open; }
  private image() { return this.imagePane.querySelector("img"); }
  /** Shown ahead of every status while working on a line PLATE moved to by itself. */
  private notice = "";
  private status(message: string) {
    this.shell.querySelector("[data-text-status]")!.textContent = this.notice ? `${this.notice} ${message}` : message;
  }
  private number(name: string) {
    const input = this.input(name);
    const value = input.valueAsNumber;
    return Number.isFinite(value) ? Math.max(Number(input.min || -10000), Math.min(Number(input.max || 10000), value)) : 0;
  }
  private set(name: string, value: number | string) {
    const input = this.input(name);
    const next = typeof value === "number" ? String(Math.round(value * 100) / 100) : value;
    if (name === "weight" && input instanceof HTMLSelectElement &&
      !Array.from(input.options).some(option => option.value === next)) {
      const option = input.ownerDocument.createElement("option");
      option.value = next;
      option.textContent = next;
      input.append(option);
    }
    input.value = next;
  }
  private get words() { return this.input("words").value.trim().replace(/\s+/g, " "); }
  private get readingLanguage(): OcrLanguage {
    const choice = this.shell.querySelector<HTMLSelectElement>("[data-ocr-language]")!.value;
    const locales = this.shell.ownerDocument.defaultView?.navigator.languages ?? [];
    return resolveOcrLanguage(isOcrLanguageChoice(choice) ? choice : "auto", locales);
  }
  private languageChanged() {
    try {
      const value = this.shell.querySelector<HTMLSelectElement>("[data-ocr-language]")!.value;
      this.shell.ownerDocument.defaultView?.localStorage.setItem("plate-ocr-language", value);
    } catch { /* Storage can be disabled. */ }
    this.clearAlternateRead();
    this.controls();
    if (this.region) {
      if (!this.ocrBusy) void this.ocr(true);
    } else {
      this.foundKey = "";
      void this.scan();
    }
  }
  private get family() { return this.input("family").value.trim(); }
  private get validFamily() { return /^[\p{L}\p{N} ._+-]{1,90}$/u.test(this.family); }
  /** The circle a curved run sits on, or null for a straight run. */
  private get arc(): Arc | null {
    const curve = this.number("curve");
    if (!curve) return null;
    const stored = arcFromFields(curve, this.input("arc").value);
    if (stored || !this.region) return stored;
    return arcFromFields(curve, `${this.region.x + this.region.width / 2},${this.number("baseline")},0,1`);
  }

  /**
   * Manual radius edits. Start X means the left edge for straight text but the
   * distance from the middle of the line for curved text, so convert it when
   * switching between the two, and keep the middle of the line in place.
   */
  private curveChanged() {
    const curve = this.number("curve"), before = this.lastCurve;
    this.lastCurve = curve;
    if (!this.region || Boolean(curve) === Boolean(before)) return;
    const middle = this.region.x + this.region.width / 2;
    if (curve) {
      if (!this.input("arc").value) this.set("arc", `${middle},${this.number("baseline")},0,1`);
      const px = Number(this.input("arc").value.split(",")[0]);
      this.set("x", this.number("x") - (Number.isFinite(px) ? px : middle));
    } else {
      const px = Number(this.input("arc").value.split(",")[0]);
      this.set("x", (Number.isFinite(px) ? px : middle) + this.number("x"));
    }
  }

  private setCurve(curve: number, arc: string) {
    this.set("curve", curve);
    this.set("arc", arc);
    this.lastCurve = this.number("curve");
  }

  reset(result: ConvertResult | null) {
    this.correcting = null;
    this.generation++;
    this.notice = "";
    this.root = result;
    this.region = null;
    this.drafts = [];
    this.editing = null;
    this.selected.clear();
    this.finishDrawing();
    this.shell.hidden = !result;
    this.set("words", "");
    this.setCurve(0, "");
    this.detection = null;
    this.straight = null;
    this.clearSuggestions();
    this.paint();
    this.mark();
    this.showRuns();
    if (!result) {
      this.scanning++;
      this.found = [];
      this.foundKey = "";
      this.shell.querySelector<HTMLElement>("[data-reconstruction-progress]")!.hidden = true;
    }
    this.showProposals();
    this.showReview();
    this.status("");
    if (result && this.shellOpen()) void this.scan();
  }

  /**
   * Persist external layer edits (hide/show, recolor, delete/restore) into the
   * active artwork snapshot without discarding detected text proposals or kept runs.
   */
  syncArtworkSvg(svg: string): void {
    const top = this.drafts.at(-1);
    if (top) {
      top.result = { ...top.result, svg };
    } else if (this.root) {
      this.root = { ...this.root, svg };
    }
  }

  /**
   * Finds the lines of lettering in the source and reads each one, keeping those
   * that read as words. They are shown as boxes in Source to click.
   */
  private async scan() {
    const img = this.image();
    if (!img) return;
    if (!img.complete || !img.naturalWidth) {
      img.addEventListener("load", () => void this.scan(), { once: true, signal: this.stop.signal });
      return;
    }
    const key = `${fingerprint(img)}|${this.readingLanguage}`;
    if (key === this.foundKey) {
      for (const line of this.found) if (line.proposal) {
        line.proposal.outlines = this.selectionFor(line.region, line.proposal.detection, line.proposal.straight);
      }
      this.paint(); this.showProposals(); this.showReview(); return;
    }
    const ticket = ++this.scanning;
    this.foundKey = key;
    this.found = [];
    this.shell.querySelector<HTMLElement>("[data-reconstruction-progress]")!.hidden = true;
    this.showProposals();
    this.showReview();
    let candidates: LineCandidate[];
    try { candidates = findLineCandidates(img); } catch { return; }
    const strips: { candidate: LineCandidate; canvas: HTMLCanvasElement }[] = [];
    for (const candidate of candidates) {
      const canvas = this.readable(img, candidate.region);
      if (canvas) strips.push({ candidate, canvas });
    }
    if (!strips.length) return;
    if (!this.region) this.status("Looking for lettering in your image…");
    try {
      const { readLines } = await import("./text-ocr.js");
      const results = await readLines(strips.map(s => s.canvas), "single", this.readingLanguage);
      if (ticket !== this.scanning || key !== this.foundKey) return;
      this.found = strips.flatMap(({ candidate }, i) => {
        const { words, confidence } = results[i]!;
        const letters = words.replace(/[^\p{L}\p{N}]/gu, "").length;
        // Rays, dashes and ornaments read as a few stray characters, if anything.
        const plausible = letters >= 2 && letters >= 0.5 * candidate.pieces && letters <= 2.5 * candidate.pieces &&
          confidence >= (candidate.uniform ? 88 : 50);
        return plausible ? [{ region: candidate.region, words: words.slice(0, 140), confidence }] : [];
      }).sort((a, b) => a.region.y - b.region.y || a.region.x - b.region.x);
    } catch {
      return;
    }
    this.paint();
    this.prepareProposals(img, ticket);
    if (!this.region && this.found.length) {
      this.status(`Found ${this.found.length} ${this.found.length === 1 ? "line" : "lines"} of lettering. ` +
        "Click one in Source to start, or draw a box around anything it missed.");
    } else if (!this.region) this.status("");
  }

  /** Identify each detected line in the background, one inference at a time. */
  private prepareProposals(img: HTMLImageElement, ticket: number) {
    this.showProposals();
    if (!this.found.length) return;
    const progress = this.shell.querySelector<HTMLElement>("[data-reconstruction-progress]")!;
    const total = this.found.length;
    let completed = 0;
    progress.hidden = false;
    progress.textContent = `Fitting detected lines 0 of ${total}…`;
    const ready = fetch(new URL("./fonts/fontid/available.json", import.meta.url))
      .then(r => r.ok ? r.json() as Promise<{ available: boolean }> : { available: false })
      .then(async state => state.available ? import(/* @vite-ignore */ new URL("./fontid.js", import.meta.url).href) as
        Promise<typeof import("./fontid.js")> : null).catch(() => null);
    let previous = Promise.resolve();
    for (const line of this.found) {
      const usable = this.fontFamiliesFor(line.words);
      line.fontHits = previous.then(async () => {
        const module = await ready;
        if (!module || ticket !== this.scanning) return [];
        const canvas = this.fontCanvas(img, line.region);
        return canvas ? module.identify(canvas, await usable, FIRST_USABLE, line.words, this.readingLanguage) : [];
      }).catch(() => []);
      previous = line.fontHits.then(async hits => {
        if (ticket !== this.scanning) return;
        const families = await usable;
        line.suggestion = hits.find(hit => families.has(hit.family_name))?.family_name ?? "";
        this.showProposals();
        await new Promise(resolve => setTimeout(resolve, 0));
        let faces = await this.loadChoices(hits, 4, line.words);
        if (ticket !== this.scanning) return;
        let presetByFamily = new Map<string, Record<string, number>>();
        const topIsUsable = hits.length > 0 && families.has(hits[0]!.family_name);
        if (!topIsUsable || faces.length < 3) {
          const canvas = this.fontCanvas(img, line.region);
          if (canvas) {
            const geo = await this.geometryOflChoices(canvas, line.words, "normal", 2, 2, () => ticket === this.scanning);
            if (ticket !== this.scanning) return;
            faces = this.mergeFontChoices(faces, geo.choices);
            presetByFamily = geo.presetByFamily;
          }
        }
        const fallback = this.openFontsOnly
          ? []
          : this.availableFonts().slice(0, 6).flatMap(family =>
            ["400", "700"].map(weight => ({ family, weight })));
        this.fitProposal(img, line, faces.length ? faces : fallback, presetByFamily);
        if (line.proposal) line.suggestion = line.proposal.fields.family;
        this.showProposals();
        this.showReview();
      }).catch(() => { if (ticket === this.scanning) this.showReview(); }).then(() => {
        if (ticket !== this.scanning) return;
        completed++;
        progress.textContent = `Fitting detected lines ${completed} of ${total}…`;
        progress.hidden = completed === total;
      });
    }
  }

  private fontCanvas(image: HTMLImageElement, region: Region) {
    const arc = detectArc(image, region);
    if (arc) return unrollArcImage(image, region, arc);
    const straight = detectStraight(image, region);
    return straight ? lineLetterImage(image, region, straight) : cropLine(image, region, 1024).canvas;
  }

  private async loadCoverage(words: string): Promise<GoogleCoverageIndex | null> {
    if (words && !this.coverageIndex) {
      this.coverageIndex = fetch(new URL("./fonts/google-coverage.json", import.meta.url))
        .then(r => r.ok ? r.json() as Promise<GoogleCoverageIndex> : null)
        .then(index => index?.version === 1 ? index : null).catch(() => null);
    }
    return words ? await this.coverageIndex : null;
  }

  private get openFontsOnly(): boolean {
    return Boolean(this.shell.querySelector<HTMLInputElement>("[data-open-fonts-only]")?.checked);
  }

  private async fontFamiliesFor(words: string): Promise<Set<string>> {
    const coverage = await this.loadCoverage(words);
    const installed = this.openFontsOnly ? [] : this.availableFonts();
    return new Set([...installed, ...Array.from(this.googleFamilies).filter(family =>
      coverageForText(coverage?.families[family], words, coverage?.unicode_families?.[family]) !== "missing")]);
  }

  private async loadChoices(candidates: FontHit[], limit = 4, words = ""): Promise<FontChoice[]> {
    const installed = this.openFontsOnly
      ? new Set<string>()
      : new Set(candidates.map(hit => hit.family_name).filter(family => this.installed(family)));
    const coverage = await this.loadCoverage(words);
    const usable = (hit: FontHit) => installed.has(hit.family_name) ||
      (this.googleFamilies.has(hit.family_name) &&
        coverageForText(coverage?.families[hit.family_name], words,
          coverage?.unicode_families?.[hit.family_name]) !== "missing");
    const { loadGoogleFace } = await import("./google-fonts.js");
    const choices = candidates.filter(usable).slice(0, limit).flatMap(hit => {
      if (hit.reference) {
        return referenceWeights(this.googleVariants.get(hit.family_name))
          .map(weight => ({ family: hit.family_name, weight, style: "normal" as const }));
      }
      const name = hit.style_name.toLowerCase();
      const weight = /black|heavy/.test(name) ? "900" : /extra.?bold/.test(name) ? "800" :
        /semi.?bold/.test(name) ? "600" : /bold/.test(name) ? "700" :
        /medium/.test(name) ? "500" : /light/.test(name) ? "300" : "400";
      const style = /italic|oblique/.test(name) ? "italic" : "normal";
      return [{ family: hit.family_name, ...catalogFace(this.googleVariants.get(hit.family_name), weight, style) }];
    });
    const loaded = await Promise.all(choices.map(async (face: FontChoice) => {
      if (installed.has(face.family)) return face;
      try { await loadGoogleFace(face); return face; } catch { return null; }
    }));
    return loaded.filter((face): face is FontChoice => face !== null);
  }

  private selectionFor(region: Region, detection: ArcDetection | null, straight: LineDetection | null) {
    const ids = new Set<string>();
    const colour = detection?.colour ?? straight?.colour;
    const bounds = this.artworkBounds();
    for (const node of this.svgPane.querySelectorAll<SVGGraphicsElement>(SHAPES)) {
      if (node.closest("defs, [data-plate-text]")) continue;
      if (!colour || !matchesLetterColour(getComputedStyle(node).fill, colour)) continue;
      const box = bounds.get(node.id) ?? node.getBBox();
      // Curved glyphs can extend slightly past the rectangular selection.
      // Admit a small overhang only when the glyph centre is inside it.
      const pad = detection ? Math.min(12, Math.max(2, region.height * .04)) : 0;
      const padded = { x: region.x - pad, y: region.y - pad,
        width: region.width + 2 * pad, height: region.height + 2 * pad };
      const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
      if (!contains(padded, box) || (pad > 0 && (cx < region.x || cy < region.y ||
        cx > region.x + region.width || cy > region.y + region.height))) continue;
      if (detection ? onArcBand(detection.arc, detection.height, detection.span, box) :
        straight ? onLineBand(straight, box) : true) ids.add(node.id);
    }
    // A monochrome trace may represent counters as white objects painted over
    // filled letters. Include only white objects strictly enclosed in a
    // selected silhouette on a white canvas.
    const shapes = Array.from(this.svgPane.querySelectorAll<SVGGeometryElement>(SHAPES))
      .filter(node => !node.closest("defs, [data-plate-text]"));
    const whiteCorners = this.whiteCanvas();
    if (whiteCorners) {
        const letters = shapes.filter(node => ids.has(node.id));
        for (const node of shapes) {
          if (ids.has(node.id) || getComputedStyle(node).fill !== "rgb(255, 255, 255)" ||
            node.closest("[transform]")) continue;
          const b = node.getBBox();
          if (!b.width || !b.height) continue;
          const enclosing = letters.some(letter => {
            if (letter.closest("[transform]")) return false;
            const a = letter.getBBox();
            if (b.x <= a.x || b.y <= a.y || b.x + b.width >= a.x + a.width || b.y + b.height >= a.y + a.height) return false;
            let samples = 0;
            for (let y = 0; y < 17; y++) for (let x = 0; x < 17; x++) {
              const p = new DOMPoint(b.x + b.width * (x + .5) / 17, b.y + b.height * (y + .5) / 17);
              if (!node.isPointInFill(p)) continue;
              samples++;
              if (!letter.isPointInFill(p)) return false;
            }
            return samples >= 3;
          });
          if (enclosing) ids.add(node.id);
        }
    }
    return ids;
  }

  private whiteCanvas() {
    const image = this.image();
    const pixel = this.shell.ownerDocument.createElement("canvas");
    pixel.width = pixel.height = 1;
    const ctx = pixel.getContext("2d", { willReadFrequently: true });
    const whiteCorners = image?.naturalWidth && ctx && [
      [0, 0], [image.naturalWidth - 1, 0],
      [0, image.naturalHeight - 1], [image.naturalWidth - 1, image.naturalHeight - 1],
    ].every(([x, y]) => {
      ctx.clearRect(0, 0, 1, 1);
      ctx.drawImage(image, x!, y!, 1, 1, 0, 0, 1, 1);
      const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
      return r! >= 245 && g! >= 245 && b! >= 245 && a! >= 250;
    });
    return Boolean(whiteCorners);
  }

  private canvasBackgrounds() {
    const result = new Set<string>();
    // Traces can paint the canvas colour over filled letter silhouettes
    // to form counters. Keep those shapes below the replacement text.
    const image = this.image();
    const pixel = this.shell.ownerDocument.createElement("canvas");
    pixel.width = pixel.height = 1;
    const ctx = pixel.getContext("2d", { willReadFrequently: true });
    if (!image?.naturalWidth || !ctx) return result;
    const corners = [[0, 0], [image.naturalWidth - 1, 0],
      [0, image.naturalHeight - 1], [image.naturalWidth - 1, image.naturalHeight - 1]].map(([x, y]) => {
      ctx.clearRect(0, 0, 1, 1);
      ctx.drawImage(image, x!, y!, 1, 1, 0, 0, 1, 1);
      return Array.from(ctx.getImageData(0, 0, 1, 1).data);
    });
    const colour = corners[0]!;
    if (corners.some(c => c[3]! < 250 || Math.hypot(...[0, 1, 2].map(i => c[i]! - colour[i]!)) > 12)) return result;
    for (const node of this.svgPane.querySelectorAll<SVGGraphicsElement>(SHAPES)) {
      if (node.closest("defs, [data-plate-text]")) continue;
      const style = getComputedStyle(node);
      if (!matchesCanvasColour(style.fill, colour) || Number(style.fillOpacity) !== 1) continue;
      if (style.stroke !== "none" && !matchesCanvasColour(style.stroke, colour) ||
        style.filter !== "none" || style.clipPath !== "none" || style.maskImage !== "none") continue;
      let opaque = true;
      for (let ancestor: Element | null = node; ancestor && ancestor !== this.svgPane; ancestor = ancestor.parentElement) {
        if (Number(getComputedStyle(ancestor).opacity) !== 1) { opaque = false; break; }
      }
      if (opaque) result.add(node.id);
    }
    return result;
  }

  /** Measure painted objects in root SVG coordinates before editing the XML copy. */
  private artworkBounds() {
    const bounds = new Map<string, Bounds>();
    const root = this.svgPane.querySelector("svg");
    const screen = root?.getScreenCTM();
    if (!screen) return bounds;
    const inverse = screen.inverse();
    for (const node of this.svgPane.querySelectorAll<SVGGraphicsElement>(
      "path[id],rect[id],circle[id],ellipse[id],polygon[id],polyline[id],line[id],text[id],image[id],use[id]")) {
      if (node.closest("defs,clipPath,mask,pattern,symbol")) continue;
      try {
        const box = node.getBBox(), matrix = node.getScreenCTM();
        if (!matrix) continue;
        const transform = inverse.multiply(matrix);
        if (node.localName === "ellipse" || node.localName === "circle") {
          const ellipse = transformedEllipseBounds(box, transform);
          const pad = (parseFloat(getComputedStyle(node).strokeWidth) || 0) *
            Math.max(Math.hypot(transform.a, transform.b), Math.hypot(transform.c, transform.d)) / 2;
          bounds.set(node.id, { x: ellipse.x - pad, y: ellipse.y - pad,
            width: ellipse.width + 2 * pad, height: ellipse.height + 2 * pad });
          continue;
        }
        const points = [[box.x, box.y], [box.x + box.width, box.y],
          [box.x, box.y + box.height], [box.x + box.width, box.y + box.height]]
          .map(([x, y]) => new DOMPoint(x, y).matrixTransform(transform));
        const pad = (parseFloat(getComputedStyle(node).strokeWidth) || 0) *
          Math.max(Math.hypot(transform.a, transform.b), Math.hypot(transform.c, transform.d)) / 2;
        const x = Math.min(...points.map(p => p.x)) - pad, y = Math.min(...points.map(p => p.y)) - pad;
        bounds.set(node.id, { x, y, width: Math.max(...points.map(p => p.x)) + pad - x,
          height: Math.max(...points.map(p => p.y)) + pad - y });
      } catch { /* Unknown geometry remains unsafe to reorder. */ }
    }
    return bounds;
  }

  private measureTextGroup(group: Element): Bounds | null {
    const root = this.svgPane.querySelector("svg");
    if (!root) return null;
    const copy = root.ownerDocument.importNode(group, true) as SVGGElement;
    copy.setAttribute("visibility", "hidden");
    root.append(copy);
    try {
      const b = copy.getBBox();
      return b.width && b.height ? { x: b.x, y: b.y, width: b.width, height: b.height } : null;
    } catch { return null; }
    finally { copy.remove(); }
  }

  private fitProposal(
    image: HTMLImageElement,
    line: FoundLine,
    choices: FontChoice[],
    presetByFamily?: Map<string, Record<string, number>>,
  ) {
    if (!choices.length || !line.words) return;
    const detection = detectArc(image, line.region);
    const straight = detection ? null : detectStraight(image, line.region);
    let fits: TextFit[], colour: string;
    if (detection) {
      const ranked = fitOnArc(image.ownerDocument, line.region, detection.target, detection.arc, detection, line.words, choices, true);
      fits = fitOnArc(image.ownerDocument, line.region, detection.target, detection.arc, detection, line.words, (ranked.length ? ranked : choices).slice(0, 4));
      colour = detection.colour;
    } else if (straight && Math.abs(straight.angle) >= 1.5) {
      const result = fitRotatedLine(image, line.region, line.words, choices, straight);
      fits = result.fits;
      colour = straight.colour || result.colour;
    } else {
      const result = fitFonts(image, line.region, line.words, choices, straight?.target, straight?.colour);
      fits = result.fits;
      colour = straight?.colour ?? result.colour;
      if ((fits[0]?.score ?? 0) < .8) {
        const fallback = this.openFontsOnly
          ? []
          : localFontFallbacks(choices, this.availableFonts(), fits[0]?.score ?? 0);
        if (fallback.length) {
          const extra = fitFonts(image, line.region, line.words, fallback, straight?.target, straight?.colour);
          fits = [...fits, ...extra.fits].sort((a, b) => b.score - a.score);
        }
      }
    }
    const best = fits[0];
    if (!best) return;
    const outlines = this.selectionFor(line.region, detection, straight);
    if (!outlines.size) return;
    const seen = new Set<string>();
    const alternatives = fits.filter(fit => {
      const key = `${fit.family}|${fit.weight}|${fit.style ?? "normal"}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    }).slice(0, 4).map(fit => {
      const variations = fit.variations || (presetByFamily ? this.variationsForChoice(fit, presetByFamily) : "");
      return {
        fields: fieldsFromFit(line.words, colour, fit, variations),
        score: fit.score,
        unrefinedScore: fit.unrefinedScore ?? fit.score,
      };
    });
    const first = alternatives[0]!;
    const quality = assessTextFit(best.score, line.confidence, outlines.size, line.words);
    const safe = this.canReplace(first.fields, outlines);
    line.proposal = { fields: { ...first.fields }, score: best.score, outlines, included: quality.eligible && safe, safe,
      alternatives, unrefinedScore: first.unrefinedScore, fontIndex: 0, adjusted: false, detection, straight };
  }

  private canReplace(fields: Run["fields"], outlines: ReadonlySet<string>) {
    const current = this.rendered();
    if (!current) return false;
    const doc = new DOMParser().parseFromString(current.svg, "image/svg+xml");
    const group = textGroup(doc, "plate-safety-check", fields);
    return replaceOutlines(doc, group, outlines, this.artworkBounds(), this.measureTextGroup(group), this.canvasBackgrounds());
  }

  private showProposals() {
    const list = this.shell.querySelector("[data-found-proposals]")!;
    list.replaceChildren();
    for (const line of this.found) {
      if (this.keptRun(line.region)) continue;
      const button = this.shell.ownerDocument.createElement("button");
      button.type = "button";
      const font = line.suggestion ? ` · ${line.suggestion}` : "";
      button.textContent = `Review “${line.words}”${font}`;
      button.addEventListener("click", () => this.pick(line));
      list.append(button);
    }
  }

  /** Build a non-destructive preview from the same outline ownership used on apply. */
  private reviewDocument(previewCorrection = false) {
    const current = this.rendered();
    if (!current) return null;
    const doc = new DOMParser().parseFromString(current.svg, "image/svg+xml");
    const runs = new Map(this.drafts.at(-1)?.runs);
    const bounds = this.artworkBounds();
    const backgrounds = this.canvasBackgrounds();
    const used = new Set<string>();
    let count = 0;
    let rejected = 0;
    for (const [index, line] of this.found.entries()) {
      const proposal = line.proposal;
      if (!proposal || (!proposal.included && !(previewCorrection && this.correcting === line)) ||
        this.keptRun(line.region) || [...proposal.outlines].some(id => used.has(id))) continue;
      if ([...proposal.outlines].some(id => !doc.getElementById(id))) continue;
      let id = `plate-auto-text-${index + 1}`;
      while (doc.getElementById(id) || doc.getElementById(`${id}-baseline`)) id += "-run";
      if (!insertTextGroup(doc, id, proposal.fields, proposal.outlines, bounds, group => this.measureTextGroup(group), backgrounds)) {
        rejected++; continue;
      }
      for (const outline of proposal.outlines) used.add(outline);
      runs.set(id, { region: line.region, fields: proposal.fields, embedded: false });
      count++;
    }
    return { doc, runs, count, rejected, current };
  }

  private moveCompare() {
    const host = this.shell.querySelector<HTMLElement>("[data-reconstruction-svg]")!;
    host.style.clipPath = `inset(0 0 0 ${this.number("compare")}%)`;
    this.input("compare").setAttribute("aria-valuetext", `${this.number("compare")}% source`);
  }

  private closeCorrection() {
    this.correcting = null;
    this.showReview();
  }

  private shiftLetter(direction: number) {
    const proposal = this.correcting?.proposal;
    if (!proposal || !/^[\x20-\x7e]+$/.test(proposal.fields.words)) return;
    const step = Math.max(.1, Number(proposal.fields.size) * .01);
    proposal.fields.spacing = shiftCharacter(proposal.fields.words, proposal.fields.spacing, this.character, direction * step);
    proposal.safe = this.canReplace(proposal.fields, proposal.outlines);
    proposal.adjusted = true;
    proposal.included = false;
    this.showReview();
  }

  private showCorrection() {
    const section = this.shell.querySelector<HTMLElement>("[data-letter-correction]")!;
    const line = this.correcting;
    const proposal = line?.proposal;
    section.hidden = !proposal;
    if (!line || !proposal) return;
    const doc = this.shell.ownerDocument;
    section.querySelector("[data-correction-title]")!.textContent = `Adjust “${line.words}”`;
    const picker = this.shell.querySelector<HTMLSelectElement>('[data-text="correction-font"]')!;
    if (picker.options.length !== proposal.alternatives.length ||
      Array.from(picker.options).some((option, i) => option.textContent !==
        `${proposal.alternatives[i]!.fields.family} · ${proposal.alternatives[i]!.fields.weight} · ${proposal.alternatives[i]!.fields["font-style"]}`)) {
      picker.replaceChildren(...proposal.alternatives.map((choice, i) => {
        const option = doc.createElement("option");
        option.value = String(i);
        option.textContent = `${choice.fields.family} · ${choice.fields.weight} · ${choice.fields["font-style"]}`;
        return option;
      }));
    }
    picker.value = String(proposal.fontIndex);
    const choices = section.querySelector<HTMLElement>("[data-letter-choices]")!;
    const words = proposal.fields.words;
    const supported = /^[\x20-\x7e]+$/.test(words);
    if (choices.dataset.words !== words) {
      choices.dataset.words = words;
      choices.replaceChildren();
      if (supported) Array.from(words).forEach((letter, i) => {
        const button = doc.createElement("button");
        button.type = "button";
        button.textContent = letter === " " ? "␣" : letter;
        button.setAttribute("aria-label", `Character ${i + 1}: ${letter === " " ? "space" : letter}`);
        button.addEventListener("click", () => { this.character = i; this.showCorrection(); });
        choices.append(button);
      });
    }
    for (const [i, button] of Array.from(choices.querySelectorAll("button")).entries()) {
      button.setAttribute("aria-pressed", String(i === this.character));
    }
    this.button("letter-left").disabled = !supported;
    this.button("letter-right").disabled = !supported;
    this.button("letter-reset").disabled = !proposal.adjusted;
    this.button("use-corrected").disabled = !proposal.safe;
    const step = Math.round(Math.max(.1, Number(proposal.fields.size) * .01) * 100) / 100;
    section.querySelector("[data-correction-hint]")!.textContent = supported
      ? `Select a character and nudge it by ${step} SVG units. Other characters stay in place.`
      : "Character nudging is available for basic Latin text. You can still choose a font.";
  }

  private showReview(rebuildLines = true) {
    const panel = this.shell.querySelector<HTMLElement>("[data-reconstruction-review]")!;
    const lines = this.found.filter(line => line.proposal && !this.keptRun(line.region));
    const image = this.image();
    panel.hidden = !lines.length || !image?.naturalWidth || !this.rendered();
    if (panel.hidden || !image) {
      this.correcting = null;
      this.shell.querySelector<HTMLElement>("[data-letter-correction]")!.hidden = true;
      const dialog = this.shell.querySelector<HTMLDialogElement>("[data-review-dialog]")!;
      if (dialog.open) dialog.close();
      return;
    }
    const doc = this.shell.ownerDocument;
    if (this.correcting && !lines.includes(this.correcting)) this.correcting = null;
    const source = panel.querySelector<HTMLImageElement>("[data-reconstruction-source]")!;
    if (source.src !== image.src) source.src = image.src;
    const stage = panel.querySelector<HTMLElement>(".reconstruction-stage")!;
    stage.style.aspectRatio = `${image.naturalWidth} / ${image.naturalHeight}`;
    stage.style.setProperty("--image-ratio", String(image.naturalWidth / image.naturalHeight));
    if (rebuildLines) {
      const list = panel.querySelector("[data-reconstruction-lines]")!;
      list.replaceChildren();
      for (const line of lines) {
        const proposal = line.proposal!;
        const row = doc.createElement("div");
        row.className = "reconstruction-line";
        const label = doc.createElement("label");
        const check = doc.createElement("input");
        check.type = "checkbox";
        check.checked = proposal.included;
        check.disabled = !proposal.safe;
        check.addEventListener("change", () => {
          proposal.included = check.checked;
          this.showReview(false);
        });
        const score = Math.floor(proposal.score * 100);
        const quality = assessTextFit(proposal.score, line.confidence, proposal.outlines.size, line.words);
        const warning = !proposal.safe ? " · Artwork overlaps this selection, review outlines manually" :
          proposal.adjusted ? " · Spacing adjusted, review needed" :
          quality.eligible ? "" : ` · Review suggested (${quality.reasons.join(", ")})`;
        label.dataset.fitOverlap = String(proposal.score);
        label.dataset.unrefinedOverlap = String(proposal.unrefinedScore);
        const gain = Math.max(0, (proposal.score - proposal.unrefinedScore) * 100);
        label.title = `Estimated overlap before manual adjustments. Automatic spacing gain: ${gain.toFixed(1)} percentage points.`;
        label.append(check, doc.createTextNode(`“${line.words}” · ${proposal.fields.family} · ${score}% estimated ink overlap${warning}`));
        const adjust = doc.createElement("button");
        adjust.type = "button";
        adjust.textContent = "Preview / adjust";
        adjust.addEventListener("click", () => {
          this.correcting = line;
          this.character = 0;
          this.showReview();
        });
        row.append(label, adjust);
        list.append(row);
      }
    }
    this.showCorrection();
    const host = panel.querySelector<HTMLElement>("[data-reconstruction-svg]")!;
    const shadow = host.shadowRoot ?? host.attachShadow({ mode: "open" });
    const style = doc.createElement("style");
    style.textContent = ":host{display:block;background:white}svg{display:block;width:100%;height:100%}";
    const review = this.reviewDocument(true);
    if (review) shadow.replaceChildren(style, doc.importNode(review.doc.documentElement, true));
    this.button("accept-proposals").disabled = !review?.count || Boolean(this.correcting && !this.correcting.proposal?.included);
    this.moveCompare();
  }

  private acceptProposals() {
    const review = this.reviewDocument();
    if (!review?.count) {
      if (review?.rejected) this.status("Selected outlines cross other artwork. Review a smaller run or keep the outlines.");
      return;
    }
    this.updateFontHints(review.doc, review.runs);
    const result = { ...review.current, svg: new XMLSerializer().serializeToString(review.doc),
      layers: layerTree(review.doc.documentElement) };
    this.drafts.push({ result, runs: review.runs });
    this.generation++;
    this.fontSearch++;
    this.notice = "";
    this.region = null;
    this.editing = null;
    this.selected.clear();
    this.update(result, true);
    this.mark();
    this.paint();
    this.showRuns();
    this.showProposals();
    this.showReview();
    const dialog = this.shell.querySelector<HTMLDialogElement>("[data-review-dialog]")!;
    if (dialog.open && this.shell.querySelector<HTMLElement>("[data-reconstruction-review]")!.hidden) dialog.close();
    this.status(`Applied ${review.count} ${review.count === 1 ? "line" : "lines"} as editable text. Undo text edit restores the outlines.`);
  }

  /** A straightened, letters-only image of the line in a region, for reading. */
  private readable(img: HTMLImageElement, region: Region): HTMLCanvasElement | null {
    try {
      const arc = detectArc(img, region);
      if (arc) return unrollArc(img.ownerDocument, region, arc);
      const line = detectStraight(img, region);
      if (!line) return null;
      return Math.abs(line.angle) >= 1.5
        ? rotatedLineOcrCanvas(img, region, line)
        : lineOcrCanvas(img, region, line.target, line.colour);
    } catch {
      return null;
    }
  }

  /** The kept text run that a region corresponds to, if any. */
  private keptRun(region: Region): string | null {
    for (const [id, run] of this.drafts.at(-1)?.runs ?? []) if (overlap(run.region, region) > 0.5) return id;
    return null;
  }

  private candidateAt(pt: { x: number; y: number }) {
    let best: FoundLine | null = null;
    for (const c of this.found) {
      const r = c.region;
      if (pt.x < r.x || pt.y < r.y || pt.x > r.x + r.width || pt.y > r.y + r.height) continue;
      if (!best || r.width * r.height < best.region.width * best.region.height) best = c;
    }
    return best;
  }

  private pick(c: FoundLine) {
    const run = this.keptRun(c.region);
    if (run) this.edit(run);
    else this.chooseRegion(c.region, c.words);
  }

  /** Where the fonts used by live text come from, for drawing the SVG into a PNG. */
  fontSources(): FontSources {
    return { uploaded: this.font ? { family: this.font.face.family, data: this.font.data, mime: this.font.mime } : null,
      google: this.googleFamilies };
  }

  dispose() {
    this.reset(null);
    this.fontLoad++;
    if (this.font) this.shell.ownerDocument.fonts.delete(this.font.face);
    this.resize.disconnect();
    this.stop.abort();
  }

  private controls() {
    const ready = this.region !== null;
    const language = this.readingLanguage;
    const note = this.shell.querySelector<HTMLElement>("[data-ocr-language-note]")!;
    const noteText = `Reads locally with ${OCR_LANGUAGES[language]}.`;
    if (note.textContent !== noteText) note.textContent = noteText;
    const suggestion = this.shell.querySelector<HTMLButtonElement>("[data-ocr-language-suggestion]")!;
    const suggested = suggestOcrLanguage(this.words, language);
    suggestion.hidden = !ready || !suggested;
    if (suggested) suggestion.textContent = `Try ${OCR_LANGUAGES[suggested]} OCR`;
    if (this.alternateRead && (this.alternateRead.generation !== this.generation ||
        this.alternateRead.previous !== this.words ||
        this.alternateRead.curveKey !== `${this.number("curve")}|${this.input("arc").value}`)) this.clearAlternateRead();
    this.button("ocr").disabled = !ready || this.ocrBusy;
    this.button("fit").disabled = !ready || !this.words || !this.validFamily;
    this.button("suggest").disabled = !ready || !this.words;
    this.button("select-all-outlines").disabled = !ready || !!this.editing;
    const apply = this.button("apply");
    apply.disabled = !ready || !this.words || !this.validFamily ||
      this.number("size") <= 0 || (!this.editing && this.selected.size === 0);
    apply.textContent = this.editing ? "Save text changes" : "Keep this line";
    this.button("undo").disabled = !this.drafts.length;
    this.input("embed").disabled = !this.font || this.font.face.family !== this.family;
  }

  private select() {
    if (!this.image()?.naturalWidth) return;
    this.drawing = true;
    this.imagePane.dataset.textSelect = "true";
    this.status("Drag a box around one line in Source. Leave a little room around the letters.");
    this.imagePane.scrollIntoView({ block: "nearest" });
  }

  private finishDrawing() {
    this.drawing = false;
    this.corner = null;
    delete this.imagePane.dataset.textSelect;
  }

  private point(e: PointerEvent) {
    const img = this.image()!;
    const rect = img.getBoundingClientRect();
    return {
      x: Math.round(Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)) * img.naturalWidth),
      y: Math.round(Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height)) * img.naturalHeight),
    };
  }

  private start(e: PointerEvent) {
    if (e.button !== 0 || e.target !== this.image()) return;
    if (!this.drawing) {
      // Lines PLATE found can be picked with a click.
      const hit = this.shellOpen() ? this.candidateAt(this.point(e)) : null;
      if (hit) {
        e.preventDefault();
        this.pick(hit);
      }
      return;
    }
    e.preventDefault();
    this.imagePane.setPointerCapture(e.pointerId);
    this.corner = this.point(e);
    this.generation++;
    this.editing = null;
    this.selected.clear();
  }

  private drag(e: PointerEvent) {
    if (!this.corner) {
      if (!this.drawing && e.target === this.image()) {
        const img = this.image()!;
        img.style.cursor = this.shellOpen() && this.candidateAt(this.point(e)) ? "pointer" : "";
      }
      return;
    }
    const { x, y } = this.point(e);
    this.region = { x: Math.min(x, this.corner.x), y: Math.min(y, this.corner.y),
      width: Math.abs(x - this.corner.x), height: Math.abs(y - this.corner.y) };
    this.paint();
  }

  private end(e: PointerEvent) {
    if (!this.corner) return;
    this.drag(e);
    this.finishDrawing();
    const r = this.region;
    if (!r || r.width < 8 || r.height < 8) {
      this.region = null;
      this.status("Select a larger area around the line.");
      this.paint();
      this.mark();
      return;
    }
    this.chooseRegion(r);
  }

  /** Starts work on one line: from a drawn box, or a found line (whose words are already read). */
  private chooseRegion(r: Region, words?: string, notice = "") {
    const img = this.image();
    if (!img) return;
    this.notice = notice;
    this.generation++;
    this.editing = null;
    this.selected.clear();
    this.finishDrawing();
    this.region = r;
    this.set("words", words ?? "");
    this.set("size", Math.round(r.height * .75));
    this.set("x", r.x);
    this.set("baseline", Math.round(r.y + r.height * .84));
    this.set("tracking", 0);
    this.set("spacing", "");
    this.clearSuggestions();
    // Curved lettering is found automatically: everything after this (reading,
    // fitting, the overlay and the saved text) follows the detected circle.
    this.detection = detectArc(img, r);
    this.straight = this.detection ? null : detectStraight(img, r);
    if (this.detection) {
      const { curve, arc } = arcToFields(this.detection.arc);
      this.setCurve(curve, arc);
      this.set("x", -this.detection.span / 2);
      this.set("size", this.detection.height * 1.35);
      this.set("colour", this.detection.colour);
    } else {
      this.setCurve(0, "");
      if (this.straight) {
        const line = this.straight;
        this.set("angle", Math.round(line.angle * 10) / 10);
        this.set("size", line.height * 1.35);
        this.set("x", line.box.x);
        this.set("baseline", line.a + line.b * (line.box.x + line.box.width / 2));
        this.set("colour", line.colour);
      } else {
        this.set("angle", 0);
      }
    }
    this.selected = this.selectionFor(r, this.detection, this.straight);
    const tiltNote = !this.detection && this.straight && Math.abs(this.straight.angle) >= 1.5
      ? `Tilted line detected (${Math.round(this.straight.angle * 10) / 10}°). ` : "";
    this.status((this.detection ? "Curved line detected. " : tiltNote) +
      "Read the text or type it in. Click outlines in the SVG preview to adjust the replacement selection.");
    this.paint();
    this.mark();
    this.input("words").focus({ preventScroll: true });
    if (words) {
      this.fit(false, true);
      void this.findGoogleFonts();
    } else if (!this.ocrBusy) {
      // Start reading immediately. The text field remains editable while OCR loads.
      void this.ocr();
    }
    if (window.matchMedia("(max-width: 680px)").matches) {
      this.shell.scrollIntoView({ block: "start", behavior: "smooth" });
    }
  }

  private mark() {
    for (const node of this.svgPane.querySelectorAll<SVGGraphicsElement>(SHAPES)) {
      node.toggleAttribute("data-text-selected", this.shellOpen() && this.selected.has(node.id));
    }
    this.shell.querySelector("[data-text-count]")!.textContent =
      this.editing ? "Editing a text run" :
        `${this.selected.size} ${this.selected.size === 1 ? "outline" : "outlines"} selected`;
    this.controls();
  }

  private clearAlternateRead() {
    this.alternateRead = null;
    this.shell.querySelector<HTMLElement>("[data-ocr-alternate]")!.hidden = true;
  }

  private useAlternateRead() {
    const alt = this.alternateRead;
    if (!alt || alt.generation !== this.generation || alt.previous !== this.words ||
        alt.curveKey !== `${this.number("curve")}|${this.input("arc").value}`) {
      this.clearAlternateRead();
      return;
    }
    this.set("words", alt.words);
    this.clearAlternateRead();
    this.fontSearch++;
    this.clearSuggestions();
    this.fit(false, true);
    this.status("Alternative reading applied. Check the text before identifying a font.");
    void this.findGoogleFonts();
  }

  private async ocr(alternate = false) {
    const image = this.image();
    if (!image || !this.region || this.ocrBusy) return;
    this.clearAlternateRead();
    const generation = this.generation;
    const previous = this.words;
    const curveKey = `${this.number("curve")}|${this.input("arc").value}`;
    const arc = this.arc;
    const language = this.readingLanguage;
    this.ocrBusy = true;
    this.controls();
    this.status("Reading this region on your device…");
    try {
      let region: HTMLCanvasElement;
      if (arc) {
        // Straighten the arc into a flat strip of letters; OCR reads straight lines only.
        const detection = this.detection ?? this.manualDetection(image, this.region, arc);
        region = unrollArc(image.ownerDocument, this.region, detection);
      } else if (this.straight && Math.abs(this.straight.angle) >= 1.5) {
        region = rotatedLineOcrCanvas(image, this.region, this.straight, alternate ? "gray" : "binary");
      } else {
        // Only the letters of the line: art caught in a loose box would be read as text.
        region = alternate
          ? lineOcrCanvas(image, this.region, this.straight?.target, this.straight?.colour, "gray")
          : lineOcrCanvas(image, this.region, this.straight?.target);
      }
      const { readLine, tryGrayscaleReading, preferGrayscaleReading } = await import("./text-ocr.js");
      let reading = await readLine(region, alternate && arc ? "raw" : "single", language);
      if (!alternate && !arc && tryGrayscaleReading(reading) &&
          generation === this.generation && previous === this.words && language === this.readingLanguage) {
        try {
          const gray = lineOcrCanvas(image, this.region, this.straight?.target, this.straight?.colour, "gray");
          const alternative = await readLine(gray, "single", language);
          if (preferGrayscaleReading(reading, alternative)) reading = alternative;
        } catch {
          // Keep the first reading if the optional second pass fails.
        }
      }
      const { words, confidence } = reading;
      if (generation !== this.generation || previous !== this.words ||
        language !== this.readingLanguage ||
        curveKey !== `${this.number("curve")}|${this.input("arc").value}`) return;
      if (alternate && previous) {
        const candidate = words.slice(0, 140);
        if (candidate && candidate !== previous) {
          this.alternateRead = { words: candidate, previous, generation, curveKey };
          this.shell.querySelector("[data-ocr-alternate-label]")!.textContent = `Alternative reading · ${candidate} (may be less accurate)`;
          this.shell.querySelector<HTMLElement>("[data-ocr-alternate]")!.hidden = false;
          this.status("An alternative reading is available. Compare it with the source.");
        } else this.status("The second reading found the same text or no text.");
        return;
      }
      if (words) {
        this.set("words", words.slice(0, 140));
        this.fit(false, true);
        this.status(confidence < 65
          ? `Read “${this.words}”, but not confidently. Correct the text if needed, then choose Fit to original.`
          : "Text read and current font fitted. Correct the words or find similar fonts.");
        if (confidence >= 65) void this.findGoogleFonts();
      } else this.status("No text found. Try a tighter selection or enter the text directly.");
    } catch {
      if (generation === this.generation) this.status("OCR could not read this region. Try a tighter selection or type the text.");
    } finally {
      this.ocrBusy = false;
      this.controls();
      // A new selection may have been made while the previous read was running.
      if (language !== this.readingLanguage && this.region) void this.ocr(true);
      else if (generation !== this.generation && this.region && !this.words) void this.ocr();
    }
  }

  private clearSuggestions() {
    this.shell.querySelector("[data-font-results]")!.replaceChildren();
    this.shell.querySelector<HTMLElement>("[data-compare-more-fonts]")!.hidden = true;
    this.shell.querySelector<HTMLElement>("[data-compare-more-note]")!.hidden = true;
    const confidence = this.shell.querySelector<HTMLElement>("[data-font-confidence]")!;
    confidence.hidden = true;
    confidence.textContent = "";
  }

  /** Stand-in for detection when the user sets a curve radius by hand. */
  private manualDetection(image: HTMLImageElement, region: Region, arc: Arc): ArcDetection {
    const target = regionTarget(image, region);
    const height = this.number("size") > 0 ? this.number("size") * .72 : region.height * .5;
    return { arc, height, span: region.width, target, colour: target.colour };
  }

  private availableFonts() {
    return FONTS.filter(family => this.installed(family));
  }

  /** Whether a font family is installed on this device (or is a generic family). */
  private installed(family: string) {
    if (fontFamily(family) === family) return true;
    const context = this.shell.ownerDocument.createElement("canvas").getContext("2d")!;
    const probe = "mmWWiil1@0123456789";
    context.font = `36px ${fontFamily(family)}, monospace`;
    const a = context.measureText(probe).width;
    context.font = `36px ${fontFamily(family)}, serif`;
    return Math.abs(context.measureText(probe).width - a) < .001;
  }

  private async useTypedFont() {
    const family = this.family;
    const ticket = ++this.fontSearch;
    if (this.googleFamilies.has(family) && !this.availableFonts().includes(family)) {
      try {
        const url = new URL("./google-fonts.js", import.meta.url).href;
        const { loadGoogleFace } = await import(url) as typeof import("./google-fonts.js");
        await loadGoogleFace({
          family,
          weight: this.input("weight").value,
          style: this.input("font-style").value === "italic" ? "italic" : "normal",
          ...(this.variationSettings ? { weightRange: [100, 900] as [number, number] } : {}),
        });
      } catch {
        this.status(`Could not load ${family}. Check your connection or upload the font.`);
        return;
      }
    }
    if (ticket === this.fontSearch && family === this.family) this.fit(false, true);
  }

  private mergeFontChoices(primary: FontChoice[], extra: FontChoice[]): FontChoice[] {
    const seen = new Set<string>();
    const out: FontChoice[] = [];
    for (const c of [...primary, ...extra]) {
      const key = `${c.family.toLowerCase()}|${c.weight}|${c.style ?? "normal"}`;
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(c);
    }
    return out;
  }

  private variationsForChoice(
    choice: FontChoice | undefined,
    presetByFamily: Map<string, Record<string, number>>,
  ): string {
    if (!choice) return "";
    const preset = presetByFamily.get(choice.family.toLowerCase());
    const entry = this.variableFonts.get(choice.family.toLowerCase());
    if (!preset || !entry) return "";
    const editable = pickEditableAxes(entry.axes, 4);
    const vals: Record<string, number> = {};
    for (const ax of editable) {
      const raw = ax.tag === "wght" ? (Number(choice.weight) || preset.wght || ax.default) : (preset[ax.tag] ?? ax.default);
      vals[ax.tag] = Math.max(ax.min, Math.min(ax.max, raw));
    }
    return formatAxisValues(vals);
  }

  private async geometryOflChoices(
    canvas: HTMLCanvasElement,
    words: string,
    preferredStyle: "normal" | "italic",
    varTop: number,
    staticTop: number,
    isLive: () => boolean = () => true,
  ) {
    const empty = {
      choices: [] as FontChoice[],
      presetByFamily: new Map<string, Record<string, number>>(),
      vector: null as Float32Array | null,
      measuredGlyphs: 0,
      hasStatic: false,
      hasIndexes: false,
    };
    const [index, staticIndex, coverage] = await Promise.all([
      loadBundledVariableIndex(import.meta.url),
      loadBundledStaticOflIndex(import.meta.url),
      this.loadCoverage(words),
    ]);
    if (!isLive() || (!index && !staticIndex)) return empty;
    const luma = canvasToLuma(canvas);
    if (!luma) return { ...empty, hasIndexes: true };
    const desc = describeLineCrop({ ...luma, words });
    const coversWords = (catalogName: string) =>
      coverageForText(coverage?.families[catalogName], words, coverage?.unicode_families?.[catalogName]) !== "missing";

    const varMatches = index
      ? rankVariableFonts(desc.vector, index, {
          top: Math.max(varTop * 2, 8),
          layoutWeight: 0.45,
          dedupLatin: true,
          flareGate: true,
          preferSerifCategory: true,
        })
      : [];
    const selectedVar: Array<{ m: (typeof varMatches)[number]; catalogName: string }> = [];
    const varLower = new Set<string>();
    for (const m of varMatches) {
      if (selectedVar.length >= varTop) break;
      const catalogName = [...this.googleFamilies].find(g => g.toLowerCase() === m.family.toLowerCase()) ?? m.family;
      if (this.googleFamilies.has(catalogName) && !coversWords(catalogName)) continue;
      selectedVar.push({ m, catalogName });
      varLower.add(m.family.toLowerCase());
      varLower.add(catalogName.toLowerCase());
    }

    const staticMatches = staticIndex
      ? rankStaticOflFonts(desc.vector, staticIndex, {
          top: Math.max(staticTop * 3, 12),
          layoutWeight: 0.45,
          flareGate: true,
          preferSerifCategory: true,
          preferredStyle,
        })
          .filter(s => {
            if (varLower.has(s.family.toLowerCase()) || this.variableFamilies.has(s.family.toLowerCase())) return false;
            const catalogName = [...this.googleFamilies].find(g => g.toLowerCase() === s.family.toLowerCase()) ?? s.family;
            return !this.googleFamilies.has(catalogName) || coversWords(catalogName);
          })
          .slice(0, staticTop)
      : [];

    const url = new URL("./google-fonts.js", import.meta.url).href;
    const { loadGoogleFace } = await import(url) as typeof import("./google-fonts.js");
    const presetByFamily = new Map<string, Record<string, number>>();
    const tasks: Array<Promise<FontChoice[]>> = [];

    for (const { m, catalogName } of selectedVar) {
      const wghtAxis = m.axes.find(a => a.tag === "wght");
      const weightRange: [number, number] | undefined = wghtAxis
        ? [Math.max(100, Math.round(wghtAxis.min)), Math.min(900, Math.round(wghtAxis.max))]
        : undefined;
      const presetWght = m.presetAxes?.wght;
      const targetWeight = typeof presetWght === "number" && Number.isFinite(presetWght)
        ? String(Math.max(100, Math.min(900, Math.round(presetWght))))
        : "400";
      const presetWdth = m.presetAxes?.wdth;
      const stretchOpt = typeof presetWdth === "number" && Number.isFinite(presetWdth)
        ? { stretch: presetWdth }
        : {};
      if (m.presetAxes) {
        presetByFamily.set(catalogName.toLowerCase(), { ...defaultAxisValues(m.axes), ...m.presetAxes });
      }
      tasks.push(
        loadGoogleFace({
          family: catalogName,
          weight: targetWeight,
          style: preferredStyle,
          ...(weightRange ? { weightRange } : {}),
        }).then(() => {
          const out: FontChoice[] = [{ family: catalogName, weight: targetWeight, style: preferredStyle, ...stretchOpt }];
          if (wghtAxis && targetWeight !== "400" && wghtAxis.min <= 400 && wghtAxis.max >= 400) {
            out.push({ family: catalogName, weight: "400", style: preferredStyle, ...stretchOpt });
          } else if (wghtAxis && targetWeight === "400" && wghtAxis.max >= 700 && wghtAxis.min <= 700) {
            out.push({ family: catalogName, weight: "700", style: preferredStyle, ...stretchOpt });
          }
          return out;
        }, () => []),
      );
    }

    for (const s of staticMatches) {
      const catalogName = [...this.googleFamilies].find(g => g.toLowerCase() === s.family.toLowerCase()) ?? s.family;
      tasks.push(
        loadGoogleFace({
          family: catalogName,
          weight: s.weight,
          style: s.style,
        }).then(() => [{ family: catalogName, weight: s.weight, style: s.style }], () => []),
      );
    }

    const batches = await Promise.all(tasks);
    return {
      choices: this.mergeFontChoices([], batches.flat()).map(choice => {
        const variations = this.variationsForChoice(choice, presetByFamily);
        return variations ? { ...choice, variations } : choice;
      }),
      presetByFamily,
      vector: desc.vector,
      measuredGlyphs: desc.measuredGlyphs,
      hasStatic: staticMatches.length > 0,
      hasIndexes: true,
    };
  }

  private async findGoogleFonts(manual = false, extended = false) {
    const image = this.image(), region = this.region, words = this.words;
    if (!image || !region || !words) return;
    const ticket = ++this.fontSearch;
    const arc = this.arc;
    const preferredStyle: "normal" | "italic" = this.input("font-style").value === "italic" ? "italic" : "normal";
    // The letters alone, in their own colours: other shapes in the box would be
    // matched as if they were part of the font.
    const canvas = arc && this.detection ? unrollArcImage(image, region, this.detection)
      : this.straight ? lineLetterImage(image, region, this.straight) : cropLine(image, region, 1024).canvas;
    this.status("Checking the font identification index…");
    try {
      const availability = await fetch(new URL("./fonts/fontid/available.json", import.meta.url))
        .then(r => r.ok ? r.json() as Promise<{ available: boolean }> : { available: false });
      if (!availability.available) {
        const geo = await this.geometryOflChoices(canvas, words, preferredStyle, 4, 4,
          () => ticket === this.fontSearch && words === this.words && region === this.region);
        if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
        if (geo.choices.length) {
          const ranked = arc
            ? fitOnArc(image.ownerDocument, region, (this.detection ?? this.manualDetection(image, region, arc)).target,
                arc, this.detection ?? this.manualDetection(image, region, arc), words, geo.choices, true)
            : fitFonts(image, region, words, geo.choices, this.straight?.target, this.straight?.colour, true).fits;
          const topChoices = (ranked.length ? ranked : geo.choices).slice(0, 4);
          const vars = this.variationsForChoice(topChoices[0], geo.presetByFamily);
          if (vars) this.variationSettings = vars;
          this.fit(true, false, topChoices);
          return;
        }
        if (manual) this.fit(true);
        this.status(manual ? "FontID model is not installed yet. Showing available local font matches." :
          "Text fitted. Font identification will be available when the FontID model is installed.");
        return;
      }
      this.status("Identifying the font on your device. The first search loads the model.");
      const url = new URL("./fontid.js", import.meta.url).href;
      const { adobeLinks, matchName, identify, identifyConfidence, smallLetteringWarning } = await import(url) as typeof import("./fontid.js");
      const usableFamilies = await this.fontFamiliesFor(words);
      if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
      const found = this.found.find(line => line.region === region && line.words === words);
      const cached = found?.fontHits ? await found.fontHits : [];
      const candidates = !extended && cached.length ? cached :
        await identify(canvas, usableFamilies, extended ? 16 : FIRST_USABLE, words, this.readingLanguage);
      if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
      const installed = new Set(candidates.map(hit => hit.family_name).filter(family => this.installed(family)));
      const usable = (hit: { family_name: string }) => installed.has(hit.family_name) || this.googleFamilies.has(hit.family_name);
      const moreButton = this.shell.querySelector<HTMLButtonElement>("[data-compare-more-fonts]");
      const moreNote = this.shell.querySelector<HTMLElement>("[data-compare-more-note]");
      let faces = await this.loadChoices(candidates, extended ? 12 : 4, words);
      if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
      let presetByFamily = new Map<string, Record<string, number>>();
      if (extended || faces.length < 3) {
        const geo = await this.geometryOflChoices(canvas, words, preferredStyle, 3, 3,
          () => ticket === this.fontSearch && words === this.words && region === this.region);
        if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
        faces = this.mergeFontChoices(faces, geo.choices);
        presetByFamily = geo.presetByFamily;
      }
      const confidence = await identifyConfidence(candidates);
      if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
      if (faces.length && extended) {
        const current: FontChoice | null = this.validFamily ? {
          family: this.family, weight: this.input("weight").value,
          style: preferredStyle,
        } : null;
        try {
          const ranked = this.arc
            ? fitOnArc(image.ownerDocument, region, (this.detection ?? this.manualDetection(image, region, this.arc)).target,
                this.arc, this.detection ?? this.manualDetection(image, region, this.arc), words, faces, true)
            : fitFonts(image, region, words, faces, this.straight?.target, this.straight?.colour, true).fits;
          this.fit(true, false, withCurrentFace(ranked.slice(0, 4), current), true);
        } catch {
          this.fit(true, false, withCurrentFace(faces.slice(0, 4), current), true);
        }
      } else if (faces.length) {
        if (presetByFamily.size) {
          const ranked = this.arc
            ? fitOnArc(image.ownerDocument, region, (this.detection ?? this.manualDetection(image, region, this.arc)).target,
                this.arc, this.detection ?? this.manualDetection(image, region, this.arc), words, faces, true)
            : fitFonts(image, region, words, faces, this.straight?.target, this.straight?.colour, true).fits;
          const vars = this.variationsForChoice(ranked[0] ?? faces[0], presetByFamily);
          if (vars) this.variationSettings = vars;
        }
        this.fit(true, false, faces);
      } else this.clearSuggestions();
      const showMore = !extended && candidates.filter(usable).length > 4;
      if (moreButton) moreButton.hidden = !showMore;
      if (moreNote) moreNote.hidden = !showMore;
      const notice = this.shell.querySelector<HTMLElement>("[data-font-confidence]")!;
      const small = smallLetteringWarning(this.arc ? this.detection?.height : this.straight?.height);
      const lead = candidates[0]?.reference
        ? "Script-specific references used. Other matches are available under Compare more fonts."
        : confidence && candidates[0]
        ? confidence === "strong"
          ? "Large ranking gap for " + candidates[0].family_name + ". Verify the font against the overlay."
          : "No confident catalog match. Compare the suggestions or upload a font."
        : "";
      if (lead || small) {
        notice.textContent = [lead, small].filter(Boolean).join(" ");
        notice.hidden = false;
      }
      const list = this.shell.querySelector("[data-font-results]")!;
      const unavailable = candidates.filter(hit => !usable(hit));
      const listed = candidates.filter(hit => usable(hit) && adobeLinks(hit).length);
      if (unavailable.length || listed.length) {
        const cropLuma = canvasToLuma(canvas);
        const cropDesc = cropLuma ? describeLineCrop({ ...cropLuma, words }) : null;
        const encodedVec = cropDesc && cropDesc.measuredGlyphs > 0 ? encodeQueryVector(cropDesc.vector) : "";
        const doc = this.shell.ownerDocument;
        const details = doc.createElement("details");
        const summary = doc.createElement("summary");
        summary.textContent = "Other font matches";
        details.append(summary);
        for (const hit of unavailable) {
          const label = doc.createElement("p");
          label.textContent = `${matchName(hit)}${hit.foundry ? ` · ${hit.foundry}` : ""} — commercial/not installed; upload the font or try a free match. `;
          const tryFree = doc.createElement("button");
          tryFree.type = "button";
          tryFree.textContent = "Find free variable match";
          tryFree.addEventListener("click", () => {
            const url = new URL("./variable-finder.html", import.meta.url);
            url.searchParams.set("font", hit.family_name);
            url.searchParams.set("from", "editor");
            url.searchParams.set("sample", words);
            if (encodedVec) url.searchParams.set("vec", encodedVec);
            this.finderWindow = doc.defaultView?.open(url.href, "_blank") ?? null;
            if (!this.finderWindow) this.status("Allow pop-ups to open the variable font finder.");
          });
          const fitFree = doc.createElement("button");
          fitFree.type = "button";
          fitFree.setAttribute("data-fit-free-inline", "");
          fitFree.textContent = "Fit free match here";
          fitFree.addEventListener("click", () => void this.matchLocalVariableFonts());
          label.append(tryFree, " ", fitFree);
          appendLinks(label, adobeLinks(hit));
          details.append(label);
        }
        const localVar = doc.createElement("button");
        localVar.type = "button";
        localVar.setAttribute("data-match-variable-inline", "");
        localVar.textContent = "Match free variable fonts here";
        localVar.addEventListener("click", () => void this.matchLocalVariableFonts());
        details.append(localVar);
        for (const hit of listed) {
          const label = doc.createElement("p");
          label.textContent = hit.family_name;
          appendLinks(label, adobeLinks(hit));
          details.append(label);
        }
        list.append(details);
      }
      if (!faces.length) this.status("Font matches found. Upload a font file to fit a commercial match.");
    } catch {
      if (ticket !== this.fontSearch) return;
      this.fit(true);
      this.status("FontID search unavailable. Showing available local font matches.");
    }
  }

  /** Rank bundled OFL variable presets + static Google/OFL styles from this line's geometry + pixel overlap. */
  private async matchLocalVariableFonts() {
    const image = this.image(), region = this.region, words = this.words;
    if (!image || !region || !words) return;
    const ticket = ++this.fontSearch;
    this.status("Matching free Google Fonts OFL variable fonts on your device…");
    try {
      const arc = this.arc;
      const canvas = arc && this.detection ? unrollArcImage(image, region, this.detection)
        : this.straight ? lineLetterImage(image, region, this.straight) : cropLine(image, region, 1024).canvas;
      const preferredStyle: "normal" | "italic" = this.input("font-style").value === "italic" ? "italic" : "normal";
      const geo = await this.geometryOflChoices(canvas, words, preferredStyle, 6, 5,
        () => ticket === this.fontSearch && words === this.words && region === this.region);
      if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
      if (!geo.hasIndexes) {
        this.status("Variable OFL font index is unavailable. Use Find free variable match instead.");
        return;
      }
      if (!geo.vector) {
        this.status("Select a larger line before matching variable fonts.");
        return;
      }
      if (!geo.choices.length) {
        this.status("Could not load variable OFL fonts. Check your connection or try local fonts.");
        return;
      }
      const ranked = arc
        ? fitOnArc(image.ownerDocument, region, (this.detection ?? this.manualDetection(image, region, arc)).target,
            arc, this.detection ?? this.manualDetection(image, region, arc), words, geo.choices, true)
        : fitFonts(image, region, words, geo.choices, this.straight?.target, this.straight?.colour, true).fits;
      const topChoices = (ranked.length ? ranked : geo.choices).slice(0, 4);
      const bestChoice = topChoices[0];
      if (bestChoice) {
        const vars = this.variationsForChoice(bestChoice, geo.presetByFamily);
        if (vars) this.variationSettings = vars;
        else if (!this.variableFonts.has(bestChoice.family.toLowerCase())) this.variationSettings = "";
      }
      this.fit(true, false, topChoices);
      const poolDesc = geo.hasStatic ? "variable OFL fonts (+ static OFL)" : "variable OFL fonts";
      this.status(`Matched ${topChoices.length} free ${poolDesc} by geometry and pixel overlap (${geo.measuredGlyphs} glyphs measured).`);
    } catch {
      if (ticket !== this.fontSearch) return;
      this.status("Could not match variable OFL fonts right now.");
    }
  }

  private fit(suggest: boolean, optimizeWeight = false, choices?: FontChoice[], preserveSelection = false) {
    const image = this.image(), region = this.region;
    if (!image || !region || !this.words) return;
    const available = this.openFontsOnly ? [] : this.availableFonts();
    const weight = this.input("weight").value;
    const varWght = variationAxisValue(this.variationSettings, "wght");
    const varWdth = variationAxisValue(this.variationSettings, "wdth");
    const activeWeight = varWght !== null && varWght >= 1 && varWght <= 1000 ? String(Math.round(varWght)) : weight;
    const stretchOpt = varWdth !== null && varWdth >= 50 && varWdth <= 200 ? { stretch: varWdth } : {};
    const faces = choices ?? (suggest
      ? available.flatMap(family => ["400", "700"].map(weight => ({ family, weight })))
      : (optimizeWeight && !this.googleFamilies.has(this.family) ? ["400", "700"] : [activeWeight])
        .map(weight => ({ family: this.family, weight,
          style: this.input("font-style").value === "italic" ? "italic" as const : "normal" as const,
          ...stretchOpt })));
    if (!this.validFamily && !suggest) return;
    try {
      const arc = this.arc;
      let fits: TextFit[], colour: string;
      if (arc) {
        const detection = this.detection ?? this.manualDetection(image, region, arc);
        const doc = image.ownerDocument;
        if (suggest) {
          // Rank every candidate quickly, then fit the closest few properly.
          const ranked = fitOnArc(doc, region, detection.target, arc, detection, this.words, faces, true);
          // Hairline lettering may only register at the full fitting resolution.
          const top = (ranked.length ? ranked : faces).slice(0, 6);
          fits = fitOnArc(doc, region, detection.target, arc, detection, this.words, top);
        } else {
          fits = fitOnArc(doc, region, detection.target, arc, detection, this.words, faces);
        }
        colour = detection.colour;
      } else if (this.straight && Math.abs(this.straight.angle) >= 1.5) {
        ({ fits, colour } = fitRotatedLine(image, region, this.words, faces, this.straight));
      } else {
        ({ fits, colour } = fitFonts(image, region, this.words, faces, this.straight?.target, this.straight?.colour));
        if (this.straight) colour = this.straight.colour;
        if (suggest && choices && !this.openFontsOnly && (fits[0]?.score ?? 0) < .8) {
          const fallback = localFontFallbacks(faces, available, fits[0]?.score ?? 0);
          if (fallback.length) {
            const extra = fitFonts(image, region, this.words, fallback, this.straight?.target, this.straight?.colour);
            fits = [...fits, ...extra.fits].sort((a, b) => b.score - a.score);
          }
        }
      }
      const best = fits[0];
      if (!best) {
        this.status("No suggested font lined up with this lettering. Try a tighter box or upload the font.");
        return;
      }
      if (!preserveSelection) this.set("colour", colour);
      this.clearSuggestions();
      if (preserveSelection) {
        this.status("More font matches are ready. Choose a suggestion to change the current fit.");
      } else this.useFit(best);
      if (suggest) {
        const list = this.shell.querySelector("[data-font-results]")!;
        const doc = this.shell.ownerDocument;
        const seen = new Set<string>();
        for (const result of fits) {
          if (seen.has(result.family) || seen.size >= 4) continue;
          seen.add(result.family);
          const button = doc.createElement("button");
          button.type = "button";
          button.style.fontFamily = fontFamily(result.family);
          button.style.fontWeight = result.weight;
          button.style.fontStyle = result.style ?? "normal";
          button.textContent = `${this.words} · ${result.family}`;
          const sourceTag = this.variableFamilies.has(result.family.toLowerCase())
            ? "Variable OFL"
            : this.googleFamilies.has(result.family)
            ? "Free Google"
            : "Local";
          const catTag = this.googleCategories.get(result.family);
          const meta = doc.createElement("span");
          meta.style.opacity = "0.75";
          meta.style.fontSize = "0.85em";
          meta.style.marginLeft = "0.5em";
          const parts = [sourceTag, ...(catTag ? [catTag] : []), `${Math.round(result.score * 100)}%`];
          meta.textContent = `(${parts.join(" · ")})`;
          button.append(meta);
          button.addEventListener("click", () => this.useFit(result));
          list.append(button);
          const diffToggle = doc.createElement("button");
          diffToggle.type = "button";
          diffToggle.textContent = "Show overlay";
          diffToggle.style.fontSize = "0.8em";
          diffToggle.setAttribute("aria-pressed", "false");
          let diffCanvas: HTMLCanvasElement | null = null;
          diffToggle.addEventListener("click", () => {
            if (diffCanvas) {
              diffCanvas.remove();
              diffCanvas = null;
              diffToggle.textContent = "Show overlay";
              diffToggle.setAttribute("aria-pressed", "false");
              return;
            }
            try {
              if (arc) {
                const det = this.detection ?? this.manualDetection(image, region, arc);
                diffCanvas = renderArcDiffCanvas(doc, region, det.target, arc, this.words, result);
              } else {
                diffCanvas = renderDiffCanvas(
                  image, region, this.words, result, this.straight?.target, this.straight?.colour,
                );
              }
              diffCanvas.style.maxWidth = "100%";
              diffCanvas.style.height = "auto";
              diffCanvas.style.border = "1px solid #475569";
              diffCanvas.style.borderRadius = "4px";
              diffCanvas.style.display = "block";
              diffCanvas.title = "Source ink = red, candidate = blue, exact overlap = dark";
              diffToggle.after(diffCanvas);
              diffToggle.textContent = "Hide overlay";
              diffToggle.setAttribute("aria-pressed", "true");
            } catch {
              this.status("Could not render pixel overlay for this candidate.");
            }
          });
          list.append(diffToggle);
        }
        // One-click copyable Google Fonts OFL <link> snippet for exported SVGs.
        const googleUsed = Array.from(seen).filter(f => this.googleFamilies.has(f));
        if (googleUsed.length) {
          const linkBtn = doc.createElement("button");
          linkBtn.type = "button";
          linkBtn.style.fontSize = "0.8em";
          linkBtn.textContent = "Copy Google Fonts <link> (OFL)";
          linkBtn.addEventListener("click", () => {
            const href = `https://fonts.googleapis.com/css2?${googleUsed.map(f =>
              `family=${encodeURIComponent(f).replaceAll("%20", "+")}`).join("&")}&display=swap`;
            const snippet = `<link rel="stylesheet" href="${href}">`;
            if (navigator.clipboard?.writeText) {
              navigator.clipboard.writeText(snippet).then(
                () => this.status(`Copied free Google Fonts OFL <link> for: ${googleUsed.join(", ")}.`),
                () => this.status(`Google Fonts OFL: ${href}`),
              );
            } else {
              this.status(`Google Fonts OFL: ${href}`);
            }
          });
          list.append(linkBtn);
        }
      }
    } catch (error) {
      this.status(error instanceof Error ? error.message : "The font could not be fitted.");
    }
  }

  private useFit(fit: TextFit) {
    const sameFamily = this.family.toLowerCase() === fit.family.toLowerCase();
    if (fit.variations) this.variationSettings = sanitizeVariations(fit.variations);
    else if (!sameFamily) this.variationSettings = "";
    const variable = this.variableFonts.get(fit.family.toLowerCase());
    if (variable) {
      const axes = pickEditableAxes(variable.axes, 4);
      const values = parseVariationValues(this.variationSettings, axes);
      if (values.wght !== undefined) values.wght = Number(fit.weight);
      if (values.wdth !== undefined && fit.stretch !== undefined) values.wdth = fit.stretch;
      this.variationSettings = sanitizeVariations(formatAxisValues(values));
    }
    this.fittedStretch = fit.stretch;
    if (fit.curve !== undefined && fit.arc !== undefined) this.setCurve(fit.curve, fit.arc);
    if (fit.angle !== undefined) this.set("angle", Math.round(fit.angle * 100) / 100);
    this.set("family", fit.family);
    this.input("font-picker").value = fit.family;
    this.set("weight", fit.weight);
    this.set("font-style", fit.style ?? "normal");
    this.set("size", fit.size);
    this.set("tracking", fit.tracking);
    this.wordSpacing = fit.wordSpacing ?? 0;
    this.set("x", fit.x);
    this.set("baseline", fit.baseline);
    this.set("spacing", fit.offsets.map(value => Number(value.toFixed(2))).join(", "));
    const hint = fit.score < .8 ? " Check the spelling, including missing letters, and try another font." : "";
    this.status(`Fitted ${fit.family}. Source ink overlap ${Math.round(fit.score * 100)}%. Compare the overlay before replacing outlines.${hint}`);
    this.renderVariableAxes();
    this.paint();
    this.controls();
  }

  /** Show live per-axis sliders when the active family is a bundled OFL variable font. */
  private renderVariableAxes(force = false) {
    const panel = this.shell.querySelector<HTMLElement>("[data-variable-axes]");
    const container = this.shell.querySelector<HTMLElement>("[data-variable-axes-list]");
    if (!panel || !container) return;
    const famKey = this.family.trim().toLowerCase();
    const entry = this.variableFonts.get(famKey);
    const axes = entry ? pickEditableAxes(entry.axes, 4) : [];
    if (!entry || !axes.length) {
      panel.hidden = true;
      this.activeAxesFamily = "";
      container.replaceChildren();
      return;
    }
    panel.hidden = false;
    const values = parseVariationValues(this.variationSettings, axes);
    // Avoid rebuilding sliders during active drag if the family hasn't changed.
    if (!force && this.activeAxesFamily === famKey && container.childElementCount === axes.length) {
      for (const axis of axes) {
        const range = container.querySelector<HTMLInputElement>(`input[data-axis="${axis.tag}"]`);
        const label = container.querySelector<HTMLElement>(`[data-axis-val="${axis.tag}"]`);
        if (range) range.value = String(values[axis.tag]);
        if (label) label.textContent = formatAxisNum(values[axis.tag]!, axis.max - axis.min);
      }
      return;
    }
    this.activeAxesFamily = famKey;
    const doc = this.shell.ownerDocument;
    container.replaceChildren();
    for (const axis of axes) {
      const row = doc.createElement("label");
      row.style.cssText = "display:grid;grid-template-columns:48px 1fr 48px;align-items:center;gap:0.45rem;font-size:0.82em;";
      const name = doc.createElement("span");
      name.textContent = axis.tag;
      name.style.fontFamily = "ui-monospace, monospace";
      const range = doc.createElement("input");
      range.type = "range";
      range.setAttribute("data-axis", axis.tag);
      range.min = String(axis.min);
      range.max = String(axis.max);
      range.step = axis.max - axis.min >= 10 ? "1" : "0.1";
      range.value = String(values[axis.tag]);
      const val = doc.createElement("span");
      val.setAttribute("data-axis-val", axis.tag);
      val.style.cssText = "text-align:right;font-variant-numeric:tabular-nums;";
      val.textContent = formatAxisNum(values[axis.tag]!, axis.max - axis.min);
      range.addEventListener("input", () => {
        const next = parseVariationValues(this.variationSettings, axes);
        next[axis.tag] = Number(range.value);
        this.variationSettings = sanitizeVariations(formatAxisValues(next));
        val.textContent = formatAxisNum(next[axis.tag]!, axis.max - axis.min);
        if (axis.tag === "wght") {
          const snapped = String(Math.max(100, Math.min(900, Math.round(next[axis.tag]! / 100) * 100 || 400)));
          this.input("weight").value = snapped;
        }
        this.paint();
        this.controls();
      });
      range.addEventListener("change", () => {
        if (this.region && this.words && this.validFamily) this.fit(false, false);
      });
      row.append(name, range, val);
      container.append(row);
    }
    const autoBtn = this.shell.querySelector<HTMLButtonElement>("[data-auto-fit-axes]");
    if (autoBtn) autoBtn.disabled = !this.region || !this.words;
  }

  private resetVariableAxes() {
    const entry = this.variableFonts.get(this.family.trim().toLowerCase());
    if (!entry) return;
    const axes = pickEditableAxes(entry.axes, 4);
    const defs = defaultAxisValues(axes);
    this.variationSettings = sanitizeVariations(formatAxisValues(defs));
    if (defs.wght !== undefined) {
      this.input("weight").value = String(Math.max(100, Math.min(900, Math.round(defs.wght / 100) * 100 || 400)));
    }
    this.renderVariableAxes(true);
    if (this.region && this.words && this.validFamily) this.fit(false, false);
    this.paint();
    this.controls();
  }

  /** Coarse-to-fine optimize wght/wdth of the active variable OFL font directly against logo pixels. */
  private async autoFitVariableAxes() {
    const image = this.image(), region = this.region, words = this.words;
    const entry = this.variableFonts.get(this.family.trim().toLowerCase());
    if (!image || !region || !words || !entry) return;
    const axes = pickEditableAxes(entry.axes, 4);
    if (!axes.length) return;
    const family = this.family;
    const style: "normal" | "italic" = this.input("font-style").value === "italic" ? "italic" : "normal";
    const wghtAxis = entry.axes.find(a => a.tag === "wght");
    const weightRange: [number, number] | undefined = wghtAxis
      ? [Math.max(100, Math.round(wghtAxis.min)), Math.min(900, Math.round(wghtAxis.max))]
      : undefined;
    this.status(`Auto-fitting ${family} variable axes against source ink…`);
    try {
      if (this.googleFamilies.has(family)) {
        const url = new URL("./google-fonts.js", import.meta.url).href;
        const { loadGoogleFace } = await import(url) as typeof import("./google-fonts.js");
        await loadGoogleFace({ family, weight: this.input("weight").value, style, ...(weightRange ? { weightRange } : {}) });
      }
    } catch {
      // Proceed with whatever font instance is already loaded in the browser.
    }
    const arc = this.arc;
    const detection = arc ? (this.detection ?? this.manualDetection(image, region, arc)) : null;
    const initial = parseVariationValues(this.variationSettings, axes);
    let bestFit: TextFit | null = null;
    const result = autoFitAxes(axes, initial, (vals) => {
      const w = vals.wght !== undefined ? String(Math.round(vals.wght)) : this.input("weight").value;
      const stretchOpt = vals.wdth !== undefined && vals.wdth >= 50 && vals.wdth <= 200 ? { stretch: vals.wdth } : {};
      const choice: FontChoice = { family, weight: w, style, ...stretchOpt };
      try {
        const fit = arc && detection
          ? fitOnArc(image.ownerDocument, region, detection.target, arc, detection, words, [choice], true)[0]
          : fitFonts(image, region, words, [choice], this.straight?.target, this.straight?.colour, true).fits[0];
        if (!fit) return -1;
        if (!bestFit || fit.score > bestFit.score) bestFit = fit;
        return fit.score;
      } catch {
        return -1;
      }
    }, { optimizeTags: ["wght", "wdth"], coarseSteps: 5, refineRounds: 2 });
    this.variationSettings = sanitizeVariations(result.variations);
    if (result.values.wght !== undefined) {
      this.input("weight").value = String(Math.max(100, Math.min(900, Math.round(result.values.wght / 100) * 100 || 400)));
    }
    this.renderVariableAxes(true);
    if (bestFit) {
      // Refine full spacing/wordSpacing once at the winning axis tuple.
      this.fit(false, false);
    }
    const pct0 = Math.round(Math.max(0, result.initialScore) * 100);
    const pct1 = Math.round(Math.max(0, result.score) * 100);
    this.status(
      `Auto-fitted ${family} (${result.variations}) — overlap ${pct0}% → ${pct1}% (${result.evaluations} evals).`,
    );
    this.paint();
    this.controls();
  }

  private async loadFont() {
    const input = this.input("font-file");
    const file = input.files?.[0];
    if (!file) return;
    input.value = "";
    const revision = ++this.fontLoad;
    const doc = this.shell.ownerDocument;
    const suffix = file.name.split(".").pop()?.toLowerCase();
    const mime = { woff2: "font/woff2", woff: "font/woff", ttf: "font/ttf", otf: "font/otf" }[
      suffix as "woff2" | "woff" | "ttf" | "otf"];
    if (!mime || file.size > 12 * 1024 * 1024) {
      this.status("Choose a WOFF2, WOFF, TTF or OTF file up to 12 MB.");
      return;
    }
    const family = file.name.replace(/\.[^.]+$/, "").replace(/[^\p{L}\p{N} ._+-]/gu, " ").trim().slice(0, 85) || "Uploaded font";
    try {
      const data = await file.arrayBuffer();
      const face = await new FontFace(family, data).load();
      if (revision !== this.fontLoad) return;
      if (this.font) doc.fonts.delete(this.font.face);
      doc.fonts.add(face);
      this.font = { face, data, mime };
      this.set("family", family);
      this.set("weight", "400");
      this.input("embed").checked = false;
      this.status("Font loaded. Set its installed family name if needed, or embed it in the SVG for use in compatible viewers.");
      this.paint();
      this.controls();
      if (this.region && this.words) this.fit(false, true);
    } catch {
      if (revision === this.fontLoad) this.status("The browser could not load this font file.");
    }
  }

  private chooseSubstitute(family: string, weight: string | null, style: string | null, variations: string | null = null) {
    this.fontSearch++;
    this.input("family").value = family;
    this.input("weight").value = weight && /^[1-9]00$/.test(weight) ? weight : "400";
    this.input("font-style").value = style === "italic" ? "italic" : "normal";
    this.variationSettings = sanitizeVariations(variations);
    this.syncFont();
    this.renderVariableAxes(true);
    if (this.region && this.words) void this.useTypedFont();
    else {
      const varNote = this.variationSettings ? ` (${this.variationSettings})` : "";
      this.status("Selected " + family + varNote + ". Select a line of lettering to fit it.");
    }
  }

  private syncFont() {
    // The uploaded face is available under the filename alias. Other typed names
    // refer to installed fonts and leave the upload ready for reuse by alias.
    this.controls();
  }

  private textNodes(doc: Document, id: string) {
    return textGroup(doc, id, this.currentFields());
  }

  private updateFontHints(doc: Document, runs: ReadonlyMap<string, Run>) {
    const hint = buildFontHintText(
      Array.from(runs.values(), r => ({
        family: r.fields.family, weight: r.fields.weight, style: r.fields["font-style"],
        variations: r.fields.variations, embedded: r.embedded,
      })), this.googleFamilies, this.variableFonts);
    upsertFontHintComment(doc, hint);
  }

  private currentFields(): Run["fields"] {
    const fields = Object.fromEntries(RUN_FIELDS.map(field => [field, this.input(field).value])) as unknown as Run["fields"];
    fields.words = this.words;
    fields.family = this.family;
    for (const field of ["size", "tracking", "x", "baseline", "curve"] as const) {
      fields[field] = String(this.number(field));
    }
    if (this.variationSettings) fields.variations = this.variationSettings;
    if (Math.abs(this.wordSpacing) > 0.01) fields.wordSpacing = this.wordSpacing;
    if (this.fittedStretch !== undefined) fields.stretch = this.fittedStretch;
    const angle = this.number("angle");
    if (!this.arc && Math.abs(angle) >= 0.05) fields.angle = Math.round(angle * 100) / 100;
    return fields;
  }

  private paint() {
    this.overlay?.remove();
    this.overlay = null;
    const img = this.image(), r = this.region;
    if (!img?.naturalWidth || !this.shellOpen() || (!r && !this.found.length)) return;
    const doc = this.shell.ownerDocument;
    const rect = img.getBoundingClientRect(), pane = this.imagePane.getBoundingClientRect();
    const overlay = element(doc, "svg", { class: "text-overlay",
      viewBox: `0 0 ${img.naturalWidth} ${img.naturalHeight}`, "aria-hidden": "true" }) as SVGSVGElement;
    Object.assign(overlay.style, {
      left: `${rect.left - pane.left}px`, top: `${rect.top - pane.top}px`,
      width: `${rect.width}px`, height: `${rect.height}px`,
    });
    // Lines PLATE found: dashed boxes to click, green once kept.
    const label = Math.max(10, img.naturalWidth / 42);
    for (const c of this.found) {
      if (r && overlap(c.region, r) > 0.8) continue;
      const kept = this.keptRun(c.region) !== null;
      const colour = kept ? "#3fb950" : "#56c2ff";
      overlay.append(element(doc, "rect", { x: String(c.region.x), y: String(c.region.y), width: String(c.region.width),
        height: String(c.region.height), fill: "none", stroke: colour, "stroke-width": "1.5", "stroke-dasharray": "6 4",
        "vector-effect": "non-scaling-stroke", "data-found": c.words }));
      const text = element(doc, "text", { x: String(c.region.x + 2), y: String(Math.max(label, c.region.y - label * .35)),
        fill: colour, stroke: "#0d1117", "stroke-width": String(label * .18), "paint-order": "stroke",
        "font-size": String(label), "font-family": "system-ui, sans-serif", "font-weight": "600" });
      text.textContent = kept ? `✓ ${c.words}` : c.words;
      overlay.append(text);
    }
    if (!r) {
      this.imagePane.append(overlay);
      this.overlay = overlay;
      return;
    }
    overlay.append(element(doc, "rect", { x: String(r.x), y: String(r.y), width: String(r.width),
      height: String(r.height), fill: "none", stroke: "#56c2ff", "stroke-width": "1.5",
      "vector-effect": "non-scaling-stroke" }));
    const arc = this.arc;
    if (arc) {
      // Show the baseline circle the text follows.
      overlay.append(element(doc, "path", { d: arcPath(arc), fill: "none", stroke: "#56c2ff",
        "stroke-width": "1", "stroke-dasharray": "5 5", opacity: ".8", "vector-effect": "non-scaling-stroke" }));
    }
    if (this.words && this.validFamily && this.number("overlay") > 0) {
      const group = this.textNodes(doc, "plate-text-draft");
      group.style.opacity = String(this.number("overlay") / 100);
      group.querySelector("text")!.setAttribute("fill", "#d52e8c");
      overlay.append(group);
    }
    this.imagePane.append(overlay);
    this.overlay = overlay;
  }

  private rendered() { return this.drafts.at(-1)?.result ?? this.root; }

  private showRuns() {
    const list = this.shell.querySelector("[data-text-runs]")!;
    list.replaceChildren();
    const runs = this.drafts.at(-1)?.runs ?? new Map();
    for (const [id, run] of runs) {
      const button = this.shell.ownerDocument.createElement("button");
      button.type = "button";
      button.textContent = `Edit “${run.fields.words}”`;
      button.addEventListener("click", () => this.edit(id));
      list.append(button);
    }
    const linkTag = buildFontLinkTag(
      Array.from(runs.values(), r => ({
        family: r.fields.family,
        weight: r.fields.weight,
        style: r.fields["font-style"],
        variations: r.fields.variations,
        embedded: r.embedded,
      })),
      this.googleFamilies,
      this.variableFonts,
    );
    if (linkTag) {
      const copyBtn = this.shell.ownerDocument.createElement("button");
      copyBtn.type = "button";
      copyBtn.setAttribute("data-copy-kept-font-link", "");
      copyBtn.textContent = "Copy Google Fonts <link> (kept)";
      copyBtn.addEventListener("click", () => {
        if (navigator.clipboard?.writeText) {
          navigator.clipboard.writeText(linkTag).then(
            () => this.status("Copied combined Google Fonts OFL <link> for all kept text lines."),
            () => this.status(linkTag),
          );
        } else {
          this.status(linkTag);
        }
      });
      list.append(copyBtn);
    }
  }

  private edit(id: string) {
    const run = this.drafts.at(-1)?.runs.get(id);
    if (!run) return;
    this.notice = "";
    this.generation++;
    this.editing = id;
    this.selected.clear();
    this.finishDrawing();
    this.region = run.region;
    for (const field of RUN_FIELDS) this.set(field, run.fields[field] ?? "");
    this.set("angle", run.fields.angle ?? 0);
    this.variationSettings = sanitizeVariations(run.fields.variations);
    this.wordSpacing = typeof run.fields.wordSpacing === "number" ? run.fields.wordSpacing : 0;
    this.fittedStretch = run.fields.stretch;
    this.renderVariableAxes(true);
    this.lastCurve = this.number("curve");
    this.detection = null;
    const img = this.image();
    this.straight = !this.arc && img ? detectStraight(img, run.region) : null;
    this.input("embed").checked = run.embedded;
    this.shell.querySelector("details")!.open = true;
    this.clearSuggestions();
    this.paint();
    this.mark();
    this.status("Correct the text and fit it again if needed, then save the changes.");
    this.input("words").focus();
  }

  private apply() {
    this.notice = "";
    const current = this.rendered();
    if (!current || !this.region || !this.words || !this.validFamily || (!this.editing && !this.selected.size)) return;
    const doc = new DOMParser().parseFromString(current.svg, "image/svg+xml");
    const root = doc.documentElement;
    const outlineNodes = Array.from(root.querySelectorAll(SHAPES)).filter(node => this.selected.has(node.id));
    const previous = this.editing ? doc.getElementById(this.editing) : null;
    if (!previous && !outlineNodes.length) return;
    let id = previous?.id ?? `plate-live-text-${this.drafts.length + 1}`;
    if (!previous) {
      while (doc.getElementById(id) || doc.getElementById(`${id}-baseline`)) id += "-run";
    }
    const group = this.textNodes(doc, id);
    group.setAttribute("data-plate-text", "");
    group.setAttributeNS(INK, "inkscape:label", this.words);
    let style: Element | null = null;
    const uploaded = this.font?.face.family === this.family ? this.font : null;
    if (uploaded && this.input("embed").checked) {
      style = element(doc, "style");
      const weight = this.input("weight").value;
      style.textContent = `@font-face{font-family:${fontFamily(this.family)};font-weight:${weight};src:url(data:${uploaded.mime};base64,${base64(uploaded.data)})}`;
    } else if (!uploaded && previous?.querySelector("text")?.getAttribute("font-family") === this.family) {
      style = previous.querySelector("style");
    }
    if (style) {
      const defs = group.querySelector("defs") ?? element(doc, "defs");
      defs.append(style);
      if (!defs.parentNode) group.prepend(defs);
    }
    if (previous) previous.replaceWith(group);
    else {
      let reason = "The selection could not be replaced safely.";
      if (!replaceOutlines(doc, group, this.selected, this.artworkBounds(), this.measureTextGroup(group), this.canvasBackgrounds(),
        message => { reason = message; })) {
      this.status(reason + " Adjust the selection or keep the outlines.");
      return;
      }
    }
    const wasEditing = this.editing !== null, kept = this.words;
    const runs = new Map(this.drafts.at(-1)?.runs);
    const fields = this.currentFields();
    runs.set(id, { region: this.region, fields, embedded: !!style });
    this.updateFontHints(doc, runs);
    const result = { ...current, svg: new XMLSerializer().serializeToString(doc), layers: layerTree(root) };
    this.drafts.push({ result, runs });
    this.editing = null;
    this.selected.clear();
    this.region = null;
    this.update(result, true);
    this.mark();
    this.paint();
    this.showRuns();
    this.showProposals();
    this.showReview();
    this.status(`Kept “${kept}” as editable text. Choose another line, edit this text, or download your SVG.`);
    if (!wasEditing) this.advance(kept);
  }

  /** After keeping a line, moves straight on to the next line PLATE found. */
  private advance(kept: string) {
    const next = this.found.find(c => !this.keptRun(c.region) && !(this.region && overlap(c.region, this.region) > 0.8));
    if (next) {
      this.chooseRegion(next.region, next.words, `Kept “${kept}”. Next: “${next.words}”.`);
      return;
    }
    this.status(`Kept “${kept}”. ${this.found.length ? "That was the last line PLATE found. " : ""}` +
      "Draw a box around any other lettering, or download your SVG.");
  }

  private undo() {
    if (!this.drafts.length || !this.root) return;
    this.drafts.pop();
    this.editing = null;
    this.region = null;
    this.selected.clear();
    this.update(this.rendered()!, this.drafts.length > 0);
    this.mark();
    this.paint();
    this.showRuns();
    this.showProposals();
    this.showReview();
    this.status("Previous SVG restored.");
  }
}
