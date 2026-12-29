/**
 * Preview — render the source image, the converted SVG, the top-level layer
 * list, and any warnings into the Browser_Shell's existing DOM (main thread;
 * design Component 1 "show source vs SVG side by side with the layer list").
 *
 * This module owns the result view only. It is handed a {@link ConvertResult}
 * (the JSON-serialisable dict `plate.web.convert_bytes` returns, typed in
 * `./protocol.ts`) plus the source image bytes + filename the user uploaded,
 * and it fills the panes the static shell (`web/index.html`, task 6.1) already
 * ships: `#source-preview`, `#svg-preview`, `#layer-list`, `#messages`, and the
 * `#result[data-ready]` toggle. It never calls the engine or the worker; all
 * heavy work stays in the Conversion_Worker (Property 5: non-blocking main
 * thread). Rendering is cheap DOM work only.
 *
 * What it satisfies (Requirement 7):
 *   - 7.1 source image and SVG preview side by side, each at native aspect
 *     ratio without distortion. The shell's CSS (`.preview-body :where(img,svg)`
 *     with `height/width: auto`) does the no-distortion part; this module only
 *     injects an `<img>` (source) and the SVG markup (converted output) into the
 *     two panes and flips `#result[data-ready]` so they show together.
 *   - 7.2 render the top-level layer list from the result's layer summary in the
 *     summary's order (the glue returns it bottom->top paint order), showing each
 *     layer's name, using the shell's `.layer-item`/`.layer-kind` markup.
 *   - 7.3 a zero-layer summary shows an empty-state message (`.layer-empty`) and
 *     renders no `.layer-item` entries.
 *   - 7.6 each result warning renders as its own visible entry in `#messages`.
 *
 * Design decisions that matter:
 *   - Plain DOM, no framework; `document` is injectable so the renderer can be
 *     exercised in Node without a real browser (mirrors `settings.ts`/`links.ts`
 *     and keeps task 9.3's suite able to drive it against a DOM stub).
 *   - The SVG preview is the engine's exact SVG text, injected as markup so the
 *     browser renders it natively (design: "browsers render the SVG preview
 *     natively"; the preview must reflect the ACTUAL converted output, so the
 *     result's `svg` string is used verbatim, never re-derived).
 *   - The source image is shown from an object URL over the uploaded bytes; the
 *     URL is revoked on the next render and on {@link Preview.clear} so a long
 *     session converting many images does not leak blob URLs.
 *   - The download control is task 9.2 (`web/src/download.ts`); the pre-convert
 *     JPEG/noise warning is task 10.1 (`web/src/warnings.ts`). This module only
 *     surfaces the RESULT's own `warnings` and leaves those seams alone.
 */

import type { ConvertResult, ConvertStats, LayerInfo } from "./protocol.js";
import {
  applySvgColorMap,
  buildDarkModeColorMap,
  extractSvgPalette,
  formatCssVariables,
  replaceSvgColor,
} from "./palette-bar.js";
import { describeVectorSummary } from "./vector-summary.js";

/** Default base name used for the source `<img>` alt text when none is known. */
const DEFAULT_SOURCE_ALT = "Source image";

/** Message the layer pane shows when the result has zero top-level layers (7.3). */
export const NO_LAYERS_MESSAGE = "No layers in this result.";

/** The DOM element ids the static shell (`web/index.html`) reserves for us. */
export const PREVIEW_ELEMENT_IDS = {
  result: "result",
  sourcePreview: "source-preview",
  svgPreview: "svg-preview",
  layerList: "layer-list",
  messages: "messages",
} as const;

/** Short, human-friendly label for each layer kind (shown in `.layer-kind`). */
const LAYER_KIND_LABELS: Record<LayerInfo["kind"], string> = {
  layer: "Layer",
  group: "Group",
  shape: "Shape",
};

/** The source image to render alongside the SVG: the user's uploaded bytes. */
export interface PreviewSource {
  /** Raw uploaded file bytes (the same bytes handed to the worker). */
  imageBytes: Uint8Array;
  /** Original filename; drives the `<img>` alt text and MIME guess. */
  filename: string;
}

/**
 * The shell DOM elements the renderer writes into. Resolved once from the
 * document (via {@link resolvePreviewElements}) or supplied directly in a test.
 */
