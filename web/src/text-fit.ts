import { refineGlyphs, refinePositionedGlyphs } from "./glyph-refine.js";
import { canPositionLatin } from "./lettering-unicode.js";

/** Browser-local raster measurements for a single selected line, straight or curved. */
export interface Region { x: number; y: number; width: number; height: number }
export interface FontChoice { family: string; weight: string; style?: "normal" | "italic"; stretch?: number; variations?: string }
export interface TextStyle extends FontChoice { size: number; tracking: number; wordSpacing?: number }
export interface TextFit extends TextStyle {
  x: number; baseline: number; score: number; offsets: number[];
  /** Estimated overlap before the bounded spacing refinement. */
  unrefinedScore?: number;
  /** Curved runs only: signed baseline radius and the "arc" field (see arcFromFields). */
  curve?: number; arc?: string;
  /** Rotated straight runs only: baseline tilt angle in degrees (clockwise positive). */
  angle?: number;
}

export const fontFamily = (family: string): string =>
  ["serif", "sans-serif", "monospace", "system-ui"].includes(family)
    ? family : JSON.stringify(family);

/** Map numeric OpenType ``wdth`` (50..200) to the nearest Canvas2D ``fontStretch`` keyword. */
export function stretchKeyword(wdth?: number): CanvasFontStretch {
  if (typeof wdth !== "number" || !Number.isFinite(wdth)) return "normal";
  if (wdth <= 56.25) return "ultra-condensed";
  if (wdth <= 68.75) return "extra-condensed";
  if (wdth <= 81.25) return "condensed";
  if (wdth <= 93.75) return "semi-condensed";
  if (wdth < 106.25) return "normal";
  if (wdth < 118.75) return "semi-expanded";
  if (wdth < 137.5) return "expanded";
  if (wdth < 175) return "extra-expanded";
  return "ultra-expanded";
}

function applyCanvasFont(ctx: CanvasRenderingContext2D, face: FontChoice, size: number) {
  // Chromium's Canvas2D ctx.font shorthand rejects percentage font-stretch (falling
  // back to "10px sans-serif"), while continuous numeric weights (1-1000) and the
  // dedicated ctx.fontStretch keyword property work natively.
  ctx.font = canvasFont(face, size);
  if ("fontStretch" in ctx) ctx.fontStretch = stretchKeyword(face.stretch);
}

function canvasFont(face: FontChoice, size: number) {
  return `${face.style === "italic" ? "italic " : ""}${face.weight} ${size}px ${fontFamily(face.family)}`;
}

// ---------------------------------------------------------------- curves

/**
 * A circular baseline, in image pixels. Text on a logo ring is laid out on a circle,
 * so curved runs are stored as one.
 * dir  1: text runs clockwise on screen (arching over the top of a circle)
 * dir -1: text runs anticlockwise (curving along the bottom)
 * mid: angle (screen coordinates) of the middle of the lettering.
 */
export interface Arc { cx: number; cy: number; r: number; dir: 1 | -1; mid: number }

/**
 * Curved runs are stored as a signed radius (the "curve" field: positive arches
 * over, negative curves under, 0 is straight) plus the baseline midpoint and the
 * text's "down" direction (the "arc" field, "px,py,ux,uy"). Changing only the
 * radius keeps the middle of the line where it is.
 */
export function arcFromFields(curve: number, field: string): Arc | null {
  if (!curve) return null;
  const v = field.split(",").map(s => Number(s));
  if (v.length !== 4 || v.some(n => !Number.isFinite(n))) return null;
  const [px, py, ux, uy] = v as [number, number, number, number];
  const norm = Math.hypot(ux, uy) || 1;
  const cx = px + curve * ux / norm, cy = py + curve * uy / norm;
  return { cx, cy, r: Math.abs(curve), dir: curve > 0 ? 1 : -1, mid: Math.atan2(py - cy, px - cx) };
}

export function arcToFields(a: Arc): { curve: number; arc: string } {
  const px = a.cx + a.r * Math.cos(a.mid), py = a.cy + a.r * Math.sin(a.mid);
  const ux = a.dir * (a.cx - px) / a.r, uy = a.dir * (a.cy - py) / a.r;
  const f = (n: number, d = 2) => String(Math.round(n * 10 ** d) / 10 ** d);
  return { curve: a.dir * a.r, arc: [f(px), f(py), f(ux, 5), f(uy, 5)].join(",") };
}

/** startOffset 0 on arcPath() lies this far (in radians) before the midpoint. */
const ARC_LEAD = 0.98 * Math.PI;

/** A nearly full circle through the midpoint, in reading direction, for <textPath>. */
export function arcPath(a: Arc): string {
  const p = (t: number) => `${(a.cx + a.r * Math.cos(t)).toFixed(2)} ${(a.cy + a.r * Math.sin(t)).toFixed(2)}`;
  const R = a.r.toFixed(2), sweep = a.dir === 1 ? 1 : 0;
  return `M ${p(a.mid - a.dir * ARC_LEAD)} A ${R} ${R} 0 0 ${sweep} ${p(a.mid)} ` +
    `A ${R} ${R} 0 0 ${sweep} ${p(a.mid + a.dir * ARC_LEAD)}`;
}

/** textPath startOffset for text that starts `x` along the arc from the midpoint. */
export const arcStartOffset = (a: Arc, x: number): number => ARC_LEAD * a.r + x;

/** Per-character advance positions at 100px, so layouts at any size are cheap. */
function advances(ctx: CanvasRenderingContext2D, face: FontChoice, words: string) {
  applyCanvasFont(ctx, face, 100);
  if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
  ctx.fontKerning = "normal";
  const chars = Array.from(words);
  const before: number[] = [], width: number[] = [];
  let prefix = "";
  for (const ch of chars) {
    before.push(ctx.measureText(prefix).width);
    width.push(ctx.measureText(ch).width);
    prefix += ch;
  }
  const m = ctx.measureText(words);
  return { chars, before, width, total: m.width,
    ink: Math.max(1, m.actualBoundingBoxAscent + m.actualBoundingBoxDescent) };
}

/**
 * Draws text the way SVG <textPath> lays it out: each glyph's advance midpoint
 * sits on the circle and the glyph is rotated to the tangent. ctx.font must be set.
 */
function drawOnArc(ctx: CanvasRenderingContext2D, lay: ReturnType<typeof advances>, size: number,
  a: Arc, x: number, tracking: number, shifts?: number[]) {
  const k = size / 100;
  for (let i = 0; i < lay.chars.length; i++) {
    const ch = lay.chars[i]!;
    if (ch === " ") continue;
    const w = lay.width[i]! * k;
    const s = x + lay.before[i]! * k + tracking * i + w / 2 + (shifts?.[i] ?? 0);
    const t = a.mid + a.dir * s / a.r;
    ctx.save();
    ctx.translate(a.cx + a.r * Math.cos(t), a.cy + a.r * Math.sin(t));
    ctx.rotate(t + a.dir * Math.PI / 2);
    ctx.fillText(ch, -w / 2, 0);
    ctx.restore();
  }
}

interface Labelled { labels: Int32Array; count: number }

function label(mask: Uint8Array, width: number, height: number): Labelled {
  const parent = new Int32Array(mask.length).fill(-1);
  const find = (i: number): number => {
    while (parent[i]! !== i) { parent[i] = parent[parent[i]!]!; i = parent[i]!; }
    return i;
  };
  const join = (a: number, b: number) => {
    const ra = find(a), rb = find(b);
    if (ra !== rb) parent[Math.max(ra, rb)] = Math.min(ra, rb);
  };
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = y * width + x;
      if (!mask[i]) continue;
      parent[i] = i;
      if (x && mask[i - 1]) join(i, i - 1);
      if (y) {
        if (mask[i - width]) join(i, i - width);
        if (x && mask[i - width - 1]) join(i, i - width - 1);
        if (x < width - 1 && mask[i - width + 1]) join(i, i - width + 1);
      }
    }
  }
  const labels = new Int32Array(mask.length).fill(-1);
  const ids = new Map<number, number>();
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue;
    const root = find(i);
    let id = ids.get(root);
    if (id === undefined) { id = ids.size; ids.set(root, id); }
    labels[i] = id;
  }
  return { labels, count: ids.size };
}

function circleThrough(p: number[][]): { cx: number; cy: number; r: number } | null {
  const [[x1, y1], [x2, y2], [x3, y3]] = p as [[number, number], [number, number], [number, number]];
  const d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2));
  if (Math.abs(d) < 1e-9) return null;
  const s1 = x1 * x1 + y1 * y1, s2 = x2 * x2 + y2 * y2, s3 = x3 * x3 + y3 * y3;
  const cx = (s1 * (y2 - y3) + s2 * (y3 - y1) + s3 * (y1 - y2)) / d;
  const cy = (s1 * (x3 - x2) + s2 * (x1 - x3) + s3 * (x2 - x1)) / d;
  return { cx, cy, r: Math.hypot(x1 - cx, y1 - cy) };
}

/** Least-squares circle (Kåsa) through points. */
function circleFit(p: number[][]): { cx: number; cy: number; r: number } | null {
  let sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0, sxz = 0, syz = 0, sz = 0;
  for (const [x, y] of p as [number, number][]) {
    const z = x * x + y * y;
    sx += x; sy += y; sxx += x * x; syy += y * y; sxy += x * y; sxz += x * z; syz += y * z; sz += z;
  }
  const n = p.length;
  // Solve [sxx sxy sx; sxy syy sy; sx sy n] [A B C] = [sxz syz sz]  for x²+y² = Ax + By + C
  const m = [[sxx, sxy, sx, sxz], [sxy, syy, sy, syz], [sx, sy, n, sz]];
  for (let c = 0; c < 3; c++) {
    let piv = c;
    for (let r = c + 1; r < 3; r++) if (Math.abs(m[r]![c]!) > Math.abs(m[piv]![c]!)) piv = r;
    [m[c], m[piv]] = [m[piv]!, m[c]!];
    if (Math.abs(m[c]![c]!) < 1e-12) return null;
    for (let r = 0; r < 3; r++) {
      if (r === c) continue;
      const f = m[r]![c]! / m[c]![c]!;
      for (let k = c; k < 4; k++) m[r]![k]! -= f * m[c]![k]!;
    }
  }
  const A = m[0]![3]! / m[0]![0]!, B = m[1]![3]! / m[1]![1]!, C = m[2]![3]! / m[2]![2]!;
  const cx = A / 2, cy = B / 2;
  return { cx, cy, r: Math.sqrt(Math.max(0, C + cx * cx + cy * cy)) };
}

export interface ArcDetection {
  arc: Arc;
  /** Typical letter height and the arc length the lettering spans, in image pixels. */
  height: number;
  span: number;
  /** The letters alone (stray shapes removed), over the region at `scale`. */
  target: { mask: Uint8Array; width: number; height: number; scale: number };
  colour: string;
}

const median = (v: number[]) => {
  const s = [...v].sort((a, b) => a - b);
  return s.length ? s[Math.floor(s.length / 2)]! : 0;
};
const quantile = (v: number[], q: number) => {
  const s = [...v].sort((a, b) => a - b);
  return s.length ? s[Math.min(s.length - 1, Math.floor(q * s.length))]! : 0;
};

interface Blob {
  id: number; area: number; x0: number; y0: number; x1: number; y1: number; sx: number; sy: number;
  size: number; fill: number; cx: number; cy: number;
}

