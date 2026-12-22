export interface CatalogFamily {
  family: string;
  variants: string[];
}

export interface SubstituteFace {
  family: string;
  weight: string;
  style: "normal" | "italic";
}

/** Select the nearest available Google Fonts variant to a benchmark style. */
export function substituteFace(family: string, style: string, catalog: CatalogFamily[]): SubstituteFace | null {
  const entry = catalog.find(row => row.family === family);
  if (!entry) return null;
  const s = style.toLowerCase().replace(/[^a-z]/g, "");
  const italic = /italic|oblique|kursiv/.test(s);
  const weight = /black|heavy/.test(s) ? 900 : /extrabold|ultrabold/.test(s) ? 800 :
    /semibold|demibold/.test(s) ? 600 : /bold/.test(s) ? 700 :
    /medium/.test(s) ? 500 : /extralight|ultralight/.test(s) ? 200 :
    /thin|hairline/.test(s) ? 100 : /light|mager/.test(s) ? 300 : 400;
  const variants = entry.variants.filter(v => /^[1-9]00i?$/.test(v));
  variants.sort((a, b) => {
    const distance = (v: string) => (v.endsWith("i") === italic ? 0 : 1000) + Math.abs(parseInt(v) - weight);
    return distance(a) - distance(b) || parseInt(a) - parseInt(b);
  });
  const variant = variants[0];
  return variant ? { family, weight: variant.slice(0, 3), style: variant.endsWith("i") ? "italic" : "normal" } : null;
}