export interface PreviewElements {
  /** `#result`: the container toggled via `data-ready` (7.1). */
  result: HTMLElement;
  /** `#source-preview`: pane for the uploaded image (7.1). */
  sourcePreview: HTMLElement;
  /** `#svg-preview`: pane for the converted SVG markup (7.1). */
  svgPreview: HTMLElement;
  /** `#layer-list`: the `<ul>` the layer entries go into (7.2, 7.3). */
  layerList: HTMLElement;
  /** `#messages`: where result warnings render as entries (7.6). */
  messages: HTMLElement;
}

/**
 * The minimal object-URL surface the renderer needs. Injectable so a Node test
 * can supply a fake without a DOM `URL` global; defaults to the ambient `URL`.
 */
export interface ObjectUrlApi {
  createObjectURL(blob: Blob): string;
  revokeObjectURL(url: string): void;
}

/** Options for {@link Preview}. */
export interface PreviewOptions {
  /** Document used to create elements / resolve ids; defaults to global `document`. */
  document?: Document;
  /**
   * Pre-resolved shell elements. When omitted they are looked up by id from the
   * document (the production path against `web/index.html`).
   */
  elements?: PreviewElements;
  /** Object-URL API for the source `<img>`; defaults to the global `URL`. */
  objectUrl?: ObjectUrlApi;
  /**
   * Fired whenever an interactive layer control (hide/show, recolor, delete/restore)
   * mutates the live SVG DOM, passing a clean serialized SVG string stripped of
   * transient preview/highlight attributes.
   */
  onSvgChange?: (svg: string) => void;
}

/** Resolve a usable `document`, erroring clearly in a non-DOM environment. */
function resolveDocument(doc?: Document): Document {
  const resolved = doc ?? globalThis.document;
  if (!resolved) {
    throw new Error(
      "preview.ts needs a document; pass one explicitly in a non-DOM environment",
    );
  }
  return resolved;
}

/** Resolve a usable object-URL API, erroring clearly when none exists. */
function resolveObjectUrl(api?: ObjectUrlApi): ObjectUrlApi {
  const resolved = api ?? (globalThis.URL as unknown as ObjectUrlApi | undefined);
  if (!resolved || typeof resolved.createObjectURL !== "function") {
    throw new Error(
      "preview.ts needs an object-URL API; pass one via options.objectUrl in a non-DOM environment",
    );
  }
  return resolved;
}

/**
 * Look up the shell's preview elements by their fixed ids (`web/index.html`).
 * Throws a descriptive error naming any missing id so a shell/renderer drift is
 * caught immediately rather than silently no-op'ing.
 */
export function resolvePreviewElements(doc: Document): PreviewElements {
  const get = (id: string): HTMLElement => {
    const el = doc.getElementById(id);
    if (!el) {
      throw new Error(`preview.ts: missing shell element #${id}`);
    }
    return el;
  };
  return {
    result: get(PREVIEW_ELEMENT_IDS.result),
    sourcePreview: get(PREVIEW_ELEMENT_IDS.sourcePreview),
    svgPreview: get(PREVIEW_ELEMENT_IDS.svgPreview),
    layerList: get(PREVIEW_ELEMENT_IDS.layerList),
    messages: get(PREVIEW_ELEMENT_IDS.messages),
  };
}

/** Lowercase file extension without the dot, or "" when there is none. */
function extensionOf(filename: string): string {
  const dot = filename.lastIndexOf(".");
  if (dot < 0 || dot === filename.length - 1) return "";
  return filename.slice(dot + 1).toLowerCase();
}

/** Best-effort MIME type for the source blob from the filename extension. */
function mimeForFilename(filename: string): string {
  switch (extensionOf(filename)) {
    case "png":
      return "image/png";
    case "jpg":
    case "jpeg":
      return "image/jpeg";
    default:
      // Let the browser sniff; an empty type on a Blob is still renderable.
      return "";
  }
}

/** Number of drawable leaves; grouping folders are not counted as objects. */
function objectCount(layer: LayerInfo): number {
  if (layer.children?.length) return layer.children.reduce((total, child) => total + objectCount(child), 0);
  return layer.kind === "group" ? 0 : 1;
}

/** Resolve the SVG element matching a layer-tree order path, skipping defs/style. */
function findSvgElementByPath(svgRoot: Element | null, indexPath: readonly number[]): Element | null {
  if (!svgRoot || !indexPath.length) return null;
  let cur: Element | null = svgRoot;
  for (const idx of indexPath) {
    if (!cur?.children) return null;
    const kids: Element[] = Array.from(cur.children).filter(
      (n) => n.localName !== "defs" && n.localName !== "style",
    );
    cur = kids[idx] ?? null;
    if (!cur) return null;
  }
  return cur;
}