function blobStats(labels: Int32Array, count: number, W: number, H: number): Blob[] {
  const st = Array.from({ length: count }, (_, id) => ({ id, area: 0, x0: W, y0: H, x1: 0, y1: 0, sx: 0, sy: 0,
    size: 0, fill: 0, cx: 0, cy: 0 }));
  for (let i = 0; i < labels.length; i++) {
    const id = labels[i]!;
    if (id < 0) continue;
    const s = st[id]!, x = i % W, y = (i - x) / W;
    s.area++; s.sx += x; s.sy += y;
    if (x < s.x0) s.x0 = x;
    if (y < s.y0) s.y0 = y;
    if (x + 1 > s.x1) s.x1 = x + 1;
    if (y + 1 > s.y1) s.y1 = y + 1;
  }
  for (const s of st) {
    s.size = Math.max(s.x1 - s.x0, s.y1 - s.y0);
    s.fill = s.area / Math.max(1, (s.x1 - s.x0) * (s.y1 - s.y0));
    s.cx = s.sx / Math.max(1, s.area);
    s.cy = s.sy / Math.max(1, s.area);
  }
  return st;
}

/** The selection's ink split into connected pieces, at no more than 900 px across. */
function selectionPieces(image: HTMLImageElement, region: Region) {
  const q = Math.min(1, 900 / Math.max(region.width, region.height));
  const canvas = image.ownerDocument.createElement("canvas");
  const W = canvas.width = Math.max(1, Math.round(region.width * q));
  const H = canvas.height = Math.max(1, Math.round(region.height * q));
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(image, region.x, region.y, region.width, region.height, 0, 0, W, H);
  let ink: ReturnType<typeof measureInk>;
  try {
    ink = measureInk(ctx.getImageData(0, 0, W, H));
  } catch {
    return null;
  }
  const { labels, count } = label(ink.mask, W, H);
  const st = blobStats(labels, count, W, H);
  return { q, W, H, ctx, ink, labels, count, st };
}

/**
 * Finds a curved baseline in a selection: picks letter-like blobs, fits a circle
 * through their centres while ignoring stray shapes, and returns null when the
 * lettering is straight.
 */
export function detectArc(image: HTMLImageElement, region: Region): ArcDetection | null {
  const pieces = selectionPieces(image, region);
  if (!pieces) return null;
  const { q, W, H, ctx, ink, labels, count, st } = pieces;
  const minArea = Math.max(8, W * H * 0.0004);
  const blobs = st.filter(b => b.area >= minArea && b.fill >= 0.1 && b.x1 - b.x0 < 0.6 * W);
  if (blobs.length < 3) return null;
  const typical = median(blobs.map(b => b.size));
  const letters = blobs.filter(b => b.size >= 0.4 * typical && b.size <= 2.2 * typical);
  if (letters.length < 3) return null;
  const tol = 0.22 * median(letters.map(b => b.size));
  const pts = letters.map(b => [b.cx, b.cy]);
  const spread = Math.max(...pts.map(p => p[0]!)) - Math.min(...pts.map(p => p[0]!));

  // Best circle and best line by inlier count (exhaustive over triples/pairs when small).
  const triples: number[][] = [];
  const n = pts.length;
  if (n <= 24) {
    for (let a = 0; a < n; a++) for (let b = a + 1; b < n; b++) for (let c = b + 1; c < n; c++) triples.push([a, b, c]);
  } else {
    let seed = 12345;
    const rand = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    for (let k = 0; k < 3000; k++) triples.push([0, 0, 0].map(() => Math.floor(rand() * n)));
  }
  let best: { cx: number; cy: number; r: number; inliers: number[]; err: number } | null = null;
  for (const t of triples) {
    if (new Set(t).size < 3) continue;
    const c = circleThrough(t.map(i => pts[i]!));
    if (!c || c.r < 0.4 * spread || c.r > 40 * Math.max(spread, 1)) continue;
    const inliers: number[] = [];
    let err = 0;
    pts.forEach((p, i) => {
      const d = Math.abs(Math.hypot(p[0]! - c.cx, p[1]! - c.cy) - c.r);
      if (d <= tol) { inliers.push(i); err += d; }
    });
    if (!best || inliers.length > best.inliers.length || (inliers.length === best.inliers.length && err < best.err)) {
      best = { ...c, inliers, err };
    }
  }
  let lineInliers = 0;
  for (let a = 0; a < n; a++) {
    for (let b = a + 1; b < n; b++) {
      const [x1, y1] = pts[a]! as [number, number], [x2, y2] = pts[b]! as [number, number];
      const len = Math.hypot(x2 - x1, y2 - y1);
      if (len < 1e-6) continue;
      let count2 = 0;
      for (const [x, y] of pts as [number, number][]) {
        if (Math.abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / len <= tol) count2++;
      }
      lineInliers = Math.max(lineInliers, count2);
    }
  }
  if (!best || best.inliers.length < 3 || best.inliers.length < 0.6 * n) return null;
  // A line catches as many letters: straight lettering, unless the letters bow
  // systematically. A short word on a gentle arc stays inside the line tolerance,
  // so compare how well each shape actually fits.
  if (lineInliers >= best.inliers.length) {
    const P = best.inliers.map(i => pts[i]!);
    const c = P.length >= 4 ? circleFit(P) : null;
    if (!c) return null;
    const mx = P.reduce((s, p) => s + p[0]!, 0) / P.length, my = P.reduce((s, p) => s + p[1]!, 0) / P.length;
    let sxx = 0, syy = 0, sxy = 0;
    for (const p of P) { sxx += (p[0]! - mx) ** 2; syy += (p[1]! - my) ** 2; sxy += (p[0]! - mx) * (p[1]! - my); }
    sxx /= P.length; syy /= P.length; sxy /= P.length;
    const lineRms = Math.sqrt(Math.max(0, (sxx + syy) / 2 - Math.hypot((sxx - syy) / 2, sxy)));
    const circleRms = Math.sqrt(P.reduce((s, p) => s + (Math.hypot(p[0]! - c.cx, p[1]! - c.cy) - c.r) ** 2, 0) / P.length);
    const size = median(letters.map(b => b.size));
    if (!(lineRms > 0.07 * size && circleRms < 0.4 * lineRms)) return null;
  }
  const first = circleFit(best.inliers.map(i => pts[i]!)) ?? best;
  if (first.r > 30 * spread) return null;
  let cx = first.cx, cy = first.cy;
  const inlierIds = new Set(best.inliers.map(i => letters[i]!.id));
  const meanX = best.inliers.reduce((s, i) => s + pts[i]![0]!, 0) / best.inliers.length;
  const meanY = best.inliers.reduce((s, i) => s + pts[i]![1]!, 0) / best.inliers.length;
  const dir: 1 | -1 = cy > meanY ? 1 : -1;
  let ref = 0;
  const wrap = (t: number) => { let d = t - ref; while (d > Math.PI) d -= 2 * Math.PI; while (d < -Math.PI) d += 2 * Math.PI; return d; };

  // Radial and angular extent of each letter around the current centre, with the
  // pixel nearest the baseline (innermost when arching over, outermost under).
  const extents = (ids: Set<number>) => {
    ref = Math.atan2(meanY - cy, meanX - cx);
    const ext = new Map<number, { rmin: number; rmax: number; amin: number; amax: number; base: number[] }>();
    for (let i = 0; i < labels.length; i++) {
      const id = labels[i]!;
      if (!ids.has(id)) continue;
      const x = i % W, y = (i - x) / W;
      const r = Math.hypot(x - cx, y - cy), a = wrap(Math.atan2(y - cy, x - cx));
      const e = ext.get(id);
      if (!e) { ext.set(id, { rmin: r, rmax: r, amin: a, amax: a, base: [x, y] }); continue; }
      if (r < e.rmin) { e.rmin = r; if (dir === 1) e.base = [x, y]; }
      if (r > e.rmax) { e.rmax = r; if (dir === -1) e.base = [x, y]; }
      if (a < e.amin) e.amin = a;
      if (a > e.amax) e.amax = a;
    }
    return ext;
  };
  // Letter centres sit at different heights, so refine on the baseline itself:
  // every letter touches it, apart from descenders, which are dropped as outliers.
  let ext = extents(inlierIds);
  // Ring and rule fragments can sit on the circle too; letters have real height across it.
  const thin = (m: typeof ext) => {
    const typicalHeight = median([...m.values()].map(e => e.rmax - e.rmin));
    for (const [id, e] of m) if (e.rmax - e.rmin < 0.5 * typicalHeight) { inlierIds.delete(id); m.delete(id); }
  };
  thin(ext);
  if (inlierIds.size < 3) return null;
  for (let iter = 0; iter < 4; iter++) {
    const h0 = quantile([...ext.values()].map(e => e.rmax - e.rmin), 0.8);
    let points = [...ext.values()].map(e => e.base);
    if (points.length < 3) break;
    let fit = circleFit(points);
    if (!fit) break;
    const f0 = fit;
    points = points.filter(p => Math.abs(Math.hypot(p[0]! - f0.cx, p[1]! - f0.cy) - f0.r) <= 0.12 * h0);
    if (points.length >= 3) fit = circleFit(points) ?? fit;
    if (fit.r > 30 * spread || fit.r < 0.4 * spread) break;
    const moved = Math.hypot(fit.cx - cx, fit.cy - cy);
    cx = fit.cx;
    cy = fit.cy;
    ext = extents(inlierIds);
    thin(ext);
    if (inlierIds.size < 3) return null;
    if (moved < 0.5) break;
  }
  const E = [...ext.values()];
  const height = quantile(E.map(e => e.rmax - e.rmin), 0.8);
  const base = dir === 1 ? median(E.map(e => e.rmin)) : median(E.map(e => e.rmax));
  const amin = Math.min(...E.map(e => e.amin)), amax = Math.max(...E.map(e => e.amax));
  const mid = ref + (amin + amax) / 2;
  const span = base * (amax - amin);
  if (!(height > 2) || !(span > height)) return null;

  // The letters alone: blobs that sit in the lettering band (dots, accents and
  // small letters included), not rings, rays or the art the line wraps around.
  const lo = dir === 1 ? base - 0.45 * height : base - 1.35 * height;
  const hi = dir === 1 ? base + 1.35 * height : base + 0.45 * height;
  // Little room past the end letters: ring fragments just beyond them are not lettering.
  const margin = 0.15 * height / base;
  const maxArea = Math.max(...letters.filter(b => inlierIds.has(b.id)).map(b => b.area));
  const maxSize = Math.max(...letters.filter(b => inlierIds.has(b.id)).map(b => b.size));
  const inBand = new Float64Array(count), total = new Float64Array(count);
  const rLo = new Float64Array(count).fill(Infinity), rHi = new Float64Array(count).fill(-Infinity);
  const aLo = new Float64Array(count).fill(Infinity), aHi = new Float64Array(count).fill(-Infinity);
  for (let i = 0; i < labels.length; i++) {
    const id = labels[i]!;
    if (id < 0) continue;
    const x = i % W, y = (i - x) / W;
    const r = Math.hypot(x - cx, y - cy), a = wrap(Math.atan2(y - cy, x - cx));
    total[id]!++;
    if (r >= lo && r <= hi && a >= amin - margin && a <= amax + margin) inBand[id]!++;
    if (r < rLo[id]!) rLo[id] = r;
    if (r > rHi[id]!) rHi[id] = r;
    if (a < aLo[id]!) aLo[id] = a;
    if (a > aHi[id]!) aHi[id] = a;
  }
  const keep = new Uint8Array(count);
  for (const s of st.keys()) {
    const s2 = st[s]!;
    const size = Math.max(s2.x1 - s2.x0, s2.y1 - s2.y0);
    // Pieces of rings and rules: thin across the line but long along it.
    const sliver = rHi[s]! - rLo[s]! < 0.25 * height && (aHi[s]! - aLo[s]!) * base > 0.6 * height;
    keep[s] = Number(inlierIds.has(s) ||
      (!sliver && inBand[s]! >= 0.6 * total[s]! && s2.area <= 1.5 * maxArea && size <= 1.6 * maxSize));
  }
  const mask = Uint8Array.from(labels, id => id >= 0 && keep[id] ? 1 : 0);
  const arc: Arc = { cx: region.x + cx / q, cy: region.y + cy / q, r: base / q, dir, mid };
  const colour = dominantColour(ctx.getImageData(0, 0, W, H), mask) ?? ink.hex;
  return { arc, height: height / q, span: span / q, target: { mask, width: W, height: H, scale: q }, colour };
}

