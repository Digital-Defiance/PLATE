/**
 * PNG download: draws the current SVG, live text included, into a PNG in the
 * browser. Live text needs its fonts inside the SVG for this, because an SVG
 * drawn as an image can't use web fonts the page loaded (fonts installed on the
 * device are available as they are), so Google and uploaded fonts are inlined
 * into the copy that is drawn. The downloaded SVG itself is unchanged.
 */
import { DEFAULT_BASE_NAME, sourceBaseName } from "./download.js";
import type { ConvertResult } from "./protocol.js";

const SVG_NS = "http://www.w3.org/2000/svg";
/** Browsers refuse or blank canvases much past this many pixels on a side. */
const MAX_SIDE = 8192;

export interface FontSources {
  /** A font file the user uploaded, under the family name it was given. */
  uploaded: { family: string; data: ArrayBuffer; mime: string } | null;
  /** Families that come from Google Fonts. */
  google: ReadonlySet<string>;
}

export function pngFilename(sourceFilename: string): string {
  return `${sourceBaseName(sourceFilename) || DEFAULT_BASE_NAME}.png`;
}

/** The SVG's own size in user units, from its viewBox or width and height. */
export function svgSize(svg: string): { width: number; height: number } {
  const root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement;
  const box = (root.getAttribute("viewBox") ?? "").trim().split(/[\s,]+/).map(Number);
  if (box.length === 4 && box[2]! > 0 && box[3]! > 0) return { width: box[2]!, height: box[3]! };
  const width = parseFloat(root.getAttribute("width") ?? ""), height = parseFloat(root.getAttribute("height") ?? "");
  return width > 0 && height > 0 ? { width, height } : { width: 1024, height: 1024 };
}

const base64 = (buffer: ArrayBuffer) => {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
};

async function inlineFonts(doc: Document, fonts: FontSources) {
  const root = doc.documentElement;
  const existing = Array.from(root.querySelectorAll("style"), style => style.textContent ?? "").join("\n");
  const faces = new Map<string, { family: string; weight: string; style: string; text: string; hasVar: boolean }>();
  for (const node of root.querySelectorAll("text")) {
    const family = (node.getAttribute("font-family") ?? "").split(",")[0]!.replace(/["']/g, "").trim();
    if (!family) continue;
    const weight = node.getAttribute("font-weight") || "400", style = node.getAttribute("font-style") || "normal";
    const hasVar = /font-variation-settings\s*:/.test(node.getAttribute("style") ?? "");
    const key = `${family}|${weight}|${style}`;
    const face = faces.get(key) ?? { family, weight, style, text: "", hasVar: false };
    face.text += node.textContent ?? "";
    if (hasVar) face.hasVar = true;
    faces.set(key, face);
  }
  const rules: string[] = [];
  for (const face of faces.values()) {
    // Already embedded in the SVG (an uploaded font with "Embed" ticked).
    if (new RegExp(`font-family:\\s*["']?${face.family.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}["']?`).test(existing)) continue;
    if (fonts.uploaded?.family === face.family) {
      rules.push(`@font-face{font-family:"${face.family}";font-weight:${face.weight};font-style:${face.style};` +
        `src:url(data:${fonts.uploaded.mime};base64,${base64(fonts.uploaded.data)})}`);
    } else if (fonts.google.has(face.family)) {
      try {
        const url = new URL("./google-fonts.js", import.meta.url).href;
        const { inlineGoogleFace } = await import(url) as typeof import("./google-fonts.js");
        rules.push(await inlineGoogleFace({
          family: face.family,
          weight: face.weight,
          style: face.style === "italic" ? "italic" : "normal",
          ...(face.hasVar ? { weightRange: [100, 900] as [number, number] } : {}),
        }, face.text));
      } catch {
        // Offline: the PNG falls back to an installed font for this text.
      }
    }
  }
  if (!rules.length) return;
  const style = doc.createElementNS(SVG_NS, "style");
  style.textContent = rules.join("\n");
  let defs = root.querySelector(":scope > defs");
  if (!defs) {
    defs = doc.createElementNS(SVG_NS, "defs");
    root.prepend(defs);
  }
  defs.append(style);
}

/** Return a self-contained SVG copy with all referenced Google/uploaded live text fonts embedded. */
export async function embedSvgFonts(svg: string, fonts: FontSources): Promise<string> {
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  await inlineFonts(doc, fonts);
  return new XMLSerializer().serializeToString(doc);
}

/** Draws an SVG into a PNG at `scale` times its own size (capped at 8192 px a side). */
export async function svgToPng(svg: string, scale: number, fonts: FontSources): Promise<Blob> {
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml");
  const root = doc.documentElement;
  const { width, height } = svgSize(svg);
  const fit = Math.min(scale, MAX_SIDE / width, MAX_SIDE / height);
  const W = Math.max(1, Math.round(width * fit)), H = Math.max(1, Math.round(height * fit));
  if (!root.getAttribute("viewBox")) root.setAttribute("viewBox", `0 0 ${width} ${height}`);
  root.setAttribute("width", String(W));
  root.setAttribute("height", String(H));
  await inlineFonts(doc, fonts);
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(doc)], { type: "image/svg+xml" }));
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    canvas.getContext("2d")!.drawImage(img, 0, 0, W, H);
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("The PNG could not be created.")), "image/png"));
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** The Download PNG button and its size choice, beside Download SVG. */
export class PngDownload {
  private current: { svg: string; filename: string } | null = null;
  private readonly button: HTMLButtonElement | null;
  private readonly scale: HTMLSelectElement | null;
  private readonly onClick = () => void this.save();

  constructor(private readonly doc: Document, private readonly fonts: () => FontSources) {
    this.button = doc.getElementById("download-png") as HTMLButtonElement | null;
    this.scale = doc.getElementById("png-scale") as HTMLSelectElement | null;
    this.button?.addEventListener("click", this.onClick);
    this.reset();
  }

  setResult(result: ConvertResult, sourceFilename: string) {
    this.current = { svg: result.svg, filename: sourceFilename };
    if (this.button) this.button.disabled = false;
    const { width, height } = svgSize(result.svg);
    for (const option of this.scale?.options ?? []) {
      const fit = Math.min(Number(option.value), MAX_SIDE / width, MAX_SIDE / height);
      option.textContent = `${option.value}× (${Math.round(width * fit)} × ${Math.round(height * fit)} px)`;
    }
  }

  reset() {
    this.current = null;
    if (this.button) this.button.disabled = true;
  }

  dispose() {
    this.button?.removeEventListener("click", this.onClick);
  }

  private async save() {
    const current = this.current, button = this.button;
    if (!current || !button) return;
    const label = button.textContent;
    button.disabled = true;
    button.textContent = "Creating PNG…";
    try {
      const blob = await svgToPng(current.svg, Number(this.scale?.value || 2), this.fonts());
      const url = URL.createObjectURL(blob);
      const anchor = this.doc.createElement("a");
      anchor.href = url;
      anchor.download = pngFilename(current.filename);
      this.doc.body.append(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (error) {
      button.title = error instanceof Error ? error.message : "The PNG could not be created.";
    } finally {
      button.textContent = label;
      button.disabled = this.current === null;
    }
  }
}