/** Normalize a solid #rgb or #rrggbb fill value for <input type="color">, else null. */
function solidHexColor(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const s = raw.trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(s)) return s;
  if (/^#[0-9a-f]{3}$/.test(s)) {
    return `#${s[1]}${s[1]}${s[2]}${s[2]}${s[3]}${s[3]}`;
  }
  return null;
}

/** Serialize an `<svg>` element while stripping transient UI attributes & zoom transforms. */
export function serializeCleanSvg(svgRoot: Element): string {
  const clone = (typeof svgRoot.cloneNode === "function"
    ? svgRoot.cloneNode(true)
    : svgRoot) as Element;
  if (clone !== svgRoot) {
    clone.removeAttribute?.("data-layer-highlight");
    clone.removeAttribute?.("data-text-selected");
    const rootStyle = (clone as unknown as HTMLElement).style;
    if (rootStyle?.transform) {
      rootStyle.transform = "";
      if (!clone.getAttribute("style")?.trim()) {
        clone.removeAttribute("style");
      }
    }
    if (typeof clone.querySelectorAll === "function") {
      for (const el of Array.from(clone.querySelectorAll("[data-layer-highlight], [data-text-selected]"))) {
        el.removeAttribute("data-layer-highlight");
        el.removeAttribute("data-text-selected");
      }
    }
  }
  if (typeof XMLSerializer !== "undefined") {
    return new XMLSerializer().serializeToString(clone);
  }
  return (clone as HTMLElement).outerHTML ?? "";
}

interface LayerBindContext {
  origParentOrder: WeakMap<Element, { parent: Element; order: number }>;
  svgToLayerItem: WeakMap<Element, HTMLLIElement>;
  onMutate: () => void;
}

/** Record original parent + child index for every element in an SVG subtree. */
function indexSvgTree(
  root: Element,
  origParentOrder: WeakMap<Element, { parent: Element; order: number }>,
): void {
  if (!root.children) return;
  const children: Element[] = Array.from(root.children);
  children.forEach((child, idx) => {
    origParentOrder.set(child, { parent: root, order: idx });
    indexSvgTree(child, origParentOrder);
  });
}

/** Re-insert a previously deleted SVG element at its exact original paint-order slot. */
function restoreDeletedElement(
  target: Element,
  origParentOrder: WeakMap<Element, { parent: Element; order: number }>,
): void {
  const info = origParentOrder.get(target);
  if (!info) return;
  const siblings: Element[] = Array.from(info.parent.children ?? []);
  const before = siblings.find(
    (sib) => (origParentOrder.get(sib)?.order ?? Number.POSITIVE_INFINITY) > info.order,
  );
  if (before && typeof info.parent.insertBefore === "function") {
    info.parent.insertBefore(target, before);
  } else {
    info.parent.appendChild(target);
  }
}