/**
 * Whether an outline's bounding box belongs to curved lettering: its centre lies in
 * the band the letters occupy and it is no bigger than a letter.
 */
export function onArcBand(arc: Arc, height: number, span: number, box: { x: number; y: number; width: number; height: number }) {
  const x = box.x + box.width / 2 - arc.cx, y = box.y + box.height / 2 - arc.cy;
  const r = Math.hypot(x, y);
  const lo = arc.dir === 1 ? arc.r - 0.5 * height : arc.r - 1.4 * height;
  const hi = arc.dir === 1 ? arc.r + 1.4 * height : arc.r + 0.5 * height;
  let da = Math.atan2(y, x) - arc.mid;
  da = Math.atan2(Math.sin(da), Math.cos(da));
  return r >= lo && r <= hi && Math.abs(da) * arc.r <= span / 2 + 0.6 * height &&
    Math.max(box.width, box.height) <= 2.4 * height;
}

/**
 * The colour most of the lettering is painted in. Averaging every ink pixel, or
 * taking the darkest ones, picks up outlines and drop shadows instead of the fill.
 */
function dominantColour(pixels: ImageData, mask: Uint8Array): string | null {
  const { data } = pixels;
  const bins = new Map<number, number[]>();
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i] || data[i * 4 + 3]! < 128) continue;
    const r = data[i * 4]!, g = data[i * 4 + 1]!, b = data[i * 4 + 2]!;
    const key = (r >> 4) << 8 | (g >> 4) << 4 | b >> 4;
    const bin = bins.get(key);
    if (bin) { bin[0]!++; bin[1]! += r; bin[2]! += g; bin[3]! += b; } else bins.set(key, [1, r, g, b]);
  }
  // Pool each bin with its neighbours so JPEG noise doesn't split one colour across bins.
  let best: number[] | null = null, bestCount = 0;
  for (const [key, bin] of bins) {
    const r0 = key >> 8, g0 = key >> 4 & 15, b0 = key & 15;
    let n = 0;
    for (let dr = -1; dr <= 1; dr++) for (let dg = -1; dg <= 1; dg++) for (let db = -1; db <= 1; db++) {
      const r = r0 + dr, g = g0 + dg, b = b0 + db;
      if (r < 0 || g < 0 || b < 0 || r > 15 || g > 15 || b > 15) continue;
      n += bins.get(r << 8 | g << 4 | b)?.[0] ?? 0;
    }
    if (n > bestCount) { bestCount = n; best = bin; }
  }
  if (!best || bestCount < 6) return null;
  return "#" + best.slice(1).map(v => Math.round(v / best![0]!).toString(16).padStart(2, "0")).join("");
}

/** Straightens curved lettering into a flat strip (black on white) for reading. */
export function unrollArc(doc: Document, region: Region, det: ArcDetection): HTMLCanvasElement {
  const { arc: a, height: h, span, target } = det;
  const k = 90 / h, m = 0.6 * h, up = 1.45 * h, down = 0.55 * h;
  const canvas = doc.createElement("canvas");
  const W = canvas.width = Math.max(1, Math.round((span + 2 * m) * k));
  const H = canvas.height = Math.max(1, Math.round((up + down) * k));
  const ctx = canvas.getContext("2d")!;
  const out = ctx.createImageData(W, H);
  for (let v = 0; v < H; v++) {
    const d = up - v / k, rad = a.r + a.dir * d;
    for (let u = 0; u < W; u++) {
      const t = a.mid + a.dir * (u / k - m - span / 2) / a.r;
      const mx = Math.round((a.cx + rad * Math.cos(t) - region.x) * target.scale);
      const my = Math.round((a.cy + rad * Math.sin(t) - region.y) * target.scale);
      const on = mx >= 0 && my >= 0 && mx < target.width && my < target.height && target.mask[my * target.width + mx];
      const o = (v * W + u) * 4;
      out.data[o] = out.data[o + 1] = out.data[o + 2] = on ? 0 : 255;
      out.data[o + 3] = 255;
    }
  }
  ctx.putImageData(out, 0, 0);
  return canvas;
}

/**
 * Curved letters straightened into a flat strip in their own colours on a plain
 * background, for font identification.
 */
export function unrollArcImage(image: HTMLImageElement, region: Region, det: ArcDetection): HTMLCanvasElement {
  const { arc: a, height: h, span, target } = det;
  const doc = image.ownerDocument;
  // The region at full resolution (capped), composited onto a contrasting background.
  const f = Math.min(1, 1600 / Math.max(region.width, region.height));
  const src = doc.createElement("canvas");
  const SW = src.width = Math.max(1, Math.round(region.width * f));
  const SH = src.height = Math.max(1, Math.round(region.height * f));
  const sctx = src.getContext("2d", { willReadFrequently: true })!;
  const bg = luminance(det.colour) < 140 ? 255 : 0;
  sctx.fillStyle = bg ? "white" : "black";
  sctx.fillRect(0, 0, SW, SH);
  sctx.drawImage(image, region.x, region.y, region.width, region.height, 0, 0, SW, SH);
  const sp = sctx.getImageData(0, 0, SW, SH).data;
  const k = 96 / h, m = 0.35 * h, up = 1.3 * h, down = 0.4 * h;
  const canvas = doc.createElement("canvas");
  const W = canvas.width = Math.max(1, Math.round((span + 2 * m) * k));
  const H = canvas.height = Math.max(1, Math.round((up + down) * k));
  const ctx = canvas.getContext("2d")!;
  const out = ctx.createImageData(W, H);
  for (let v = 0; v < H; v++) {
    const d = up - v / k, rad = a.r + a.dir * d;
    for (let u = 0; u < W; u++) {
      const t = a.mid + a.dir * (u / k - m - span / 2) / a.r;
      const ix = a.cx + rad * Math.cos(t) - region.x, iy = a.cy + rad * Math.sin(t) - region.y;
      const o = (v * W + u) * 4;
      out.data[o + 3] = 255;
      if (!keptAt(target, region, ix * target.scale, iy * target.scale, target.scale, target.scale)) {
        out.data[o] = out.data[o + 1] = out.data[o + 2] = bg;
        continue;
      }
      // Bilinear sample of the original.
      const fx = Math.max(0, Math.min(SW - 1.001, ix * f)), fy = Math.max(0, Math.min(SH - 1.001, iy * f));
      const x0 = Math.floor(fx), y0 = Math.floor(fy), tx = fx - x0, ty = fy - y0;
      for (let c = 0; c < 3; c++) {
        const p00 = sp[(y0 * SW + x0) * 4 + c]!, p10 = sp[(y0 * SW + x0 + 1) * 4 + c]!;
        const p01 = sp[((y0 + 1) * SW + x0) * 4 + c]!, p11 = sp[((y0 + 1) * SW + x0 + 1) * 4 + c]!;
        out.data[o + c] = (p00 * (1 - tx) + p10 * tx) * (1 - ty) + (p01 * (1 - tx) + p11 * tx) * ty;
      }
    }
  }
  ctx.putImageData(out, 0, 0);
  return canvas;
}

/** The selection's ink as a target mask when no curve was detected (manual radius). */
export function regionTarget(image: HTMLImageElement, region: Region) {
  const q = Math.min(1, 900 / Math.max(region.width, region.height));
  const canvas = image.ownerDocument.createElement("canvas");
  const W = canvas.width = Math.max(1, Math.round(region.width * q));
  const H = canvas.height = Math.max(1, Math.round(region.height * q));
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(image, region.x, region.y, region.width, region.height, 0, 0, W, H);
  const ink = measureInk(ctx.getImageData(0, 0, W, H));
  return { mask: ink.mask, width: W, height: H, scale: q, colour: ink.hex };
}

/**
 * Fits fonts to curved lettering by drawing each candidate along the circle exactly
 * as the SVG will, and scoring overlap with the original letters. Searches size,
 * tracking, start position and baseline radius.
 */
export function fitOnArc(doc: Document, region: Region,
  target: { mask: Uint8Array; width: number; height: number; scale: number },
  arc: Arc, seed: { height: number; span: number }, words: string,
  faces: FontChoice[], quick = false): TextFit[] {
  // Score at a bounded resolution: plenty for ranking, fast enough to try many faces.
  const limit = quick ? 220 : 380;
  const f = Math.min(1, limit / Math.max(target.width, target.height));
  const W = Math.max(1, Math.round(target.width * f)), H = Math.max(1, Math.round(target.height * f));
  const want = new Uint8Array(W * H);
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      want[y * W + x] = target.mask[Math.min(target.height - 1, Math.floor(y / f)) * target.width +
        Math.min(target.width - 1, Math.floor(x / f))]!;
    }
  }
  const canvas = doc.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  const s = target.scale * f;
  const fits: TextFit[] = [];
  for (const face of faces) {
    const lay = advances(ctx, face, words);
    const n = Math.max(1, lay.chars.length - 1);
    let best = null as { score: number; size: number; tracking: number; x: number; dr: number } | null;
    const measure = (size: number, tracking: number, x: number, dr: number, shifts?: number[]) => {
      if (size < 2 || arc.r + dr < size) return 0;
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, W, H);
      ctx.setTransform(s, 0, 0, s, -region.x * s, -region.y * s);
      applyCanvasFont(ctx, face, size);
      if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
      ctx.fontKerning = "normal";
      drawOnArc(ctx, lay, size, { ...arc, r: arc.r + dr }, x, tracking, shifts);
      const px = ctx.getImageData(0, 0, W, H).data;
      let overlap = 0, union = 0;
      for (let i = 0; i < want.length; i++) {
        const got = px[i * 4 + 3]! > 127, exp = want[i] === 1;
        if (got && exp) overlap++;
        if (got || exp) union++;
      }
      return union ? overlap / union : 0;
    };
    const evaluate = (size: number, tracking: number, x: number, dr: number) => {
      const score = measure(size, tracking, x, dr);
      if (!score) return;
      if (!best || score > best.score) best = { score, size, tracking, x, dr };
    };
    const size0 = seed.height * 100 / lay.ink;
    for (const factor of quick ? [.92, 1, 1.08] : [.86, .93, 1, 1.07, 1.15]) {
      const size = size0 * factor;
      const natural = lay.total * size / 100;
      const tracking = Math.max(-.25 * size, Math.min(.8 * size, (seed.span - natural) / n));
      const length = natural + tracking * n;
      for (const dt of quick ? [0] : [0, -.03 * size, .03 * size]) {
        evaluate(size, tracking + dt, -(length + dt * n) / 2, 0);
      }
    }
    // Hairline letters can vanish at this resolution, leaving no overlap to improve on.
    if (!best) continue;
    const steps = quick ? [.06, .03] : [.08, .04, .02, .01, .005];
    for (const step of steps) {
      let improved = true;
      for (let pass = 0; improved && pass < 3; pass++) {
        improved = false;
        const b: { score: number; size: number; tracking: number; x: number; dr: number } = best!;
        const d = step * b.size;
        const tries: [number, number, number, number][] = [
          [b.size + d, b.tracking, b.x - d * lay.total / 200, b.dr], [b.size - d, b.tracking, b.x + d * lay.total / 200, b.dr],
          [b.size, b.tracking + d / 2, b.x - d * n / 4, b.dr], [b.size, b.tracking - d / 2, b.x + d * n / 4, b.dr],
          [b.size, b.tracking, b.x + d, b.dr], [b.size, b.tracking, b.x - d, b.dr],
          [b.size, b.tracking, b.x, b.dr + d / 2], [b.size, b.tracking, b.x, b.dr - d / 2],
        ];
        const before = b.score;
        for (const t of tries) evaluate(...t);
        if (best!.score > before + 1e-4) improved = true;
      }
    }
    if (best) {
      const b: { score: number; size: number; tracking: number; x: number; dr: number } = best;
      const fitted: Arc = { ...arc, r: arc.r + b.dr };
      const fields = arcToFields(fitted);
      let offsets: number[] = [], score = b.score;
      // Refine along the arc, retaining the whole text run. Bound the search for
      // long strings and avoid splitting scripts that require contextual shaping.
      if (!quick && words.length >= 2 && words.length <= 24 && canPositionLatin(words)) {
        const shifts = lay.chars.map(() => 0);
        for (const fraction of [.08, .04]) {
          for (let i = 0; i < shifts.length; i++) {
            if (lay.chars[i] === " ") continue;
            const original = shifts[i]!;
            let chosen = original;
            for (const delta of [-fraction * b.size, fraction * b.size]) {
              const candidate = original + delta;
              if (Math.abs(candidate) > .12 * b.size) continue;
              shifts[i] = candidate;
              const next = measure(b.size, b.tracking, b.x, b.dr, shifts);
              if (next > score + .0005) { score = next; chosen = candidate; }
            }
            shifts[i] = chosen;
          }
        }
        if (score >= b.score + .005) {
          let previous = 0;
          offsets = shifts.map((shift, i) => {
            if (lay.chars[i] === " ") return 0;
            const delta = shift - previous;
            previous = shift;
            return delta;
          });
        } else score = b.score;
      }
      fits.push({ ...face, size: b.size, tracking: b.tracking, x: b.x,
        baseline: fitted.cy + fitted.r * Math.sin(fitted.mid), score, unrefinedScore: b.score, offsets,
        curve: fields.curve, arc: fields.arc });
    }
  }
  return fits.sort((a, b) => b.score - a.score);
}

