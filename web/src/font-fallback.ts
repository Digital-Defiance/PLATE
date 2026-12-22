import type { FontChoice } from "./text-fit.js";

const COMMON = ["Helvetica Neue", "Helvetica", "Arial", "Avenir Next", "Avenir", "Futura",
  "Gill Sans", "Verdana", "Trebuchet MS", "Tahoma", "Georgia", "Times New Roman",
  "Baskerville", "Palatino"];

/** Small, local-only second pass when the visual index proposes a weak fit. */
export function localFontFallbacks(choices: FontChoice[], installed: string[], score: number): FontChoice[] {
  if (Number.isFinite(score) && score >= .8) return [];
  const available = new Set(installed);
  const seen = new Set(choices.map(f => `${f.family.toLowerCase()}|${f.weight}|${f.style ?? "normal"}`));
  const result: FontChoice[] = [];
  for (const family of COMMON) {
    if (!available.has(family)) continue;
    for (const weight of ["400", "700"]) {
      const key = `${family.toLowerCase()}|${weight}|normal`;
      if (seen.has(key)) continue;
      seen.add(key);
      result.push({ family, weight, style: "normal" });
    }
  }
  return result;
}