/** Preserve sibling paint order while exposing the actual nested object tree. */
function buildLayerItem(
  doc: Document,
  layer: LayerInfo,
  expandAll: boolean,
  svgRoot: Element | null = null,
  indexPath: number[] = [layer.order],
  depth = 0,
  ctx?: LayerBindContext,
): HTMLLIElement {
  const item = doc.createElement("li");
  item.className = "layer-item";
  item.setAttribute("data-order", String(layer.order));
  item.setAttribute("data-kind", layer.kind);

  const name = doc.createElement("span");
  name.className = "layer-name";
  // Engine names remain inert text, including at every nested level.
  name.textContent = layer.name;
  const kind = doc.createElement("span");
  kind.className = "layer-kind";
  kind.textContent = LAYER_KIND_LABELS[layer.kind] ?? layer.kind;

  // Optional interactive controls (highlight, hide/show, recolor, delete/restore) when backed by a live SVG DOM.
  const target = findSvgElementByPath(svgRoot, indexPath);
  const interactive = Boolean(
    target &&
      typeof item.addEventListener === "function" &&
      typeof target.setAttribute === "function",
  );
  const controls = interactive ? doc.createElement("span") : null;
  if (controls && target) {
    ctx?.svgToLayerItem.set(target, item);
    controls.className = "layer-controls";
    const initiallyHidden = target.getAttribute("display") === "none";
    const toggle = doc.createElement("button");
    toggle.type = "button";
    toggle.className = "layer-toggle";
    toggle.setAttribute("data-layer-toggle", "");
    toggle.setAttribute("aria-pressed", String(!initiallyHidden));
    toggle.setAttribute("aria-label", `Toggle visibility of ${layer.name}`);
    toggle.textContent = initiallyHidden ? "Hidden" : "Show";
    toggle.addEventListener("click", (ev) => {
      ev.stopPropagation();
      ev.preventDefault();
      const visible = toggle.getAttribute("aria-pressed") !== "true";
      toggle.setAttribute("aria-pressed", String(visible));
      toggle.textContent = visible ? "Show" : "Hidden";
      if (visible) target.removeAttribute("display");
      else target.setAttribute("display", "none");
      ctx?.onMutate();
    });
    controls.appendChild(toggle);

    const fillHex = (layer.children?.length ?? 0) === 0 ? solidHexColor(target.getAttribute("fill")) : null;
    if (fillHex) {
      const picker = doc.createElement("input");
      picker.type = "color";
      picker.className = "layer-color";
      picker.setAttribute("data-layer-color", "");
      picker.setAttribute("aria-label", `Recolor ${layer.name}`);
      picker.value = fillHex;
      picker.addEventListener("click", (ev) => ev.stopPropagation());
      picker.addEventListener("input", () => {
        target.setAttribute("fill", picker.value);
        ctx?.onMutate();
      });
      controls.appendChild(picker);
    }

    if (ctx && typeof target.remove === "function") {
      const delBtn = doc.createElement("button");
      delBtn.type = "button";
      delBtn.className = "layer-delete";
      delBtn.setAttribute("data-layer-delete", "");
      delBtn.setAttribute("aria-pressed", "false");
      delBtn.setAttribute("aria-label", `Delete ${layer.name}`);
      delBtn.textContent = "Delete";
      delBtn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        ev.preventDefault();
        const isDeleted = delBtn.getAttribute("aria-pressed") === "true";
        if (!isDeleted) {
          target.removeAttribute("data-layer-highlight");
          target.remove();
          delBtn.setAttribute("aria-pressed", "true");
          delBtn.setAttribute("aria-label", `Restore ${layer.name}`);
          delBtn.textContent = "Restore";
          item.setAttribute("data-layer-deleted", "true");
        } else {
          restoreDeletedElement(target, ctx.origParentOrder);
          delBtn.setAttribute("aria-pressed", "false");
          delBtn.setAttribute("aria-label", `Delete ${layer.name}`);
          delBtn.textContent = "Delete";
          item.removeAttribute("data-layer-deleted");
        }
        ctx.onMutate();
      });
      controls.appendChild(delBtn);
    }

    const setHighlight = (on: boolean) => {
      if (on || item.getAttribute("data-layer-selected") === "true") {
        target.setAttribute("data-layer-highlight", "true");
      } else {
        target.removeAttribute("data-layer-highlight");
      }
    };
    item.addEventListener("mouseenter", () => setHighlight(true));
    item.addEventListener("mouseleave", () => setHighlight(false));
  }

  const children = layer.children ?? [];
  if (children.length === 0) {
    item.appendChild(name);
    item.appendChild(kind);
    if (controls) item.appendChild(controls);
    return item;
  }

  item.className = "layer-item layer-branch";
  const group = doc.createElement("details");
  group.className = "layer-group";
  group.open = expandAll || depth === 0;
  const summary = doc.createElement("summary");
  summary.className = "layer-summary";
  const chevron = doc.createElement("span");
  chevron.className = "layer-chevron";
  chevron.setAttribute("aria-hidden", "true");
  chevron.textContent = "▸";
  summary.appendChild(chevron);
  summary.appendChild(name);
  summary.appendChild(kind);
  const count = objectCount(layer);
  const counter = doc.createElement("span");
  counter.className = "layer-count";
  counter.textContent = `${count} ${count === 1 ? "object" : "objects"}`;
  summary.appendChild(counter);
  if (controls) summary.appendChild(controls);
  group.appendChild(summary);

  const list = doc.createElement("ul");
  list.className = "layer-children";
  list.setAttribute("aria-label", `${layer.name} contents`);
  for (const child of children) {
    list.appendChild(
      buildLayerItem(doc, child, expandAll, svgRoot, [...indexPath, child.order], depth + 1, ctx),
    );
  }
  group.appendChild(list);
  item.appendChild(group);
  return item;
}

/**
 * Preview renderer for the Browser_Shell's result view. Construct it once (the
 * shell reuses a single instance), then call {@link Preview.render} with each
 * conversion result + its source image, or {@link Preview.clear} to reset the
 * view between conversions.
 */