// ---------------------------------------------------------------- straight lines

export type Target = { mask: Uint8Array; width: number; height: number; scale: number };

export interface LineDetection {
  /** Baseline through the letters, y = a + b·x, in image pixels. */
  a: number;
  b: number;
  /** Baseline tilt angle in degrees (clockwise positive); 0 when |angle| < 1.5°. */
  angle: number;
  /** Typical letter height, image pixels. */
  height: number;
  /** Bounding box of the letters, image pixels. */
  box: Region;
  /** The letters alone over the region at `scale`; shapes that share the box are dropped. */
  target: Target;
  colour: string;
}

/** Convert baseline slope dy/dx to degrees; snap near-horizontal lines (<1.5°) to 0. */
export function slopeToAngle(slope: number): number {
  if (!Number.isFinite(slope)) return 0;
  const deg = Math.atan(slope) * 180 / Math.PI;
  return Math.abs(deg) < 1.5 ? 0 : Math.round(deg * 100) / 100;
}

/** Format an SVG ``rotate(angle x y)`` transform string, or empty for horizontal text. */
export function rotatedTransform(angle: number | undefined, x: number, y: number): string {
  if (typeof angle !== "number" || !Number.isFinite(angle) || Math.abs(angle) < 0.05) return "";
  const r = (v: number) => Math.round(v * 100) / 100;
  return `rotate(${r(angle)} ${r(x)} ${r(y)})`;
}

/** Map a point from an un-rotated line canvas back into image coordinates. */
export function unrotatedToImage(
  u: number,
  v: number,
  canvasWidth: number,
  canvasHeight: number,
  pivotX: number,
  pivotY: number,
  angleDeg: number,
): { x: number; y: number } {
  const rad = angleDeg * Math.PI / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const du = u - canvasWidth / 2;
  const dv = v - canvasHeight / 2;
  return {
    x: pivotX + du * cos - dv * sin,
    y: pivotY + du * sin + dv * cos,
  };
}

/**
 * Picks out the letters of a straight line from everything else in a selection
 * (parts of the artwork, rings and rules caught in a loose box): letter-sized
 * pieces that line up, plus dots and small marks in the same band.
 */
export function detectStraight(image: HTMLImageElement, region: Region): LineDetection | null {
  const pieces = selectionPieces(image, region);
  if (!pieces) return null;
  const { q, W, H, ctx, ink, labels, count, st } = pieces;
  const minArea = Math.max(4, W * H * 0.0002);
  const blobs = st.filter(b => b.area >= minArea && b.fill >= 0.08);
  if (!blobs.length) return null;
  const typical = median(blobs.map(b => b.y1 - b.y0));
  let letters = blobs.filter(b => b.y1 - b.y0 >= 0.4 * typical && b.y1 - b.y0 <= 2.2 * typical &&
    b.x1 - b.x0 <= 4 * typical);
  if (!letters.length) letters = blobs;
  const h0 = median(letters.map(b => b.y1 - b.y0));
  const tol = 0.3 * h0;
  // Best near-horizontal line through letter centres (most letters, then least error).
  let bestLine = { a: letters[0]!.cy, b: 0, inliers: [letters[0]!], err: Infinity };
  const n = letters.length;
  const pairs: [number, number][] = [];
  if (n <= 60) { for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) pairs.push([i, j]); }
  else {
    let seed = 777;
    const rand = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    for (let k = 0; k < 2500; k++) pairs.push([Math.floor(rand() * n), Math.floor(rand() * n)]);
  }
  if (n === 1) pairs.push([0, 0]);
  for (const [i, j] of pairs) {
    const p = letters[i]!, r = letters[j]!;
    const slope = i === j || Math.abs(r.cx - p.cx) < 1e-6 ? 0 : (r.cy - p.cy) / (r.cx - p.cx);
    if (Math.abs(slope) > 1.0) continue;
    const a = p.cy - slope * p.cx;
    const cosA = 1 / Math.hypot(1, slope);
    const inliers = letters.filter(l => Math.abs(l.cy - a - slope * l.cx) * cosA <= tol);
    const err = inliers.reduce((e, l) => e + Math.abs(l.cy - a - slope * l.cx) * cosA, 0);
    if (inliers.length > bestLine.inliers.length ||
      (inliers.length === bestLine.inliers.length && err < bestLine.err)) bestLine = { a, b: slope, inliers, err };
  }
  const inliers = bestLine.inliers;
  // Baseline: least squares through letter bottoms, dropping descenders.
  const fitLine = (pts: number[][]) => {
    if (pts.length < 2) return { a: pts[0]?.[1] ?? 0, b: 0 };
    const mx = pts.reduce((t, p) => t + p[0]!, 0) / pts.length, my = pts.reduce((t, p) => t + p[1]!, 0) / pts.length;
    let sxx = 0, sxy = 0;
    for (const p of pts) { sxx += (p[0]! - mx) ** 2; sxy += (p[0]! - mx) * (p[1]! - my); }
    const b = sxx > 1e-9 ? Math.max(-1.0, Math.min(1.0, sxy / sxx)) : 0;
    return { a: my - b * mx, b };
  };
  let bottoms = inliers.map(l => [(l.x0 + l.x1) / 2, l.y1]);
  let base = fitLine(bottoms);
  const cosB = 1 / Math.hypot(1, base.b);
  const angle = slopeToAngle(base.b);
  const rawHeight = quantile(inliers.map(l => l.y1 - l.y0), 0.8);
  const height = angle !== 0 ? rawHeight * Math.max(0.65, cosB) : rawHeight;
  bottoms = bottoms.filter(p => Math.abs(p[1]! - base.a - base.b * p[0]!) * cosB <= 0.18 * rawHeight);
  if (bottoms.length >= 2) base = fitLine(bottoms);
  const finalAngle = slopeToAngle(base.b);
  const finalCos = 1 / Math.hypot(1, base.b);
  const left = Math.min(...inliers.map(l => l.x0)), right = Math.max(...inliers.map(l => l.x1));
  const maxArea = Math.max(...inliers.map(l => l.area));
  const keep = new Uint8Array(count);
  const inlierIds = new Set(inliers.map(l => l.id));
  const inBand = new Float64Array(count), total = new Float64Array(count);
  const bandScale = finalAngle !== 0 ? 1 / Math.max(0.5, finalCos) : 1;
  for (let i = 0; i < labels.length; i++) {
    const id = labels[i]!;
    if (id < 0) continue;
    const x = i % W, y = (i - x) / W, yb = base.a + base.b * x;
    total[id]!++;
    if (y >= yb - 1.35 * height * bandScale && y <= yb + 0.5 * height * bandScale &&
      x >= left - 1.2 * height && x <= right + 1.2 * height) inBand[id]!++;
  }
  for (const b of st) {
    const w = b.x1 - b.x0, hh = b.y1 - b.y0;
    // Rules and ring pieces: thin across the line but long along it.
    const sliver = finalAngle === 0 && hh < 0.25 * height && w > 1.2 * height;
    keep[b.id] = Number(inlierIds.has(b.id) ||
      (!sliver && inBand[b.id]! >= 0.6 * total[b.id]! && b.area <= 1.5 * maxArea && hh <= 1.6 * rawHeight));
  }
  const mask = Uint8Array.from(labels, id => id >= 0 && keep[id] ? 1 : 0);
  let x0 = W, y0 = H, x1 = 0, y1 = 0;
  for (let i = 0; i < mask.length; i++) {
    if (!mask[i]) continue;
    const x = i % W, y = (i - x) / W;
    if (x < x0) x0 = x;
    if (y < y0) y0 = y;
    if (x + 1 > x1) x1 = x + 1;
    if (y + 1 > y1) y1 = y + 1;
  }
  if (x1 <= x0) return null;
  const colour = dominantColour(ctx.getImageData(0, 0, W, H), mask) ?? ink.hex;
  return {
    a: region.y + base.a / q - base.b * region.x, b: base.b, angle: finalAngle, height: height / q,
    box: { x: region.x + x0 / q, y: region.y + y0 / q, width: (x1 - x0) / q, height: (y1 - y0) / q },
    target: { mask, width: W, height: H, scale: q }, colour,
  };
}

/** Whether an outline belongs to a straight line of lettering (not art sharing the box). */
export function onLineBand(det: LineDetection, box: { x: number; y: number; width: number; height: number }) {
  const cx = box.x + box.width / 2, cy = box.y + box.height / 2, yb = det.a + det.b * cx, h = det.height;
  const band = Math.abs(det.angle) >= 1.5 ? 1 / Math.max(0.5, 1 / Math.hypot(1, det.b)) : 1;
  return cy >= yb - 1.4 * h * band && cy <= yb + 0.5 * h * band && box.height <= 2 * h * band &&
    box.x >= det.box.x - 0.6 * h && box.x + box.width <= det.box.x + det.box.width + 0.6 * h;
}

