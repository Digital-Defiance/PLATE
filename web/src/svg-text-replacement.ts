/** Insert live text at the original paint position without disturbing other artwork. */
const DRAWABLE = "path,rect,circle,ellipse,polygon,polyline,line,text,image,svg,use";
const METADATA = /^(id|data-.+|aria-.+|xmlns(?::.+)?|(?:inkscape|i|sodipodi):.+)$/;
export interface Bounds { x: number; y: number; width: number; height: number }

/** Exact bounds of an ellipse under a two dimensional affine transform. */
export function transformedEllipseBounds(box: Bounds, m: Pick<DOMMatrixReadOnly, "a" | "b" | "c" | "d" | "e" | "f">): Bounds {
  const cx = box.x + box.width / 2, cy = box.y + box.height / 2;
  const x = m.a * cx + m.c * cy + m.e, y = m.b * cx + m.d * cy + m.f;
  const rx = Math.hypot(m.a * box.width / 2, m.c * box.height / 2);
  const ry = Math.hypot(m.b * box.width / 2, m.d * box.height / 2);
  return { x: x - rx, y: y - ry, width: 2 * rx, height: 2 * ry };
}

/** Compare a traced fill with the canvas colour decoded by the browser. */
export function matchesCanvasColour(fill: string, colour: readonly number[]): boolean {
  const rgb = /^rgb\((\d+),\s*(\d+),\s*(\d+)\)$/.exec(fill);
  return !!rgb && colour.length >= 3 &&
    Math.hypot(...[0, 1, 2].map(i => Number(rgb[i + 1]) - colour[i]!)) <= 20;
}

/** Match a solid SVG fill to the detected lettering colour. Gradients are ambiguous. */
export function matchesLetterColour(fill: string, colour: string): boolean {
  const hex = /^#([\da-f]{2})([\da-f]{2})([\da-f]{2})$/i.exec(colour);
  const rgb = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*[,/]\s*[\d.]+)?\s*\)$/i.exec(fill);
  if (!hex || !rgb) return false;
  return Math.hypot(...[1, 2, 3].map(i => Number(rgb[i]) - parseInt(hex[i]!, 16))) <= 65;
}

/** Return false when a single text object cannot safely replace the selected outlines. */
export function replaceOutlines(doc: Document, group: Element, ids: ReadonlySet<string>,
  bounds?: ReadonlyMap<string, Bounds>, textBounds?: Bounds | null, canvasBackgrounds?: ReadonlySet<string>,
  onRefusal?: (reason: string) => void): boolean {
  const refuse = (reason: string) => { onRefusal?.(reason); return false; };
  const root = doc.documentElement;
  const paint = Array.from(root.querySelectorAll(DRAWABLE)).filter(n => !n.closest("defs,clipPath,mask,pattern,symbol"));
  const nodes = paint.filter(n => ids.has(n.id));
  if (!nodes.length || nodes.length !== ids.size) return refuse("Some selected outlines are missing.");
  const first = nodes[0]!;
  const parent = first.parentElement;
  if (!parent) return refuse("The selection has no paint position.");
  const plainParent = (node: Element) => {
    let ancestor = node.parentElement;
    while (ancestor && ancestor !== root) {
      if (ancestor.localName !== "g" || Array.from(ancestor.attributes).some(a => !METADATA.test(a.name))) return false;
      ancestor = ancestor.parentElement;
    }
    return ancestor === root;
  };
  // Text is positioned in document coordinates. Inherited transforms, clipping,
  // opacity and styling cannot be discarded when crossing group boundaries.
  for (const node of nodes) {
    // The selected leaf's own transform is discarded with that leaf. Its
    // measured bounds and the fitted text are already in root coordinates.
    const effect = ["clip-path", "mask", "filter"].find(name => node.hasAttribute(name));
    if (effect) return refuse(`Selected outline ${node.id} has a ${effect}.`);
    if (!plainParent(node)) return refuse("A parent group has a visual effect.");
  }
  // A single text object cannot occupy multiple paint positions. Refuse when
  // other drawable artwork occurs between selected outlines.
  const start = paint.indexOf(first);
  let end = paint.indexOf(nodes.at(-1)!);
  let trailingBackground: Element | undefined;
  // Some traces paint the canvas colour over a letter after its last ink
  // shape. Put live text above those cutouts so they cannot clip new glyphs.
  if (canvasBackgrounds?.size && textBounds && bounds) {
    for (let i = end + 1; i < paint.length; i++) {
      const node = paint[i]!;
      if (!canvasBackgrounds.has(node.id)) continue;
      const b = bounds.get(node.id);
      if (!b) return refuse(`Background ${node.id} could not be measured.`);
      if (b.x >= textBounds.x + textBounds.width || b.x + b.width <= textBounds.x ||
        b.y >= textBounds.y + textBounds.height || b.y + b.height <= textBounds.y) continue;
      if (!plainParent(node)) return refuse("A background group has a visual effect.");
      trailingBackground = node;
      end = i;
    }
  }
  const intervening = paint.slice(start, end + 1).filter(n => !ids.has(n.id));
  const backgroundBetween = intervening.some(n => canvasBackgrounds?.has(n.id));
  if (intervening.length) {
    const selected = nodes.map(n => bounds?.get(n.id));
    if (selected.some(b => !b) || !textBounds) return refuse("The outline or text bounds could not be measured.");
    const boxes = [...selected as Bounds[], textBounds];
    const left = Math.min(...boxes.map(b => b.x)), top = Math.min(...boxes.map(b => b.y));
    const right = Math.max(...boxes.map(b => b.x + b.width)), bottom = Math.max(...boxes.map(b => b.y + b.height));
    const margin = Math.max(2, (bottom - top) * .12);
    for (const node of intervening) {
      if (canvasBackgrounds?.has(node.id)) continue;
      const b = bounds?.get(node.id);
      if (!b || b.x < right + margin && b.x + b.width > left - margin &&
        b.y < bottom + margin && b.y + b.height > top - margin) return refuse(`Artwork ${node.id} overlaps the text selection.`);
    }
  }
  if (trailingBackground) {
    trailingBackground.after(group);
    for (const node of nodes) node.remove();
  } else {
    const anchor = backgroundBetween ? nodes.at(-1)! : first;
    anchor.replaceWith(group);
    for (const node of nodes) if (node !== anchor) node.remove();
  }
  // Empty source groups retain their layer metadata.
  return true;
}