export class Preview {
  private readonly doc: Document;
  private readonly els: PreviewElements;
  private readonly objectUrl: ObjectUrlApi;
  private readonly onSvgChange: ((svg: string) => void) | undefined;

  /** The live source object URL, tracked so it can be revoked (no blob leaks). */
  private sourceUrl: string | null = null;
  private zoomWired = false;
  private outlineWired = false;
  private canvasClickWired = false;
  private syncScrollLock = false;
  private currentZoom = 1;
  private lastStats: ConvertStats | null = null;
  private lastLayers: readonly LayerInfo[] = [];
  private baseArtworkSvg: string | null = null;
  private paletteEdited = false;
  private origParentOrder = new WeakMap<Element, { parent: Element; order: number }>();
  private svgToLayerItem = new WeakMap<Element, HTMLLIElement>();
  private selectedLayerItem: HTMLLIElement | null = null;
  private selectedSvgTarget: Element | null = null;

  constructor(options: PreviewOptions = {}) {
    this.doc = resolveDocument(options.document);
    this.els = options.elements ?? resolvePreviewElements(this.doc);
    this.objectUrl = resolveObjectUrl(options.objectUrl);
    this.onSvgChange = options.onSvgChange;
    this.wireZoomControls();
    this.wireOutlineToggle();
    this.wireCanvasSelection();
  }

  private optionalElement(id: string): HTMLElement | null {
    if (typeof this.doc.getElementById !== "function") return null;
    try {
      return this.doc.getElementById(id);
    } catch {
      return null;
    }
  }

  private wireOutlineToggle(): void {
    if (this.outlineWired) return;
    const btn = this.optionalElement("outline-view-toggle") as HTMLButtonElement | null;
    if (!btn || typeof btn.addEventListener !== "function") return;
    this.outlineWired = true;
    btn.addEventListener("click", () => {
      const next = btn.getAttribute("aria-pressed") !== "true";
      btn.setAttribute("aria-pressed", String(next));
      this.els.svgPreview.setAttribute("data-outline-view", next ? "true" : "false");
    });
  }

  private wireZoomControls(): void {
    if (this.zoomWired) return;
    if (typeof this.doc.getElementById !== "function") return;
    const bar = this.doc.getElementById("preview-zoom");
    if (!bar || typeof bar.querySelectorAll !== "function") return;
    const srcPane = this.els.sourcePreview;
    const svgPane = this.els.svgPreview;
    if (typeof srcPane.addEventListener !== "function" || typeof svgPane.addEventListener !== "function") return;
    this.zoomWired = true;
    const buttons = Array.from(bar.querySelectorAll<HTMLButtonElement>("button[data-zoom]"));
    const applyZoom = (zoom: number) => {
      this.currentZoom = zoom;
      for (const b of buttons) b.setAttribute("aria-pressed", String(Number(b.dataset.zoom) === zoom));
      for (const pane of [srcPane, svgPane]) {
        pane.setAttribute("data-zoomed", zoom > 1 ? "true" : "false");
        const media = pane.querySelector<HTMLElement>("img, svg");
        if (media?.style) {
          media.style.transform = zoom > 1 ? `scale(${zoom})` : "";
        }
        if (zoom === 1) {
          pane.scrollLeft = 0;
          pane.scrollTop = 0;
        }
      }
    };
    for (const b of buttons) {
      b.addEventListener("click", () => applyZoom(Number(b.dataset.zoom) || 1));
    }
    const syncScroll = (from: HTMLElement, to: HTMLElement) => {
      from.addEventListener("scroll", () => {
        if (this.syncScrollLock) return;
        this.syncScrollLock = true;
        to.scrollLeft = from.scrollLeft;
        to.scrollTop = from.scrollTop;
        this.syncScrollLock = false;
      });
    };
    syncScroll(srcPane, svgPane);
    syncScroll(svgPane, srcPane);
  }