/** Counter-rotate a tilted straight line onto a clean upright canvas for OCR, FontID, and fitting. */
export function unrotateLineCanvas(
  image: HTMLImageElement,
  region: Region,
  det: LineDetection,
  maxWidth = 1024,
): { canvas: HTMLCanvasElement; region: Region; pivotX: number; pivotY: number; angle: number; scale: number } {
  const pivotX = det.box.x + det.box.width / 2;
  const pivotY = det.a + det.b * pivotX;
  const rad = det.angle * Math.PI / 180;
  const cos = Math.cos(rad);
  const sin = Math.sin(rad);
  const span = Math.abs(det.box.width * cos) + Math.abs(det.box.height * sin);
  const outW = Math.max(16, Math.min(maxWidth, Math.ceil(span + det.height * 1.4)));
  const outH = Math.max(16, Math.ceil(det.height * 2.8));
  const scale = outW / Math.max(1, span + det.height * 1.4);
  const canvas = image.ownerDocument.createElement("canvas");
  canvas.width = outW;
  canvas.height = outH;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  const bg = luminance(det.colour) < 140 ? "#ffffff" : "#000000";
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, outW, outH);
  ctx.save();
  ctx.translate(outW / 2, outH / 2);
  ctx.scale(scale, scale);
  ctx.rotate(-rad);
  ctx.drawImage(image, -pivotX, -pivotY);
  ctx.restore();
  void region;
  return {
    canvas,
    region: { x: 0, y: 0, width: outW, height: outH },
    pivotX,
    pivotY,
    angle: det.angle,
    scale,
  };
}

/** Counter-rotated OCR canvas for a tilted straight line. */
export function rotatedLineOcrCanvas(
  image: HTMLImageElement,
  region: Region,
  det: LineDetection,
  mode: "binary" | "gray" = "binary",
): HTMLCanvasElement {
  const u = unrotateLineCanvas(image, region, det, 1400);
  const ctx = u.canvas.getContext("2d", { willReadFrequently: true })!;
  const pixels = ctx.getImageData(0, 0, u.canvas.width, u.canvas.height);
  const ink = measureInk(pixels);
  const out = image.ownerDocument.createElement("canvas");
  out.width = ink.right - ink.left + 32;
  out.height = ink.bottom - ink.top + 32;
  const octx = out.getContext("2d")!;
  octx.fillStyle = "white";
  octx.fillRect(0, 0, out.width, out.height);
  let ocr = ink.ocr;
  if (mode === "gray") {
    ocr = ctx.createImageData(u.canvas.width, u.canvas.height);
    ocr.data.set(grayscaleOcrPixels(pixels.data, u.canvas.width, u.canvas.height));
  }
  octx.putImageData(ocr, 16 - ink.left, 16 - ink.top, ink.left, ink.top, ink.right - ink.left, ink.bottom - ink.top);
  return out;
}

/** Fit fonts against a tilted straight line by fitting in its un-rotated frame and mapping back. */
export function fitRotatedLine(
  image: HTMLImageElement,
  region: Region,
  words: string,
  faces: FontChoice[],
  det: LineDetection,
  quick = false,
): { fits: TextFit[]; colour: string } {
  const u = unrotateLineCanvas(image, region, det, 640);
  const fakeImg = {
    ownerDocument: image.ownerDocument,
    naturalWidth: u.canvas.width,
    naturalHeight: u.canvas.height,
  } as unknown as HTMLImageElement;
  const uprightFit = fitFontsFromCanvas(u.canvas, u.region, fakeImg.ownerDocument, words, faces, undefined, det.colour, quick);
  const mapped: TextFit[] = uprightFit.fits.map(f => {
    const pt = unrotatedToImage(f.x, f.baseline, u.canvas.width, u.canvas.height, u.pivotX, u.pivotY, u.angle);
    return {
      ...f,
      size: f.size / u.scale,
      tracking: f.tracking / u.scale,
      wordSpacing: (f.wordSpacing ?? 0) / u.scale,
      offsets: f.offsets.map(v => v / u.scale),
      x: pt.x,
      baseline: pt.y,
      angle: u.angle,
    };
  });
  return { fits: mapped, colour: det.colour || uprightFit.colour };
}

/** Whether pixel (x, y) of a crop at `sx`,`sy` from `region` falls on a kept letter (1 px slack). */
function keptAt(keep: Target, region: Region, x: number, y: number, sx: number, sy: number) {
  const mx = Math.floor((x / sx) * keep.scale), my = Math.floor((y / sy) * keep.scale);
  for (let dy = -1; dy <= 1; dy++) {
    for (let dx = -1; dx <= 1; dx++) {
      const u = mx + dx, v = my + dy;
      if (u >= 0 && v >= 0 && u < keep.width && v < keep.height && keep.mask[v * keep.width + u]) return true;
    }
  }
  void region;
  return false;
}

/** Limits an ink measurement to the kept letters and recomputes its bounds. */
function restrictInk(ink: ReturnType<typeof measureInk>, width: number, keep: Target, region: Region, sx: number, sy: number) {
  let left = width, top = Infinity, right = 0, bottom = 0;
  for (let i = 0; i < ink.mask.length; i++) {
    if (!ink.mask[i]) continue;
    const x = i % width, y = (i - x) / width;
    if (!keptAt(keep, region, x, y, sx, sy)) { ink.mask[i] = 0; continue; }
    if (x < left) left = x;
    if (y < top) top = y;
    if (x + 1 > right) right = x + 1;
    if (y + 1 > bottom) bottom = y + 1;
  }
  if (right <= left) return;
  ink.left = left; ink.top = top; ink.right = right; ink.bottom = bottom;
  for (let i = 0; i < ink.mask.length; i++) {
    ink.ocr.data.fill(ink.mask[i] ? 0 : 255, i * 4, i * 4 + 3);
  }
}

/** Drop a neighbouring colour only when the detected letter colour dominates. */
function restrictColour(ink: ReturnType<typeof measureInk>, pixels: ImageData, colour?: string) {
  if (!colour || !/^#[0-9a-f]{6}$/i.test(colour)) return;
  const value = parseInt(colour.slice(1), 16);
  const rgb = [value >> 16 & 255, value >> 8 & 255, value & 255];
  const matches = new Uint8Array(ink.mask.length);
  let total = 0, similar = 0;
  for (let i = 0; i < ink.mask.length; i++) {
    if (!ink.mask[i]) continue;
    total++;
    const alpha = pixels.data[i * 4 + 3]! / 255;
    let distance = 0;
    for (let c = 0; c < 3; c++) {
      const channel = 255 - (255 - pixels.data[i * 4 + c]!) * alpha;
      distance += (channel - rgb[c]!) ** 2;
    }
    if (distance <= 120 ** 2) { matches[i] = 1; similar++; }
  }
  if (similar < 6 || similar < .55 * total) return;
  ink.mask.set(matches);
  let left = pixels.width, top = pixels.height, right = 0, bottom = 0;
  for (let i = 0; i < matches.length; i++) {
    if (!matches[i]) continue;
    const x = i % pixels.width, y = Math.floor(i / pixels.width);
    left = Math.min(left, x); top = Math.min(top, y);
    right = Math.max(right, x + 1); bottom = Math.max(bottom, y + 1);
  }
  ink.left = left; ink.top = top; ink.right = right; ink.bottom = bottom;
  for (let i = 0; i < matches.length; i++) ink.ocr.data.fill(matches[i] ? 0 : 255, i * 4, i * 4 + 3);
}

/** Preserve native grayscale edges for an optional second OCR reading. */
export function grayscaleOcrPixels(data: Uint8ClampedArray, width: number, height: number, keep?: Uint8Array): Uint8ClampedArray {
  const gray = new Uint8ClampedArray(width * height);
  const border: number[] = [];
  for (let i = 0; i < gray.length; i++) {
    const alpha = data[i * 4 + 3]! / 255;
    const lum = .299 * data[i * 4]! + .587 * data[i * 4 + 1]! + .114 * data[i * 4 + 2]!;
    gray[i] = 255 - (255 - lum) * alpha;
    if (i < width || i >= width * (height - 1) || i % width === 0 || i % width === width - 1) border.push(gray[i]!);
  }
  border.sort((a, b) => a - b);
  const invert = (border[Math.floor(border.length / 2)] ?? 255) < 128;
  const out = new Uint8ClampedArray(width * height * 4);
  for (let i = 0; i < gray.length; i++) {
    let included = !keep;
    if (keep) {
      const x = i % width, y = Math.floor(i / width);
      for (let dy = -1; dy <= 1 && !included; dy++) for (let dx = -1; dx <= 1; dx++) {
        const u = x + dx, v = y + dy;
        if (u >= 0 && u < width && v >= 0 && v < height && keep[v * width + u]) { included = true; break; }
      }
    }
    const value = included ? (invert ? 255 - gray[i]! : gray[i]!) : 255;
    out.fill(value, i * 4, i * 4 + 3);
    out[i * 4 + 3] = 255;
  }
  return out;
}

/** Crop a straight line's letters for OCR. The default remains binary. */
export function lineOcrCanvas(image: HTMLImageElement, region: Region, keep?: Target, colour?: string,
  mode: "binary" | "gray" = "binary"): HTMLCanvasElement {
  const { canvas, ctx, sx, sy } = cropLine(image, region, 1600, mode === "gray" ? 1 : 3);
  const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height);
  const ink = measureInk(pixels);
  if (keep) restrictInk(ink, canvas.width, keep, region, sx, sy);
  if (keep) restrictColour(ink, pixels, colour);
  const out = image.ownerDocument.createElement("canvas");
  out.width = ink.right - ink.left + 32;
  out.height = ink.bottom - ink.top + 32;
  const context = out.getContext("2d")!;
  context.fillStyle = "white";
  context.fillRect(0, 0, out.width, out.height);
  let ocr = ink.ocr;
  if (mode === "gray") {
    ocr = ctx.createImageData(canvas.width, canvas.height);
    ocr.data.set(grayscaleOcrPixels(pixels.data, canvas.width, canvas.height, keep ? ink.mask : undefined));
  }
  context.putImageData(ocr, 16 - ink.left, 16 - ink.top, ink.left, ink.top, ink.right - ink.left, ink.bottom - ink.top);
  return out;
}

const luminance = (hex: string) => {
  const v = parseInt(hex.slice(1, 7), 16);
  return 0.299 * (v >> 16 & 255) + 0.587 * (v >> 8 & 255) + 0.114 * (v & 255);
};

/**
 * The letters of a straight line in their own colours on a plain background, for
 * font identification: other shapes in the box are painted out.
 */
export function lineLetterImage(image: HTMLImageElement, region: Region, det: LineDetection): HTMLCanvasElement {
  if (Math.abs(det.angle) >= 1.5) {
    return unrotateLineCanvas(image, region, det, 640).canvas;
  }
  const pad = 0.3 * det.height;
  const box = { x: Math.max(0, det.box.x - pad), y: Math.max(0, det.box.y - pad),
    width: det.box.width + 2 * pad, height: det.box.height + 2 * pad };
  const scale = Math.min(3, Math.max(0.2, 288 / Math.max(1, box.height)));
  const canvas = image.ownerDocument.createElement("canvas");
  const W = canvas.width = Math.max(1, Math.round(box.width * scale));
  const H = canvas.height = Math.max(1, Math.round(box.height * scale));
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  const bg = luminance(det.colour) < 140 ? 255 : 0;
  ctx.fillStyle = bg ? "white" : "black";
  ctx.fillRect(0, 0, W, H);
  ctx.drawImage(image, box.x, box.y, box.width, box.height, 0, 0, W, H);
  const px = ctx.getImageData(0, 0, W, H);
  const k = det.target.scale;
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const ix = box.x + x / scale - region.x, iy = box.y + y / scale - region.y;
      if (!keptAt(det.target, region, ix * k, iy * k, k, k)) px.data.fill(bg, (y * W + x) * 4, (y * W + x) * 4 + 3);
    }
  }
  ctx.putImageData(px, 0, 0);
  return canvas;
}

