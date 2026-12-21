import type { ConvertResult, LayerInfo } from "./protocol.js";
import type { FontSources } from "./png-export.js";
import { arcFromFields, arcPath, arcStartOffset, arcToFields, cropLine, detectArc, detectStraight, findLineCandidates, fitFonts, fitOnArc, fontFamily, lineLetterImage, lineOcrCanvas, onArcBand, onLineBand, regionTarget, unrollArc, unrollArcImage } from "./text-fit.js";
import type { Arc, ArcDetection, FontChoice, Region, TextFit, LineDetection, LineCandidate } from "./text-fit.js";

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
const RUN_FIELDS = ["words", "family", "weight", "font-style", "size", "tracking", "x", "baseline", "curve", "arc", "colour", "spacing"] as const;
interface Run {
  region: Region;
  fields: Record<(typeof RUN_FIELDS)[number], string>;
  embedded: boolean;
}
interface TextRevision {
  result: ConvertResult;
  runs: Map<string, Run>;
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

function contains(r: Region, box: DOMRect) {
  return box.width + box.height > 0 && box.x >= r.x - 1 && box.y >= r.y - 1 &&
    box.x + box.width <= r.x + r.width + 1 && box.y + box.height <= r.y + r.height + 1;
}

function base64(buffer: ArrayBuffer) {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 8192) binary += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(binary);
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
  private fontSearch = 0;
  private googleFamilies = new Set<string>();
  private detection: ArcDetection | null = null;
  /** The letters of a straight line, apart from other shapes in the box. */
  private straight: LineDetection | null = null;
  /** Lines of lettering PLATE found by itself, confirmed by reading them. */
  private found: { region: Region; words: string }[] = [];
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
      .then((rows: { family: string }[]) => {
        if (this.stop.signal.aborted) return;
        const list = doc.getElementById("google-font-families");
        for (const { family } of rows) {
          this.googleFamilies.add(family);
          const option = doc.createElement("option");
          option.value = family;
          list?.append(option);
        }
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
    this.button("ocr").addEventListener("click", () => void this.ocr(), options);
    this.button("fit").addEventListener("click", () => this.fit(false), options);
    this.button("suggest").addEventListener("click", () => void this.findGoogleFonts(true), options);
    this.button("apply").addEventListener("click", () => this.apply(), options);
    this.button("undo").addEventListener("click", () => this.undo(), options);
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
      if (this.region && this.words) this.fit(false, true);
      this.paint();
      this.controls();
    }, options);
    this.input("font-file").addEventListener("change", () => void this.loadFont(), options);
    this.input("family").addEventListener("input", () => { this.fontSearch++; this.syncFont(); }, options);
    this.input("family").addEventListener("change", () => {
      if (this.region && this.words && this.validFamily) void this.useTypedFont();
    }, options);
    this.input("words").addEventListener("change", () => {
      if (!this.editing && this.region && this.words && this.validFamily) {
        this.fit(false, true);
        void this.findGoogleFonts();
      }
    }, options);
    this.input("words").addEventListener("input", () => { this.fontSearch++; }, options);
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
    this.shell.querySelector("[role=status]")!.textContent = this.notice ? `${this.notice} ${message}` : message;
  }
  private number(name: string) {
    const input = this.input(name);
    const value = input.valueAsNumber;
    return Number.isFinite(value) ? Math.max(Number(input.min || -10000), Math.min(Number(input.max || 10000), value)) : 0;
  }
  private set(name: string, value: number | string) {
    this.input(name).value = typeof value === "number" ? String(Math.round(value * 100) / 100) : value;
  }
  private get words() { return this.input("words").value.trim().replace(/\s+/g, " "); }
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
    this.generation++;
    this.notice = "";
    this.root = result;
    this.region = null;
    this.drafts = [];
    this.editing = null;
    this.selected.clear();
    this.finishDrawing();
    this.shell.hidden = !result;
    this.shell.querySelector("details")!.open = true;
    this.set("words", "");
    this.setCurve(0, "");
    this.detection = null;
    this.straight = null;
    this.clearSuggestions();
    this.paint();
    this.mark();
    this.showRuns();
    this.status("");
    if (result) void this.scan();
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
    const key = fingerprint(img);
    if (key === this.foundKey) { this.paint(); return; }
    const ticket = ++this.scanning;
    this.foundKey = key;
    this.found = [];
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
      const results = await readLines(strips.map(s => s.canvas));
      if (ticket !== this.scanning || key !== this.foundKey) return;
      this.found = strips.flatMap(({ candidate }, i) => {
        const { words, confidence } = results[i]!;
        const letters = words.replace(/[^\p{L}\p{N}]/gu, "").length;
        // Rays, dashes and ornaments read as a few stray characters, if anything.
        const plausible = letters >= 2 && letters >= 0.5 * candidate.pieces && letters <= 2.5 * candidate.pieces &&
          confidence >= (candidate.uniform ? 88 : 50);
        return plausible ? [{ region: candidate.region, words: words.slice(0, 140) }] : [];
      }).sort((a, b) => a.region.y - b.region.y || a.region.x - b.region.x);
    } catch {
      return;
    }
    this.paint();
    if (!this.region && this.found.length) {
      this.status(`Found ${this.found.length} ${this.found.length === 1 ? "line" : "lines"} of lettering. ` +
        "Click one in Source to start, or draw a box around anything it missed.");
    } else if (!this.region) this.status("");
  }

  /** A straightened, letters-only image of the line in a region, for reading. */
  private readable(img: HTMLImageElement, region: Region): HTMLCanvasElement | null {
    try {
      const arc = detectArc(img, region);
      if (arc) return unrollArc(img.ownerDocument, region, arc);
      const line = detectStraight(img, region);
      return line ? lineOcrCanvas(img, region, line.target) : null;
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
    let best: { region: Region; words: string } | null = null;
    for (const c of this.found) {
      const r = c.region;
      if (pt.x < r.x || pt.y < r.y || pt.x > r.x + r.width || pt.y > r.y + r.height) continue;
      if (!best || r.width * r.height < best.region.width * best.region.height) best = c;
    }
    return best;
  }

  private pick(c: { region: Region; words: string }) {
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
    this.button("ocr").disabled = !ready || this.ocrBusy;
    this.button("fit").disabled = !ready || !this.words || !this.validFamily;
    this.button("suggest").disabled = !ready || !this.words;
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
        this.set("size", line.height * 1.35);
        this.set("x", line.box.x);
        this.set("baseline", line.a + line.b * (line.box.x + line.box.width / 2));
        this.set("colour", line.colour);
      }
    }
    const detection = this.detection, straight = this.straight;
    for (const node of this.svgPane.querySelectorAll<SVGGraphicsElement>(SHAPES)) {
      if (node.closest("defs")) continue;
      const box = node.getBBox();
      // A box around lettering also takes in nearby art; keep to the letters.
      if (!contains(r, box)) continue;
      if (detection ? onArcBand(detection.arc, detection.height, detection.span, box) :
        straight ? onLineBand(straight, box) : true) this.selected.add(node.id);
    }
    this.status((this.detection ? "Curved line detected. " : "") +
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

  private async ocr() {
    const image = this.image();
    if (!image || !this.region || this.ocrBusy) return;
    const generation = this.generation;
    const previous = this.words;
    const curveKey = `${this.number("curve")}|${this.input("arc").value}`;
    const arc = this.arc;
    this.ocrBusy = true;
    this.controls();
    this.status("Reading this region on your device…");
    try {
      let region: HTMLCanvasElement;
      if (arc) {
        // Straighten the arc into a flat strip of letters; OCR reads straight lines only.
        const detection = this.detection ?? this.manualDetection(image, this.region, arc);
        region = unrollArc(image.ownerDocument, this.region, detection);
      } else {
        // Only the letters of the line: art caught in a loose box would be read as text.
        region = lineOcrCanvas(image, this.region, this.straight?.target);
      }
      const { readLine } = await import("./text-ocr.js");
      const { words, confidence } = await readLine(region);
      if (generation !== this.generation || previous !== this.words ||
        curveKey !== `${this.number("curve")}|${this.input("arc").value}`) return;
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
      if (generation !== this.generation && this.region && !this.words) void this.ocr();
    }
  }

  private clearSuggestions() { this.shell.querySelector("[data-font-results]")!.replaceChildren(); }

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
        await loadGoogleFace({ family, weight: this.input("weight").value,
          style: this.input("font-style").value === "italic" ? "italic" : "normal" });
      } catch {
        this.status(`Could not load ${family}. Check your connection or upload the font.`);
        return;
      }
    }
    if (ticket === this.fontSearch && family === this.family) this.fit(false, true);
  }

  private async findGoogleFonts(manual = false) {
    const image = this.image(), region = this.region, words = this.words;
    if (!image || !region || !words) return;
    const ticket = ++this.fontSearch;
    this.status("Checking the font identification index…");
    try {
      const availability = await fetch(new URL("./fonts/fontid/available.json", import.meta.url))
        .then(r => r.ok ? r.json() as Promise<{ available: boolean }> : { available: false });
      if (!availability.available) {
        if (ticket !== this.fontSearch) return;
        if (manual) this.fit(true);
        this.status(manual ? "FontID model is not installed yet. Showing available local font matches." :
          "Text fitted. Font identification will be available when the FontID model is installed.");
        return;
      }
      this.status("Identifying the font on your device. The first search loads the model.");
      const url = new URL("./fontid.js", import.meta.url).href;
      const { identify } = await import(url) as typeof import("./fontid.js");
      const googleUrl = new URL("./google-fonts.js", import.meta.url).href;
      const { loadGoogleFace } = await import(googleUrl) as typeof import("./google-fonts.js");
      const arc = this.arc;
      // The letters alone, in their own colours: other shapes in the box would be
      // matched as if they were part of the font.
      const canvas = arc && this.detection ? unrollArcImage(image, region, this.detection)
        : this.straight ? lineLetterImage(image, region, this.straight) : cropLine(image, region, 1024).canvas;
      const candidates = await identify(canvas);
      if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
      const installed = new Set(candidates.map(hit => hit.family_name).filter(family => this.installed(family)));
      const usable = (hit: { family_name: string }) => installed.has(hit.family_name) || this.googleFamilies.has(hit.family_name);
      const loaded = await Promise.all(candidates.filter(usable).slice(0, 4).map(async hit => {
        const name = hit.style_name.toLowerCase();
        const weight = /black|heavy/.test(name) ? "900" : /extra.?bold/.test(name) ? "800" :
          /semi.?bold/.test(name) ? "600" : /bold/.test(name) ? "700" :
          /medium/.test(name) ? "500" : /light/.test(name) ? "300" : "400";
        const face: FontChoice = { family: hit.family_name, weight, style: /italic|oblique/.test(name) ? "italic" : "normal" };
        // Fonts installed on this device are used as they are; Google Fonts are loaded.
        if (installed.has(hit.family_name)) return face;
        try { await loadGoogleFace(face); return face; } catch { return null; }
      }));
      if (ticket !== this.fontSearch || words !== this.words || region !== this.region) return;
      const faces = loaded.filter((face): face is FontChoice => face !== null);
      if (faces.length) this.fit(true, false, faces);
      else this.clearSuggestions();
      const list = this.shell.querySelector("[data-font-results]")!;
      for (const hit of candidates.filter(hit => !usable(hit))) {
        const label = this.shell.ownerDocument.createElement("p");
        label.textContent = `${hit.style_name}${hit.foundry ? ` · ${hit.foundry}` : ""} — upload the font to fit it.`;
        list.append(label);
      }
      if (!faces.length) this.status("Font matches found. Upload a font file to fit a commercial match.");
    } catch {
      if (ticket !== this.fontSearch) return;
      this.fit(true);
      this.status("FontID search unavailable. Showing available local font matches.");
    }
  }

  private fit(suggest: boolean, optimizeWeight = false, choices?: FontChoice[]) {
    const image = this.image(), region = this.region;
    if (!image || !region || !this.words) return;
    const available = this.availableFonts();
    const weight = this.input("weight").value;
    const faces = choices ?? (suggest
      ? available.flatMap(family => ["400", "700"].map(weight => ({ family, weight })))
      : (optimizeWeight && !this.googleFamilies.has(this.family) ? ["400", "700"] : [weight])
        .map(weight => ({ family: this.family, weight,
          style: this.input("font-style").value === "italic" ? "italic" as const : "normal" as const })));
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
          const top = ranked.slice(0, 6);
          fits = fitOnArc(doc, region, detection.target, arc, detection, this.words, top);
        } else {
          fits = fitOnArc(doc, region, detection.target, arc, detection, this.words, faces);
        }
        colour = detection.colour;
      } else {
        ({ fits, colour } = fitFonts(image, region, this.words, faces, this.straight?.target));
        if (this.straight) colour = this.straight.colour;
      }
      const best = fits[0];
      if (!best) return;
      this.set("colour", colour);
      this.clearSuggestions();
      this.useFit(best);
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
          button.addEventListener("click", () => this.useFit(result));
          list.append(button);
        }
      }
    } catch (error) {
      this.status(error instanceof Error ? error.message : "The font could not be fitted.");
    }
  }

  private useFit(fit: TextFit) {
    if (fit.curve !== undefined && fit.arc !== undefined) this.setCurve(fit.curve, fit.arc);
    this.set("family", fit.family);
    this.input("font-picker").value = fit.family;
    this.set("weight", fit.weight);
    this.set("font-style", fit.style ?? "normal");
    this.set("size", fit.size);
    this.set("tracking", fit.tracking);
    this.set("x", fit.x);
    this.set("baseline", fit.baseline);
    this.set("spacing", fit.offsets.map(value => Number(value.toFixed(2))).join(", "));
    this.status(`Fitted ${fit.family}. Source ink overlap ${Math.round(fit.score * 100)}%. Compare the overlay before replacing outlines.`);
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

  private syncFont() {
    // The uploaded face is available under the filename alias. Other typed names
    // refer to installed fonts and leave the upload ready for reuse by alias.
    this.controls();
  }

  private textNodes(doc: Document, id: string) {
    const wrapped = element(doc, "g", { id, "data-name": this.words });
    const text = element(doc, "text", { "data-name": "Live text", fill: this.input("colour").value, "font-family": this.family,
      "font-size": String(this.number("size")), "font-weight": this.input("weight").value,
      "font-style": this.input("font-style").value || "normal",
      "letter-spacing": String(this.number("tracking")), "font-kerning": "normal" });
    let run = text;
    const x = this.number("x"), baseline = this.number("baseline");
    const arc = this.arc;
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
    }
    const spacing = this.input("spacing").value.trim();
    if (spacing && /^-?\d+(?:\.\d+)?(?:[ ,]+-?\d+(?:\.\d+)?)*$/.test(spacing)) {
      const span = element(doc, "tspan", { dx: spacing.replaceAll(",", " ") });
      run.append(span);
      run = span;
    }
    run.textContent = this.words;
    wrapped.append(text);
    return wrapped;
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
    for (const [id, run] of this.drafts.at(-1)?.runs ?? []) {
      const button = this.shell.ownerDocument.createElement("button");
      button.type = "button";
      button.textContent = `Edit “${run.fields.words}”`;
      button.addEventListener("click", () => this.edit(id));
      list.append(button);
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
    group.setAttributeNS(ADOBE, "i:layer", "yes");
    group.setAttributeNS(INK, "inkscape:groupmode", "layer");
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
      let top = outlineNodes.at(-1)!;
      while (top.parentElement && top.parentElement !== root) top = top.parentElement;
      top.after(group);
    }
    for (const node of outlineNodes) {
      let parent = node.parentElement;
      node.remove();
      while (parent && parent !== root && parent.localName === "g" && !parent.children.length) {
        const next = parent.parentElement;
        parent.remove();
        parent = next;
      }
    }
    const wasEditing = this.editing !== null, kept = this.words;
    const result = { ...current, svg: new XMLSerializer().serializeToString(doc), layers: layerTree(root) };
    const runs = new Map(this.drafts.at(-1)?.runs);
    const fields = Object.fromEntries(RUN_FIELDS.map(field => [field, this.input(field).value])) as Run["fields"];
    runs.set(id, { region: this.region, fields, embedded: !!style });
    this.drafts.push({ result, runs });
    this.editing = null;
    this.selected.clear();
    this.region = null;
    this.update(result, true);
    this.mark();
    this.paint();
    this.showRuns();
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
    this.status("Previous SVG restored.");
  }
}