  /** Clicking a shape directly on `#svg-preview` opens and selects its row in `#layer-list`. */
  private wireCanvasSelection(): void {
    if (this.canvasClickWired) return;
    const svgPane = this.els.svgPreview;
    if (typeof svgPane.addEventListener !== "function") return;
    this.canvasClickWired = true;
    svgPane.addEventListener("click", (event) => {
      const target = event.target as Element | null;
      if (!target) return;
      // Yield to TextEditor when editing live text or actively selecting outlines for a text box.
      if (typeof target.closest === "function" && target.closest("[data-plate-text]")) return;
      if (
        typeof this.els.sourcePreview.querySelector === "function" &&
        this.els.sourcePreview.querySelector(".text-overlay > rect")
      ) {
        return;
      }
      let cur: Element | null = target;
      while (cur && cur !== svgPane) {
        const row = this.svgToLayerItem.get(cur);
        if (row) {
          if (this.selectedLayerItem === row) {
            this.clearLayerSelection();
          } else {
            this.selectLayerTarget(cur, row);
          }
          return;
        }
        cur = cur.parentElement;
      }
      this.clearLayerSelection();
    });
  }

  private clearLayerSelection(): void {
    if (this.selectedLayerItem) {
      this.selectedLayerItem.removeAttribute("data-layer-selected");
      this.selectedLayerItem = null;
    }
    if (this.selectedSvgTarget) {
      this.selectedSvgTarget.removeAttribute("data-layer-highlight");
      this.selectedSvgTarget = null;
    }
  }

  private selectLayerTarget(svgEl: Element, row: HTMLLIElement): void {
    this.clearLayerSelection();
    this.selectedLayerItem = row;
    this.selectedSvgTarget = svgEl;
    row.setAttribute("data-layer-selected", "true");
    svgEl.setAttribute("data-layer-highlight", "true");
    if (typeof this.doc.querySelector === "function") {
      const outer = this.doc.querySelector<HTMLDetailsElement>("details.layers");
      if (outer) outer.open = true;
    }
    let anc: HTMLElement | null = row.parentElement;
    while (anc && anc !== this.els.layerList) {
      if (anc.localName === "details") {
        (anc as HTMLDetailsElement).open = true;
      }
      anc = anc.parentElement;
    }
    if (typeof row.scrollIntoView === "function") {
      row.scrollIntoView({ block: "nearest" });
    }
  }

  private emitSvgChange(refreshPalette = true): void {
    if (typeof this.els.svgPreview.querySelector !== "function") return;
    const svgRoot = this.els.svgPreview.querySelector("svg");
    if (!svgRoot) return;
    const clean = serializeCleanSvg(svgRoot);
    this.updateVectorSummary(clean);
    if (refreshPalette) this.renderPaletteBar();
    this.onSvgChange?.(clean);
  }

  private updateVectorSummary(svg: string): void {
    const summaryEl = this.optionalElement("vector-summary");
    if (!summaryEl) return;
    const summary = describeVectorSummary(svg, this.lastStats);
    summaryEl.textContent = summary.label;
    summaryEl.title = summary.tooltip;
  }

  private renderPaletteBar(): void {
    const bar = this.optionalElement("palette-bar");
    if (!bar || typeof bar.replaceChildren !== "function" || typeof this.els.svgPreview.querySelector !== "function") {
      return;
    }
    const svgRoot = this.els.svgPreview.querySelector("svg");
    if (!svgRoot) {
      bar.hidden = true;
      bar.replaceChildren();
      return;
    }
    const palette = extractSvgPalette(svgRoot);
    if (palette.length === 0) {
      bar.hidden = true;
      bar.replaceChildren();
      return;
    }
    bar.hidden = false;

    const label = this.doc.createElement("span");
    label.className = "palette-bar__label";
    label.textContent = "Colors";

    const chips = palette.slice(0, 12).map((entry) => {
      const chip = this.doc.createElement("label");
      chip.className = "palette-chip";
      chip.title = `${entry.hex} (${entry.count} ${entry.count === 1 ? "object" : "objects"}) — click to recolor all`;
      const input = this.doc.createElement("input");
      input.type = "color";
      input.setAttribute("data-palette-color", entry.hex);
      input.setAttribute("aria-label", `Replace color ${entry.hex}`);
      input.value = entry.hex;
      let currentHex = entry.hex;
      input.addEventListener("input", () => {
        const nextHex = input.value.toLowerCase();
        if (replaceSvgColor(svgRoot, currentHex, nextHex) > 0) {
          currentHex = nextHex;
          input.setAttribute("data-palette-color", currentHex);
          this.paletteEdited = true;
          resetBtn.hidden = false;
          this.renderLayers(this.lastLayers);
          this.emitSvgChange(false);
        }
      });
      const count = this.doc.createElement("span");
      count.className = "palette-count";
      count.textContent = String(entry.count);
      chip.appendChild(input);
      chip.appendChild(count);
      return chip;
    });

    const actions = this.doc.createElement("span");
    actions.className = "palette-actions";

    const darkBtn = this.doc.createElement("button");
    darkBtn.type = "button";
    darkBtn.setAttribute("data-palette-dark", "");
    darkBtn.textContent = "Dark-mode variant";
    darkBtn.title = "Remap dark inks to crisp light tones and light grounds to deep slate";
    darkBtn.addEventListener("click", () => {
      const curPalette = extractSvgPalette(svgRoot);
      const map = buildDarkModeColorMap(curPalette);
      if (applySvgColorMap(svgRoot, map) > 0) {
        this.paletteEdited = true;
        if (typeof this.doc.querySelector === "function") {
          this.doc.querySelector<HTMLButtonElement>('#preview-backdrop [data-backdrop="#000000"]')?.click();
        }
        this.renderLayers(this.lastLayers);
        this.emitSvgChange(true);
      }
    });

    const copyCssBtn = this.doc.createElement("button");
    copyCssBtn.type = "button";
    copyCssBtn.setAttribute("data-palette-copy-css", "");
    copyCssBtn.textContent = "Copy CSS colors";
    copyCssBtn.addEventListener("click", () => {
      const css = formatCssVariables(extractSvgPalette(svgRoot));
      if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
        void navigator.clipboard.writeText(css).then(() => {
          copyCssBtn.textContent = "Copied CSS!";
          setTimeout(() => { copyCssBtn.textContent = "Copy CSS colors"; }, 1400);
        });
      }
    });