export function cropLine(image: HTMLImageElement, region: Region, maxSize: number, maxScale = 3) {
  const scale = Math.min(maxSize / region.width, maxSize / region.height, maxScale);
  const canvas = image.ownerDocument.createElement("canvas");
  canvas.width = Math.max(1, Math.round(region.width * scale));
  canvas.height = Math.max(1, Math.round(region.height * scale));
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(image, region.x, region.y, region.width, region.height, 0, 0, canvas.width, canvas.height);
  return { canvas, ctx, sx: canvas.width / region.width, sy: canvas.height / region.height };
}

export function measureInk(pixels: ImageData) {
  const { data, width, height } = pixels;
  // Composite onto white so transparent and white-backed originals share the same analysis.
  const rgb = (i: number, c: number) => 255 - (255 - data[i * 4 + c]!) * data[i * 4 + 3]! / 255;
  const edge = (i: number) => i < width || i >= width * (height - 1) || i % width === 0 || i % width === width - 1;
  const background = [0, 1, 2].map(c => {
    const values: number[] = [];
    for (let i = 0; i < width * height; ++i) if (edge(i)) values.push(rgb(i, c));
    values.sort((a, b) => a - b);
    return values[Math.floor(values.length / 2)]!;
  });
  let edgePixels = 0, clearEdgePixels = 0;
  for (let i = 0; i < width * height; ++i) {
    if (!edge(i)) continue;
    edgePixels++;
    if (data[i * 4 + 3]! < 48) clearEdgePixels++;
  }
  const transparent = clearEdgePixels > edgePixels * .55;
  const differences = Array.from({ length: width * height }, (_, i) =>
    transparent ? data[i * 4 + 3]! : Math.hypot(...background.map((value, c) => value - rgb(i, c))));
  const peak = differences.reduce((a, b) => Math.max(a, b), 0);
  const mask = Uint8Array.from(differences, v => Number(v > Math.max(20, peak * .47)));
  let left = width, top = height, right = 0, bottom = 0, count = 0;
  const colour = [0, 0, 0];
  let colourCount = 0;
  for (let i = 0; i < mask.length; ++i) {
    if (!mask[i]) continue;
    const x = i % width, y = Math.floor(i / width);
    left = Math.min(left, x);
    top = Math.min(top, y);
    right = Math.max(right, x + 1);
    bottom = Math.max(bottom, y + 1);
    count++;
    if (differences[i]! >= peak * .86) {
      colourCount++;
      for (let c = 0; c < 3; ++c) colour[c]! += transparent ? data[i * 4 + c]! : rgb(i, c);
    }
  }
  if (count < 6 || !colourCount) throw new Error("No clear lettering was found in this region.");
  const hex = "#" + colour.map(v => Math.round(v / colourCount).toString(16).padStart(2, "0")).join("");
  const ocr = new ImageData(width, height);
  for (let i = 0; i < mask.length; ++i) {
    ocr.data.fill(mask[i] ? 0 : 255, i * 4, i * 4 + 3);
    ocr.data[i * 4 + 3] = 255;
  }
  return { mask, left, top, right, bottom, hex, ocr };
}

/** Render a source-vs-fit red/blue overlap canvas (source=red, fit=blue, overlap=dark). */
export function renderDiffCanvas(
  image: HTMLImageElement,
  region: Region,
  words: string,
  fit: TextFit,
  keep?: Target,
  colour?: string,
  maxWidth = 480,
): HTMLCanvasElement {
  const { canvas, ctx, sx, sy } = cropLine(image, region, maxWidth);
  const { width, height } = canvas;
  const pixels = ctx.getImageData(0, 0, width, height);
  const ink = measureInk(pixels);
  if (keep) restrictInk(ink, width, keep, region, sx, sy);
  if (keep) restrictColour(ink, pixels, colour);

  const testCanvas = image.ownerDocument.createElement("canvas");
  testCanvas.width = width;
  testCanvas.height = height;
  const tctx = testCanvas.getContext("2d")!;
  applyCanvasFont(tctx, fit, fit.size * sy);
  tctx.fontKerning = "normal";
  if ("letterSpacing" in tctx) tctx.letterSpacing = `${fit.tracking * sx}px`;
  if ("wordSpacing" in tctx) tctx.wordSpacing = `${(fit.wordSpacing ?? 0) * sx}px`;
  tctx.fillStyle = "#000";
  tctx.fillText(words, (fit.x - region.x) * sx, (fit.baseline - region.y) * sy);
  const rendered = tctx.getImageData(0, 0, width, height).data;

  const out = image.ownerDocument.createElement("canvas");
  out.width = width;
  out.height = height;
  const octx = out.getContext("2d")!;
  const imgData = octx.createImageData(width, height);
  const dst = imgData.data;
  for (let i = 0; i < ink.mask.length; i++) {
    const q = ink.mask[i] === 1 ? 1 : 0;
    const c = rendered[i * 4 + 3]! > 127 ? 1 : 0;
    const p = i * 4;
    if (q && c) {
      // Exact overlap: dark slate.
      dst[p] = 18; dst[p + 1] = 24; dst[p + 2] = 38;
    } else if (q) {
      // Source-only ink: warm red/coral.
      dst[p] = 230; dst[p + 1] = 56; dst[p + 2] = 48;
    } else if (c) {
      // Candidate-only ink: crisp blue/cyan.
      dst[p] = 28; dst[p + 1] = 148; dst[p + 2] = 238;
    } else {
      dst[p] = 255; dst[p + 1] = 255; dst[p + 2] = 255;
    }
    dst[p + 3] = 255;
  }
  octx.putImageData(imgData, 0, 0);
  return out;
}

/** Render a red/blue overlap canvas for curved lettering on an arc. */
export function renderArcDiffCanvas(
  doc: Document,
  region: Region,
  target: Target,
  arc: Arc,
  words: string,
  fit: TextFit,
): HTMLCanvasElement {
  const { width, height, mask, scale } = target;
  const layCanvas = doc.createElement("canvas");
  layCanvas.width = width;
  layCanvas.height = height;
  const ctx = layCanvas.getContext("2d")!;
  const lay = advances(ctx, fit, words);
  const scaledArc: Arc = { cx: (arc.cx - region.x) * scale, cy: (arc.cy - region.y) * scale,
    r: arc.r * scale, dir: arc.dir, mid: arc.mid };
  const shifts = fit.offsets.length ? fit.offsets.map((v) => v * scale) : undefined;
  ctx.fillStyle = "#000";
  drawOnArc(ctx, lay, fit.size * scale, scaledArc, fit.x * scale, fit.tracking * scale, shifts);
  const rendered = ctx.getImageData(0, 0, width, height).data;

  const out = doc.createElement("canvas");
  out.width = width;
  out.height = height;
  const octx = out.getContext("2d")!;
  const imgData = octx.createImageData(width, height);
  const dst = imgData.data;
  for (let i = 0; i < mask.length; i++) {
    const q = mask[i] === 1 ? 1 : 0;
    const c = rendered[i * 4 + 3]! > 127 ? 1 : 0;
    const p = i * 4;
    if (q && c) { dst[p] = 18; dst[p + 1] = 24; dst[p + 2] = 38; }
    else if (q) { dst[p] = 230; dst[p + 1] = 56; dst[p + 2] = 48; }
    else if (c) { dst[p] = 28; dst[p + 1] = 148; dst[p + 2] = 238; }
    else { dst[p] = 255; dst[p + 1] = 255; dst[p + 2] = 255; }
    dst[p + 3] = 255;
  }
  octx.putImageData(imgData, 0, 0);
  return out;
}

export function fitFonts(image: HTMLImageElement, region: Region, words: string,
  faces: FontChoice[], keep?: Target, colour?: string, quick = false): { fits: TextFit[]; colour: string } {
  // Small, widely tracked lines lose punctuation and stroke detail at 480px.
  // Keep a higher fitting resolution for these long, shallow selections.
  const fitWidth = region.width / Math.max(1, region.height) > 8 && region.height < 100
    ? Math.min(1400, Math.max(480, Math.ceil(region.width))) : 480;
  const { canvas } = cropLine(image, region, fitWidth);
  return fitFontsFromCanvas(canvas, region, image.ownerDocument, words, faces, keep, colour, quick);
}

