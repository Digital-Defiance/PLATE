/**
 * Document Palette Strip, Global Swatch Replace, 1-Click Dark-Mode Variant &
 * CSS Brand Tokens (Service #2).
 *
 * Scans solid `#rgb` / `#rrggbb` values across `fill`, `stroke`, and `<stop stop-color>`
 * attributes in the live SVG preview so users can recolor all objects sharing a
 * brand colour at once, generate a dark-mode logo variant in one click, copy CSS
 * custom properties, or reset back to the original conversion palette.
 */

export interface PaletteEntry {
  /** Normalized lowercase `#rrggbb` colour. */
  hex: string;
  /** Number of SVG attributes (`fill`, `stroke`, `stop-color`) using this colour. */
  count: number;
}

const COLOUR_ATTRS = ["fill", "stroke", "stop-color"] as const;

export function normalizeHex(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const s = raw.trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(s)) return s;
  if (/^#[0-9a-f]{3}$/.test(s)) {
    return `#${s[1]}${s[1]}${s[2]}${s[2]}${s[3]}${s[3]}`;
  }
  return null;
}

function collectColourElements(svgRoot: Element): Element[] {
  const nodes: Element[] = [svgRoot];
  if (typeof svgRoot.querySelectorAll === "function") {
    nodes.push(...Array.from(svgRoot.querySelectorAll("*")));
  }
  return nodes;
}

/** Extract unique solid hex colours from `svgRoot`, sorted by usage count descending. */
export function extractSvgPalette(svgRoot: Element): PaletteEntry[] {
  const counts = new Map<string, number>();
  for (const el of collectColourElements(svgRoot)) {
    if (typeof el.getAttribute !== "function") continue;
    for (const attr of COLOUR_ATTRS) {
      const hex = normalizeHex(el.getAttribute(attr));
      if (hex) counts.set(hex, (counts.get(hex) ?? 0) + 1);
    }
  }
  return Array.from(counts.entries())
    .map(([hex, count]) => ({ hex, count }))
    .sort((a, b) => b.count - a.count || a.hex.localeCompare(b.hex));
}

/** Replace every occurrence of `fromHex` with `toHex` across `fill`, `stroke`, and `stop-color`. */
export function replaceSvgColor(svgRoot: Element, fromHex: string, toHex: string): number {
  const src = normalizeHex(fromHex);
  const dst = normalizeHex(toHex);
  if (!src || !dst || src === dst) return 0;
  let updated = 0;
  for (const el of collectColourElements(svgRoot)) {
    if (typeof el.getAttribute !== "function" || typeof el.setAttribute !== "function") continue;
    for (const attr of COLOUR_ATTRS) {
      const cur = normalizeHex(el.getAttribute(attr));
      if (cur === src) {
        el.setAttribute(attr, dst);
        updated++;
      }
    }
  }
  return updated;
}

/** Simultaneously remap multiple colours in a single pass (collision-free swaps). */
export function applySvgColorMap(svgRoot: Element, colorMap: ReadonlyMap<string, string>): number {
  let updated = 0;
  for (const el of collectColourElements(svgRoot)) {
    if (typeof el.getAttribute !== "function" || typeof el.setAttribute !== "function") continue;
    for (const attr of COLOUR_ATTRS) {
      const cur = normalizeHex(el.getAttribute(attr));
      if (!cur) continue;
      const next = normalizeHex(colorMap.get(cur));
      if (next && next !== cur) {
        el.setAttribute(attr, next);
        updated++;
      }
    }
  }
  return updated;
}

function hexToHsl(hex: string): [number, number, number] {
  const r = parseInt(hex.slice(1, 3), 16) / 255;
  const g = parseInt(hex.slice(3, 5), 16) / 255;
  const b = parseInt(hex.slice(5, 7), 16) / 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b);
  const l = (max + min) / 2;
  if (max === min) return [0, 0, l];
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  let h = 0;
  if (max === r) h = ((g - b) / d + (g < b ? 6 : 0)) / 6;
  else if (max === g) h = ((b - r) / d + 2) / 6;
  else h = ((r - g) / d + 4) / 6;
  return [h, s, l];
}

function hslToHex(h: number, s: number, l: number): string {
  const hue2rgb = (p: number, q: number, t: number) => {
    let tt = t;
    if (tt < 0) tt += 1;
    if (tt > 1) tt -= 1;
    if (tt < 1 / 6) return p + (q - p) * 6 * tt;
    if (tt < 1 / 2) return q;
    if (tt < 2 / 3) return p + (q - p) * (2 / 3 - tt) * 6;
    return p;
  };
  let r: number, g: number, b: number;
  if (s === 0) {
    r = g = b = l;
  } else {
    const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
    const p = 2 * l - q;
    r = hue2rgb(p, q, h + 1 / 3);
    g = hue2rgb(p, q, h);
    b = hue2rgb(p, q, h - 1 / 3);
  }
  const toByte = (v: number) => Math.max(0, Math.min(255, Math.round(v * 255))).toString(16).padStart(2, "0");
  return `#${toByte(r)}${toByte(g)}${toByte(b)}`;
}

/**
 * Compute a dark-mode colour remap for a document palette:
 * - Dark inks (`L < 0.30`, e.g. navy/charcoal/black) become crisp light tints (`L ~ 0.88–0.94`)
 * - Light grounds (`L > 0.82`, e.g. white/cream) become deep slate (`L ~ 0.09–0.15`)
 * - Saturated mid-tones preserve hue & chroma while lifting dark mid-tones (`L < 0.52 -> >= 0.58`)
 */
export function buildDarkModeColorMap(palette: readonly PaletteEntry[]): Map<string, string> {
  const out = new Map<string, string>();
  for (const { hex } of palette) {
    const [h, s, l] = hexToHsl(hex);
    if (l < 0.30) {
      const nextL = Math.min(0.95, 0.93 - l * 0.22);
      const nextS = Math.min(s, 0.30);
      out.set(hex, hslToHex(h, nextS, nextL));
    } else if (l > 0.82) {
      const nextL = Math.max(0.08, 0.09 + (1 - l) * 0.35);
      const nextS = Math.min(s, 0.28);
      out.set(hex, hslToHex(h, nextS, nextL));
    } else if (l < 0.52) {
      out.set(hex, hslToHex(h, s, 0.58 + (l - 0.30) * 0.4));
    } else {
      out.set(hex, hex);
    }
  }
  return out;
}

/** Format a palette as ready-to-paste CSS custom properties. */
export function formatCssVariables(palette: readonly PaletteEntry[], prefix = "brand"): string {
  if (!palette.length) return ":root {}\n";
  const lines = palette.map((p, i) => `  --${prefix}-${i + 1}: ${p.hex};`);
  return `:root {\n${lines.join("\n")}\n}\n`;
}
