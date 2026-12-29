import type { FontChoice } from "./text-fit.js";

/** Resolve a predicted style to a face actually listed by Google Fonts. */
export function catalogFace(variants: readonly string[] | undefined, weight: string,
  style: "normal" | "italic"): Pick<FontChoice, "weight" | "style"> {
  if (!variants?.length) return { weight, style };
  const faces = variants.flatMap(value => {
    const match = /^(\d+)(i?)$/.exec(value);
    return match ? [{ weight: match[1]!, style: match[2] ? "italic" as const : "normal" as const }] : [];
  });
  if (!faces.length) return { weight, style };
  const sameStyle = faces.filter(face => face.style === style);
  return (sameStyle.length ? sameStyle : faces).reduce((best, face) =>
    Math.abs(Number(face.weight) - Number(weight)) < Math.abs(Number(best.weight) - Number(weight)) ? face : best);
}

const COMMON = ["Helvetica Neue", "Helvetica", "Arial", "Avenir Next", "Avenir", "Futura",
  "Gill Sans", "Verdana", "Trebuchet MS", "Tahoma", "Georgia", "Times New Roman",
  "Baskerville", "Palatino"];

/** Keep the current full fit eligible when an expanded search uses a quick ranking. */
export function withCurrentFace(choices: FontChoice[], current: FontChoice | null): FontChoice[] {
  if (!current) return choices;
  const key = (face: FontChoice) => `${face.family.toLowerCase()}|${face.weight}|${face.style ?? "normal"}`;
  return choices.some(face => key(face) === key(current)) ? choices : [...choices, current];
}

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
/** Reference matches identify a family. Compare its available upright weights when fitting. */
export function referenceWeights(variants?: readonly string[]): string[] {
  if (!variants) return ["400", "700"];
  const weights = [...new Set(variants.filter(v => /^\d+$/.test(v)).map(Number)
    .filter(w => w >= 100 && w <= 1000))];
  if (!weights.length) return ["400"];
  const closest = (target: number) => weights.reduce((a, b) => Math.abs(b - target) < Math.abs(a - target) ? b : a);
  return [...new Set([closest(400), closest(700)])].map(String);
}