function fitFontsFromCanvas(canvas: HTMLCanvasElement, region: Region, doc: Document, words: string,
  faces: FontChoice[], keep?: Target, colour?: string, quick = false): { fits: TextFit[]; colour: string } {
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  const sx = canvas.width / region.width;
  const sy = canvas.height / region.height;
  void doc;
  const { width, height } = canvas;
  const pixels = ctx.getImageData(0, 0, width, height);
  const ink = measureInk(pixels);
  // Score against the letters only, not artwork that shares the selection.
  if (keep) restrictInk(ink, width, keep, region, sx, sy);
  if (keep) restrictColour(ink, pixels, colour);
  const fits: TextFit[] = [];
  for (const face of faces) {
    let best: TextFit | undefined;
    let bestPixels: Uint8ClampedArray | undefined;
    let position: { size: number; tracking: number; x: number; baseline: number; wordSpacing: number } | undefined;
    const supportsTracking = "letterSpacing" in ctx;
    const supportsWordSpacing = "wordSpacing" in ctx;
    if (supportsTracking) ctx.letterSpacing = "0px";
    if (supportsWordSpacing) ctx.wordSpacing = "0px";
    ctx.fontKerning = "normal";
    applyCanvasFont(ctx, face, 48);
    const reference = ctx.measureText(words);
    const seed = 48 * (ink.bottom - ink.top) /
      Math.max(1, reference.actualBoundingBoxAscent + reference.actualBoundingBoxDescent);
    function evaluate(size: number, tracking: number, x: number, baseline: number, wordSpacing = 0) {
      if (size < 1) return;
      const testContext = ctx;
      applyCanvasFont(testContext, face, size);
      if (supportsTracking) testContext.letterSpacing = `${tracking}px`;
      if (supportsWordSpacing) testContext.wordSpacing = `${wordSpacing}px`;
      testContext.clearRect(0, 0, width, height);
      testContext.fillText(words, x, baseline);
      const rendered = testContext.getImageData(0, 0, width, height).data;
      let overlap = 0, union = 0;
      for (let i = 0; i < ink.mask.length; i++) {
        const actual = rendered[i * 4 + 3]! > 127, expected = ink.mask[i] === 1;
        if (actual && expected) overlap++;
        if (actual || expected) union++;
      }
      const score = overlap / union;
      if (!best || score > best.score) {
        best = { ...face, size: size / sy, tracking: tracking / sx, wordSpacing: wordSpacing / sx,
          x: region.x + x / sx, baseline: region.y + baseline / sy, score, offsets: [] };
        bestPixels = rendered;
        position = { size, tracking, x, baseline, wordSpacing };
      }
    }
    for (const factor of quick ? [.92, 1, 1.08] : [.78, .88, .94, 1, 1.06, 1.14, 1.25]) {
      const size = seed * factor;
      applyCanvasFont(ctx, face, size);
      if (supportsTracking) ctx.letterSpacing = "0px";
      const bounds = ctx.measureText(words);
      const glyphWidth = bounds.actualBoundingBoxLeft + bounds.actualBoundingBoxRight;
      const gaps = Math.max(1, Array.from(words).length - 1);
      const estimated = Math.max(-size * .27, Math.min(size * .42, (ink.right - ink.left - glyphWidth) / gaps));
      const trackings = supportsTracking ? (quick ? [estimated, 0] : [estimated, estimated - size * .035, estimated + size * .035, 0]) : [0];
      for (const tracking of trackings) {
        for (const shift of quick ? [0] : [-1, 0, 1]) {
          const x = ink.left + bounds.actualBoundingBoxLeft + shift;
          const baseline = ink.bottom - bounds.actualBoundingBoxDescent;
          evaluate(size, tracking, x, baseline);
        }
      }
    }
    for (const step of quick ? [] : [2, 1, .5, .25, .125]) {
      const base = position;
      if (!base) break;
      const { size, x, baseline, tracking } = base;
      for (const shift of [-step, step]) {
        evaluate(size, tracking, x + shift, baseline);
        evaluate(size, tracking, x, baseline + shift);
        evaluate(size + shift, tracking, x, baseline);
        if (supportsTracking) {
          evaluate(size, tracking + shift / 2, x, baseline);
          // Changing size also changes the natural advance across the entire line.
          const delta = reference.width * shift / 48 / Math.max(1, Array.from(words).length - 1);
          evaluate(size + shift, tracking - delta, x, baseline + shift / 2);
        }
      }
    }
    if (!quick && supportsWordSpacing && /\s/.test(words) && position) {
      const wsBase = position;
      for (const frac of [-0.25, -0.12, 0.12, 0.25, 0.45, 0.7]) {
        const ws = wsBase.size * frac;
        evaluate(wsBase.size, wsBase.tracking, wsBase.x, wsBase.baseline, ws);
        if (supportsTracking) {
          evaluate(wsBase.size, wsBase.tracking - ws * 0.08, wsBase.x, wsBase.baseline, ws);
        }
      }
      // Fine-tune x + wordSpacing after a word-spacing win.
      if (position.wordSpacing !== 0) {
        for (const step of [2, 1, 0.5]) {
          const b = position;
          for (const d of [-step, step]) {
            evaluate(b.size, b.tracking, b.x + d, b.baseline, b.wordSpacing);
            evaluate(b.size, b.tracking, b.x, b.baseline, b.wordSpacing + d);
            if (supportsTracking) {
              evaluate(b.size, b.tracking + d * 0.25, b.x, b.baseline, b.wordSpacing - d * 0.5);
            }
          }
        }
      }
    }
    if (quick && best) {
      fits.push(best);
    } else if (best && bestPixels) {
      const pixels = bestPixels;
      const mask = Uint8Array.from(ink.mask, (_, i) => Number(pixels[i * 4 + 3]! > 127));
      best.unrefinedScore = best.score;
      const refined = refineGlyphs(words, ink.mask, mask, width, sx, best.size * sx * .16);
      best.offsets = refined.offsets;
      best.score = refined.score;
      // Touching glyphs cannot be separated by column projections. Render each
      // glyph at its kerned position to retain its complete outline.
      if (!best.offsets.length && canPositionLatin(words) &&
          width * height * words.length <= 8_000_000 && words.length <= 50) {
        applyCanvasFont(ctx, face, best.size * sy);
        ctx.fontKerning = "normal";
        if (supportsTracking) ctx.letterSpacing = "0px";
        if (supportsWordSpacing) ctx.wordSpacing = "0px";
        const glyphs: Uint8Array[] = [];
        let prefix = "";
        let spacesSeen = 0;
        const x = (best.x - region.x) * sx, baseline = (best.baseline - region.y) * sy;
        const wsPx = (best.wordSpacing ?? 0) * sx;
        for (const [i, char] of Array.from(words).entries()) {
          const advance = ctx.measureText(prefix + char).width - ctx.measureText(char).width;
          if (char !== " ") {
            ctx.clearRect(0, 0, width, height);
            ctx.fillText(char, x + advance + i * best.tracking * sx + spacesSeen * wsPx, baseline);
            const data = ctx.getImageData(0, 0, width, height).data;
            glyphs.push(Uint8Array.from(ink.mask, (_, p) => Number(data[p * 4 + 3]! > 127)));
          } else {
            spacesSeen++;
          }
          prefix += char;
        }
        const separate = refinePositionedGlyphs(words, ink.mask, glyphs, width, sx, best.size * sx * .2);
        if (separate?.offsets.length && separate.score > best.score + .005) {
          best.offsets = separate.offsets;
          best.score = separate.score;
        }
      }
      fits.push(best);
    }
  }
  return { fits: fits.sort((a, b) => b.score - a.score), colour: ink.hex };
}

// ---------------------------------------------------------------- finding lines

export interface LineCandidate {
  /** Box around the line, image pixels, with a little room around the letters. */
  region: Region;
  /** Number of letter-like pieces in it. */
  pieces: number;
  /** Every piece has the same shape and size, as with dashes or rays; letters vary. */
  uniform: boolean;
}

/**
 * Proposes boxes around likely lines of lettering anywhere in an image, straight
 * or curved. Splits the image into its main colours, finds letter-sized pieces
 * in each, and chains neighbours of similar size that lie along a line or circle.
 * Callers confirm each proposal by reading it.
 */
export interface ChainPiece { cx: number; cy: number; x0: number; y0: number; x1: number; y1: number; size: number; area: number; fill: number; layer: number }
export interface LineChain { members: ChainPiece[]; size: number; model: "line" | "circle" }

/**
 * Join separate word chains that sit along the same circular seal/badge arc with
 * a word-sized angular gap, without turning straight lines into giant arcs.
 */
export function mergeArcWordChains(found: LineChain[]): LineChain[] {
  const result = found.map(c => ({ ...c, members: [...c.members] }));
  let merged = true;
  while (merged) {
    merged = false;
    outer: for (let i = 0; i < result.length; i++) {
      for (let j = i + 1; j < result.length; j++) {
        const A = result[i]!, B = result[j]!;
        if (A.model !== "circle" && B.model !== "circle") continue;
        if (Math.max(A.size, B.size) / Math.min(A.size, B.size) > 1.5) continue;
        const size = Math.max(A.size, B.size);
        const all = [...A.members, ...B.members];
        if (all.length < 4) continue;
        const P = all.map(m => [m.cx, m.cy]);
        const fit = circleFit(P);
        if (!fit || fit.r < 1.5 * size || fit.r > 60 * size) continue;
        const maxRadialErr = Math.max(...P.map(p => Math.abs(Math.hypot(p[0]! - fit.cx, p[1]! - fit.cy) - fit.r)));
        if (maxRadialErr > 0.35 * size) continue;
        // Guard against merging nearly-collinear straight words into a huge shallow circle.
        const mx = P.reduce((s, p) => s + p[0]!, 0) / P.length;
        const my = P.reduce((s, p) => s + p[1]!, 0) / P.length;
        let sxx = 0, syy = 0, sxy = 0;
        for (const p of P) {
          sxx += (p[0]! - mx) ** 2;
          syy += (p[1]! - my) ** 2;
          sxy += (p[0]! - mx) * (p[1]! - my);
        }
        sxx /= P.length; syy /= P.length; sxy /= P.length;
        const lineRms = Math.sqrt(Math.max(0, (sxx + syy) / 2 - Math.hypot((sxx - syy) / 2, sxy)));
        const circleRms = Math.sqrt(P.reduce((s, p) => s + (Math.hypot(p[0]! - fit.cx, p[1]! - fit.cy) - fit.r) ** 2, 0) / P.length);
        if (!(lineRms > 0.1 * size && circleRms < 0.45 * lineRms)) continue;
        // Compute minimum angular separation between A's and B's member centres along the circle.
        const angA = A.members.map(m => Math.atan2(m.cy - fit.cy, m.cx - fit.cx));
        const angB = B.members.map(m => Math.atan2(m.cy - fit.cy, m.cx - fit.cx));
        let minDelta = Math.PI * 2;
        for (const a of angA) {
          for (const b of angB) {
            let d = Math.abs(a - b) % (Math.PI * 2);
            if (d > Math.PI) d = Math.PI * 2 - d;
            if (d < minDelta) minDelta = d;
          }
        }
        const gapArc = minDelta * fit.r;
        const isShortBridge = A.members.length <= 2 || B.members.length <= 2;
        const maxGap = A.members.length >= 3 && B.members.length >= 3
          ? 4.5 * size
          : isShortBridge
            ? 3.2 * size
            : 2.8 * size;
        if (gapArc > maxGap) continue;
        result[i] = { members: all, size: median(all.map(m => m.size)), model: "circle" };
        result.splice(j, 1);
        merged = true;
        break outer;
      }
    }
  }
  return result;
}