    const resetBtn = this.doc.createElement("button");
    resetBtn.type = "button";
    resetBtn.setAttribute("data-palette-reset", "");
    resetBtn.textContent = "Reset colors";
    resetBtn.hidden = !this.paletteEdited;
    resetBtn.addEventListener("click", () => {
      if (!this.baseArtworkSvg) return;
      this.paletteEdited = false;
      this.renderSvg(this.baseArtworkSvg);
      this.renderLayers(this.lastLayers);
      if (typeof this.doc.querySelector === "function") {
        this.doc.querySelector<HTMLButtonElement>('#preview-backdrop [data-backdrop="checker"]')?.click();
      }
      this.emitSvgChange(true);
    });

    actions.appendChild(darkBtn);
    actions.appendChild(copyCssBtn);
    actions.appendChild(resetBtn);
    bar.replaceChildren(label, ...chips, actions);
  }

  /**
   * Render a conversion result beside its source image (Requirement 7.1-7.3,
   * 7.6). Fills the source pane (`<img>` over the uploaded bytes), the SVG pane
   * (the result's exact SVG markup), the layer list (bottom->top summary order,
   * or an empty state), and the warnings area, then flips `#result[data-ready]`
   * so the panes show together. Any previous source object URL is revoked first.
   */
  render(result: ConvertResult, source: PreviewSource): void {
    this.renderSource(source);
    this.renderArtwork(result);
    this.renderWarnings(result.warnings);
    this.els.result.setAttribute("data-ready", "true");
  }

  /** Update the artwork while retaining the loaded source and its selection surface. */
  renderArtwork(result: ConvertResult): void {
    this.lastStats = result.stats;
    this.lastLayers = result.layers;
    this.baseArtworkSvg = result.svg;
    this.paletteEdited = false;
    this.renderSvg(result.svg);
    this.renderLayers(result.layers);
    this.updateVectorSummary(result.svg);
    this.renderPaletteBar();
  }

  /**
   * Clear the result view and revoke the source object URL (Requirement 7's
   * reset path between conversions). Empties the source/SVG panes, the layer
   * list and the warnings area, and flips `#result[data-ready]` off. Safe to
   * call repeatedly.
   */
  clear(): void {
    this.clearLayerSelection();
    this.revokeSourceUrl();
    this.lastStats = null;
    this.lastLayers = [];
    this.baseArtworkSvg = null;
    this.paletteEdited = false;
    const summaryEl = this.optionalElement("vector-summary");
    if (summaryEl) {
      summaryEl.textContent = "";
      summaryEl.title = "";
    }
    const bar = this.optionalElement("palette-bar");
    if (bar) {
      bar.hidden = true;
      bar.replaceChildren?.();
    }
    this.els.sourcePreview.replaceChildren();
    this.els.svgPreview.replaceChildren();
    this.els.layerList.replaceChildren();
    this.els.messages.replaceChildren();
    this.els.result.setAttribute("data-ready", "false");
  }

  /** Revoke and forget the current source object URL, if any. */
  dispose(): void {
    this.revokeSourceUrl();
  }

  /* ---------------------------------------------------------------------- */
  /* Rendering helpers                                                       */
  /* ---------------------------------------------------------------------- */

  /** Fill `#source-preview` with an `<img>` over the uploaded bytes (7.1). */
  private renderSource(source: PreviewSource): void {
    // Revoke the previous URL before creating a new one so URLs never pile up.
    this.revokeSourceUrl();

    const type = mimeForFilename(source.filename);
    // A fresh Uint8Array view guards against the original buffer being detached
    // (the convert path transfers the buffer to the worker); copy the bytes.
    const bytes = source.imageBytes.slice();
    const blob =
      type === "" ? new Blob([bytes]) : new Blob([bytes], { type });
    const url = this.objectUrl.createObjectURL(blob);
    this.sourceUrl = url;

    const img = this.doc.createElement("img");
    img.className = "source-image";
    img.src = url;
    img.alt = source.filename ? `Source image: ${source.filename}` : DEFAULT_SOURCE_ALT;
    // Decoding off the main thread keeps the shell responsive (Property 5).
    img.decoding = "async";

    this.els.sourcePreview.replaceChildren(img);
  }

  /**
   * Fill `#svg-preview` with the result's exact SVG markup (7.1). The SVG text
   * is the engine's own output; injecting it as markup lets the browser render
   * it natively so the preview reflects the ACTUAL converted result.
   */
  private renderSvg(svg: string): void {
    // The SVG is the engine's trusted output (not user-authored HTML); render
    // it as markup so the browser parses the vector document natively.
    this.clearLayerSelection();
    this.els.svgPreview.innerHTML = svg;
    if (this.currentZoom > 1 && typeof this.els.svgPreview.querySelector === "function") {
      const svgEl = this.els.svgPreview.querySelector<HTMLElement>("svg");
      if (svgEl?.style) svgEl.style.transform = `scale(${this.currentZoom})`;
    }
  }

  /**
   * Render the nested layer/object list from the result summary (7.2) or an empty
   * state when there are no layers (7.3). The summary is already in bottom->top
   * paint order from the glue, so entries are rendered in array order.
   */
  private renderLayers(layers: readonly LayerInfo[]): void {
    this.origParentOrder = new WeakMap();
    this.svgToLayerItem = new WeakMap();
    if (layers.length === 0) {
      // 7.3: show an empty-state message and render NO layer entries.
      const empty = this.doc.createElement("li");
      empty.className = "layer-empty";
      empty.textContent = NO_LAYERS_MESSAGE;
      this.els.layerList.replaceChildren(empty);
      return;
    }

    // Small examples should immediately show what was found; larger artwork
    // keeps its top-level groups open and lets the user expand deeper folders.
    const svgRoot = typeof this.els.svgPreview.querySelector === "function"
      ? this.els.svgPreview.querySelector("svg")
      : null;
    if (svgRoot) {
      indexSvgTree(svgRoot, this.origParentOrder);
    }
    const ctx: LayerBindContext | undefined = svgRoot
      ? {
          origParentOrder: this.origParentOrder,
          svgToLayerItem: this.svgToLayerItem,
          onMutate: () => this.emitSvgChange(),
        }
      : undefined;
    const expandAll = layers.reduce((total, layer) => total + objectCount(layer), 0) <= 30;
    const items = layers.map((layer) =>
      buildLayerItem(this.doc, layer, expandAll, svgRoot, [layer.order], 0, ctx),
    );
    this.els.layerList.replaceChildren(...items);
  }

  /**
   * Render each result warning as its own visible `.message` entry in
   * `#messages` (7.6). Empty/whitespace-only warning strings are skipped so a
   * blank entry never shows. The messages area is cleared first so stale
   * warnings from a prior conversion do not linger.
   */
  private renderWarnings(warnings: readonly string[]): void {
    const entries = warnings
      .filter((text) => text.trim() !== "")
      .map((text) => {
        const entry = this.doc.createElement("div");
        entry.className = "message";
        entry.setAttribute("data-kind", "warning");
        entry.setAttribute("role", "status");
        entry.textContent = text;
        return entry;
      });
    this.els.messages.replaceChildren(...entries);
  }

  /** Revoke the current source object URL and forget it. */
  private revokeSourceUrl(): void {
    if (this.sourceUrl !== null) {
      this.objectUrl.revokeObjectURL(this.sourceUrl);
      this.sourceUrl = null;
    }
  }
}
