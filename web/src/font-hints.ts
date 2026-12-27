/**
 * Pure helper generating non-fetching Google Fonts (OFL) CSS2 hint comments
 * for exported SVGs. Ensures exported artwork stays portable across machines
 * without triggering surprise external network fetches when opened offline.
 */

import type { VariableFontEntry } from "./variable-space.js";
import { googleCssUrl } from "./google-fonts.js";

export interface FontHintRun {
  family: string;
  weight?: string | undefined;
  style?: string | undefined;
  variations?: string | undefined;
  embedded?: boolean | undefined;
}

export const FONT_HINT_PREFIX = "PLATE Google Fonts (OFL):";

/** Build one deduplicated CSS2 hint comment listing Google/OFL fonts used by kept runs. */
function collectHintItems(
  runs: Iterable<FontHintRun>,
  googleFamilies: ReadonlySet<string>,
  variableFonts: ReadonlyMap<string, VariableFontEntry>,
): Array<{ family: string; weight: string; style: "normal" | "italic"; weightRange?: [number, number] }> {
  const seen = new Map<string, { family: string; weight: string; style: "normal" | "italic"; weightRange?: [number, number] }>();
  for (const run of runs) {
    if (run.embedded) continue;
    const fam = run.family.trim();
    if (!fam || !googleFamilies.has(fam)) continue;
    const style: "normal" | "italic" = run.style === "italic" ? "italic" : "normal";
    const weight = run.weight && /^\d{3}$/.test(run.weight) ? run.weight : "400";
    const key = `${fam.toLowerCase()}|${style}`;
    if (seen.has(key)) continue;
    const vEntry = variableFonts.get(fam.toLowerCase());
    const wghtAxis = vEntry?.axes.find(a => a.tag === "wght");
    const weightRange: [number, number] | undefined = wghtAxis && wghtAxis.max > wghtAxis.min
      ? [Math.max(100, Math.round(wghtAxis.min)), Math.min(900, Math.round(wghtAxis.max))]
      : undefined;
    seen.set(key, { family: fam, weight, style, ...(weightRange ? { weightRange } : {}) });
  }
  return [...seen.values()];
}

export function buildFontHintText(
  runs: Iterable<FontHintRun>,
  googleFamilies: ReadonlySet<string>,
  variableFonts: ReadonlyMap<string, VariableFontEntry>,
): string {
  const items = collectHintItems(runs, googleFamilies, variableFonts);
  if (!items.length) return "";
  const lines = items.map(item =>
    `${item.family} (${item.weightRange ? `variable ${item.weightRange[0]}..${item.weightRange[1]}` : item.weight}${item.style === "italic" ? " italic" : ""}): ${googleCssUrl(item)}`);
  return ` ${FONT_HINT_PREFIX} ${lines.join(" | ")} `;
}

/** Build a single combined ``<link rel="stylesheet" ...>`` tag covering all kept Google/OFL runs. */
export function buildFontLinkTag(
  runs: Iterable<FontHintRun>,
  googleFamilies: ReadonlySet<string>,
  variableFonts: ReadonlyMap<string, VariableFontEntry>,
): string {
  const items = collectHintItems(runs, googleFamilies, variableFonts);
  if (!items.length) return "";
  const params = items.map(item => {
    const italic = item.style === "italic" ? 1 : 0;
    const fam = encodeURIComponent(item.family).replaceAll("%20", "+");
    const w = item.weightRange && item.weightRange[0] < item.weightRange[1]
      ? `${Math.round(item.weightRange[0])}..${Math.round(item.weightRange[1])}`
      : item.weight;
    return `family=${fam}:ital,wght@${italic},${w}`;
  });
  return `<link rel="stylesheet" href="https://fonts.googleapis.com/css2?${params.join("&")}&display=swap">`;
}

/** Insert or replace the single PLATE Google Fonts hint comment at the top of an SVG document. */
export function upsertFontHintComment(doc: Document, hintText: string): void {
  const root = doc.documentElement;
  for (const node of Array.from(root.childNodes)) {
    if (node.nodeType === 8 && (node.nodeValue ?? "").includes(FONT_HINT_PREFIX)) {
      node.remove();
    }
  }
  if (!hintText) return;
  // Guard against "--" inside XML comments per XML 1.0 spec.
  const safe = hintText.replaceAll("--", "-");
  root.prepend(doc.createComment(safe));
}