export function findLineCandidates(image: HTMLImageElement, limit = 16): LineCandidate[] {
  const iw = image.naturalWidth, ih = image.naturalHeight;
  if (!iw || !ih) return [];
  const q = Math.min(1, 1000 / Math.max(iw, ih));
  const W = Math.max(1, Math.round(iw * q)), H = Math.max(1, Math.round(ih * q));
  const canvas = image.ownerDocument.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  ctx.drawImage(image, 0, 0, W, H);
  const data = ctx.getImageData(0, 0, W, H).data;
  const N = W * H;

  // Main colours by k-means over opaque pixels (transparent ones are background).
  const K = 8;
  const sample: number[][] = [];
  const stride = Math.max(1, Math.floor(N / 24000));
  for (let i = 0; i < N; i += stride) if (data[i * 4 + 3]! >= 128) sample.push([data[i * 4]!, data[i * 4 + 1]!, data[i * 4 + 2]!]);
  if (sample.length < 50) return [];
  const centres: number[][] = [sample[0]!];
  while (centres.length < K) {
    // Farthest-point start: deterministic and covers small accent colours.
    let far = sample[0]!, farD = -1;
    for (const p of sample) {
      let d = Infinity;
      for (const c of centres) d = Math.min(d, (p[0]! - c[0]!) ** 2 + (p[1]! - c[1]!) ** 2 + (p[2]! - c[2]!) ** 2);
      if (d > farD) { farD = d; far = p; }
    }
    if (farD < 400) break;
    centres.push([...far]);
  }
  for (let iter = 0; iter < 8; iter++) {
    const sums = centres.map(() => [0, 0, 0, 0]);
    for (const p of sample) {
      let best = 0, bestD = Infinity;
      centres.forEach((c, j) => {
        const d = (p[0]! - c[0]!) ** 2 + (p[1]! - c[1]!) ** 2 + (p[2]! - c[2]!) ** 2;
        if (d < bestD) { bestD = d; best = j; }
      });
      const s = sums[best]!;
      s[0]! += p[0]!; s[1]! += p[1]!; s[2]! += p[2]!; s[3]!++;
    }
    sums.forEach((s, j) => { if (s[3]) centres[j] = [s[0]! / s[3]!, s[1]! / s[3]!, s[2]! / s[3]!]; });
  }
  const layer = new Int8Array(N).fill(-1);
  for (let i = 0; i < N; i++) {
    if (data[i * 4 + 3]! < 128) continue;
    let best = 0, bestD = Infinity;
    for (let j = 0; j < centres.length; j++) {
      const c = centres[j]!;
      const d = (data[i * 4]! - c[0]!) ** 2 + (data[i * 4 + 1]! - c[1]!) ** 2 + (data[i * 4 + 2]! - c[2]!) ** 2;
      if (d < bestD) { bestD = d; best = j; }
    }
    layer[i] = best;
  }

  const minDim = Math.min(W, H);
  // Transparent, wide wordmarks often have capitals or joined letters taller
  // than a quarter of the canvas. Keep those pieces for line chaining.
  let transparent = 0;
  for (let i = 0; i < N; i += stride) if (data[i * 4 + 3]! < 128) transparent++;
  const wideWordmark = W / H >= 1.8 && transparent > N / stride * .15;
  const minSize = Math.max(8, 0.008 * minDim), maxSize = (wideWordmark ? .42 : .25) * minDim;
  type Piece = Blob & { layer: number };
  const pieces: Piece[] = [];
  // Thin lettering can consist mostly of antialiased pixels that k-means
  // assigns to several colours. On a uniform backdrop, also try one mask
  // containing all pixels sufficiently different from the border colour.
  const borderCounts = new Int32Array(centres.length);
  for (let x = 0; x < W; x++) {
    if (layer[x]! >= 0) borderCounts[layer[x]!]!++;
    const bottom = layer[(H - 1) * W + x]!;
    if (bottom >= 0) borderCounts[bottom]!++;
  }
  for (let y = 1; y < H - 1; y++) {
    const left = layer[y * W]!, right = layer[y * W + W - 1]!;
    if (left >= 0) borderCounts[left]!++;
    if (right >= 0) borderCounts[right]!++;
  }
  const backgroundIndex = Array.from(borderCounts).reduce((best, n, i) =>
    n > borderCounts[best]! ? i : best, 0);
  const uniformBackground = borderCounts[backgroundIndex]! > .7 * (2 * W + 2 * H - 4);
  const background = centres[backgroundIndex]!;
  for (let j = 0; j < centres.length + Number(uniformBackground); j++) {
    const mask = j < centres.length ? Uint8Array.from(layer, v => Number(v === j)) :
      Uint8Array.from(layer, (v, i) => Number(v >= 0 &&
        (data[i * 4]! - background[0]!) ** 2 + (data[i * 4 + 1]! - background[1]!) ** 2 +
        (data[i * 4 + 2]! - background[2]!) ** 2 > 70 ** 2));
    const { labels, count } = label(mask, W, H);
    for (const b of blobStats(labels, count, W, H)) {
      const w = b.x1 - b.x0, h = b.y1 - b.y0;
      if (b.size < minSize || b.size > maxSize || b.area < 20 || b.fill < 0.08) continue;
      if (w / Math.max(1, h) > 5 || h / Math.max(1, w) > 12) continue;
      // Pieces touching the image edge are usually background or cropped art.
      if (b.x0 === 0 || b.y0 === 0 || b.x1 === W || b.y1 === H) continue;
      pieces.push({ ...b, layer: j });
    }
  }

  // Chain neighbours: same colour, similar size, close together.
  const parent = pieces.map((_, i) => i);
  const find = (i: number): number => { while (parent[i] !== i) i = parent[i] = parent[parent[i]!]!; return i; };
  const cell = Math.max(4, maxSize);
  const grid = new Map<string, number[]>();
  pieces.forEach((p, i) => {
    const key = `${Math.floor(p.cx / cell)},${Math.floor(p.cy / cell)}`;
    (grid.get(key) ?? grid.set(key, []).get(key)!).push(i);
  });
  pieces.forEach((p, i) => {
    const gx = Math.floor(p.cx / cell), gy = Math.floor(p.cy / cell);
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
      for (const j of grid.get(`${gx + dx},${gy + dy}`) ?? []) {
        if (j <= i) continue;
        const r = pieces[j]!;
        if (r.layer !== p.layer) continue;
        const big = Math.max(p.size, r.size);
        if (big / Math.min(p.size, r.size) > 2.2) continue;
        if (Math.hypot(p.cx - r.cx, p.cy - r.cy) > 1.5 * big) continue;
        const gapX = Math.max(0, Math.max(p.x0, r.x0) - Math.min(p.x1, r.x1));
        const gapY = Math.max(0, Math.max(p.y0, r.y0) - Math.min(p.y1, r.y1));
        if (Math.hypot(gapX, gapY) > 0.9 * big) continue;
        parent[find(j)] = find(i);
      }
    }
  });
  const groups = new Map<number, Piece[]>();
  pieces.forEach((p, i) => { const g = find(i); (groups.get(g) ?? groups.set(g, []).get(g)!).push(p); });

  const out: LineCandidate[] = [];
  const found: { members: Piece[]; size: number; model: "line" | "circle" }[] = [];
  for (const group of groups.values()) {
    if (group.length < 3) continue;
    const size = median(group.map(m => m.size));
    const tol = 0.3 * size;
    // Keep the pieces that lie along one line or one circle (sampled through pairs
    // and triples); strays chained in by proximity, such as a star or a ring
    // fragment, are dropped rather than sinking the whole line.
    const P = group.map(m => [m.cx, m.cy]);
    const n = P.length;
    let seed = 99;
    const rand = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
    let bestIds: number[] = [], bestModel: "line" | "circle" = "line";
    const consider = (ids: number[], model: "line" | "circle") => {
      if (ids.length > bestIds.length) { bestIds = ids; bestModel = model; }
    };
    const pairs: [number, number][] = [];
    if (n <= 40) { for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) pairs.push([i, j]); }
    else for (let k = 0; k < 800; k++) pairs.push([Math.floor(rand() * n), Math.floor(rand() * n)]);
    for (const [i, j] of pairs) {
      if (i === j) continue;
      const [x1, y1] = P[i] as [number, number], [x2, y2] = P[j] as [number, number];
      const len = Math.hypot(x2 - x1, y2 - y1);
      if (len < 1e-6) continue;
      consider(P.flatMap((p, t) => Math.abs((x2 - x1) * (y1 - p[1]!) - (x1 - p[0]!) * (y2 - y1)) / len <= tol ? [t] : []), "line");
    }
    if (n >= 4) {
      for (let k = 0; k < Math.min(1500, n * n * n); k++) {
        const ids = [0, 0, 0].map(() => Math.floor(rand() * n));
        if (new Set(ids).size < 3) continue;
        const c = circleThrough(ids.map(i => P[i]!));
        if (!c || c.r < size || c.r > 60 * size) continue;
        consider(P.flatMap((p, t) => Math.abs(Math.hypot(p[0]! - c.cx, p[1]! - c.cy) - c.r) <= tol ? [t] : []), "circle");
      }
    }
    const best = bestIds.map(i => group[i]!);
    const members = best;
    if (members.length < 3 || members.length < 0.6 * group.length) continue;
    const xs = members.map(m => m.cx), ys = members.map(m => m.cy);
    if (Math.hypot(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)) < 1.8 * size) continue;
    found.push({ members, size, model: bestModel });
  }
  // Words of one straight line are often separate chains; join chains that sit
  // side by side on the same (horizontal or tilted) line with a word-sized gap.
  const fitChain = (f: typeof found[number]) => {
    const mx = f.members.reduce((t, m) => t + m.cx, 0) / f.members.length;
    const my = f.members.reduce((t, m) => t + m.cy, 0) / f.members.length;
    let sxx = 0, sxy = 0, syy = 0;
    for (const m of f.members) {
      const dx = m.cx - mx, dy = m.cy - my;
      sxx += dx * dx; sxy += dx * dy; syy += dy * dy;
    }
    const slope = sxx > 1e-6 ? sxy / sxx : 0;
    const angle = Math.abs(slope) <= 1.0 ? Math.atan(slope) : Math.PI / 2;
    const ux = Math.cos(angle), uy = Math.sin(angle);
    const ts = f.members.map(m => (m.cx - mx) * ux + (m.cy - my) * uy);
    void syy;
    return { mx, my, ux, uy, slope, t0: Math.min(...ts), t1: Math.max(...ts) };
  };
  let merged = true;
  while (merged) {
    merged = false;
    outer: for (let i = 0; i < found.length; i++) {
      for (let j = i + 1; j < found.length; j++) {
        const A = found[i]!, B = found[j]!;
        if (A.model !== "line" || B.model !== "line") continue;
        const a = fitChain(A), b = fitChain(B), size = Math.max(A.size, B.size);
        if (Math.abs(a.slope) > 1.0 || Math.abs(b.slope) > 1.0) continue;
        if (Math.max(A.size, B.size) / Math.min(A.size, B.size) > 1.5) continue;
        // Require consistent tilt direction (~<=10°) between both words.
        const dot = Math.abs(a.ux * b.ux + a.uy * b.uy);
        if (dot < 0.985) continue;
        // Perpendicular offset of B's centroid from A's line (and vice versa).
        const perp = Math.abs((b.mx - a.mx) * -a.uy + (b.my - a.my) * a.ux);
        if (perp > 0.4 * size) continue;
        // Project all B centers onto A's axis to compute true along-line gap.
        const bts = B.members.map(m => (m.cx - a.mx) * a.ux + (m.cy - a.my) * a.uy);
        const bt0 = Math.min(...bts) - size * 0.4, bt1 = Math.max(...bts) + size * 0.4;
        const gap = Math.max(a.t0 - size * 0.4, bt0) - Math.min(a.t1 + size * 0.4, bt1);
        const maxGap = A.members.length >= 4 && B.members.length >= 4 ? 5.5 : 2.5;
        if (gap > maxGap * size) continue;
        found[i] = { members: [...A.members, ...B.members], size: median([...A.members, ...B.members].map(m => m.size)), model: "line" };
        found.splice(j, 1);
        merged = true;
        break outer;
      }
    }
  }
  const arcMerged = mergeArcWordChains(found);
  for (const { members, size, model } of arcMerged) {
    const cv = (v: number[]) => { const m = v.reduce((t, x) => t + x, 0) / v.length; return Math.sqrt(v.reduce((t, x) => t + (x - m) ** 2, 0) / v.length) / Math.max(1e-6, m); };
    const uniform = cv(members.map(m => m.area)) < 0.08 && cv(members.map(m => m.fill)) < 0.08;
    const pad = 0.45 * size;
    // Periods and commas may be too small to form line members. Leave room
    // beyond the outer letters of small straight lines for that punctuation.
    const sidePad = model === "line" && size < 0.04 * minDim ? 1.1 * size : pad;
    const x0 = Math.max(0, Math.min(...members.map(m => m.x0)) - sidePad), y0 = Math.max(0, Math.min(...members.map(m => m.y0)) - pad);
    const x1 = Math.min(W, Math.max(...members.map(m => m.x1)) + sidePad), y1 = Math.min(H, Math.max(...members.map(m => m.y1)) + pad);
    // Pixel-aligned crops avoid resampling thin strokes before font fitting.
    const left = Math.floor(x0 / q), top = Math.floor(y0 / q);
    const right = Math.min(iw, Math.ceil(x1 / q)), bottom = Math.min(ih, Math.ceil(y1 / q));
    out.push({ region: { x: left, y: top, width: right - left, height: bottom - top }, pieces: members.length, uniform });
  }
  // Largest first; drop boxes mostly inside one already kept (outlines of the same letters).
  out.sort((a, b) => b.pieces - a.pieces);
  const kept: LineCandidate[] = [];
  for (const cand of out) {
    const a = cand.region;
    const dup = kept.some(k => {
      const b = k.region;
      const ix = Math.max(0, Math.min(a.x + a.width, b.x + b.width) - Math.max(a.x, b.x));
      const iy = Math.max(0, Math.min(a.y + a.height, b.y + b.height) - Math.max(a.y, b.y));
      return ix * iy > 0.6 * Math.min(a.width * a.height, b.width * b.height);
    });
    if (!dup) kept.push(cand);
    if (kept.length >= limit) break;
  }
  return kept;
}
