/**
 * SVG export modes & developer clipboard formats:
 * - "layered"        : full Illustrator/Inkscape layer metadata (default)
 * - "self-contained" : embeds subsetted Google/uploaded @font-face rules so live
 *                      <text>/<textPath> renders identically offline anywhere
 * - "compact"        : strips Illustrator/Inkscape namespaces, layer attributes,
 *                      and XML declarations for lightweight web embedding
 * - toReactJsx       : converts compact SVG into a typed React/JSX component
 */

export type SvgExportMode = "layered" | "self-contained" | "compact";

const JSX_ATTR_MAP: Readonly<Record<string, string>> = {
  "accent-height": "accentHeight",
  "alignment-baseline": "alignmentBaseline",
  "arabic-form": "arabicForm",
  "baseline-shift": "baselineShift",
  "cap-height": "capHeight",
  class: "className",
  "clip-path": "clipPath",
  "clip-rule": "clipRule",
  "color-interpolation": "colorInterpolation",
  "color-interpolation-filters": "colorInterpolationFilters",
  "dominant-baseline": "dominantBaseline",
  "fill-opacity": "fillOpacity",
  "fill-rule": "fillRule",
  "flood-color": "floodColor",
  "flood-opacity": "floodOpacity",
  "font-family": "fontFamily",
  "font-size": "fontSize",
  "font-size-adjust": "fontSizeAdjust",
  "font-stretch": "fontStretch",
  "font-style": "fontStyle",
  "font-variant": "fontVariant",
  "font-weight": "fontWeight",
  "glyph-name": "glyphName",
  "glyph-orientation-horizontal": "glyphOrientationHorizontal",
  "glyph-orientation-vertical": "glyphOrientationVertical",
  "horiz-adv-x": "horizAdvX",
  "horiz-origin-x": "horizOriginX",
  "image-rendering": "imageRendering",
  "letter-spacing": "letterSpacing",
  "lighting-color": "lightingColor",
  "marker-end": "markerEnd",
  "marker-mid": "markerMid",
  "marker-start": "markerStart",
  "overline-position": "overlinePosition",
  "overline-thickness": "overlineThickness",
  "paint-order": "paintOrder",
  "panose-1": "panose1",
  "pointer-events": "pointerEvents",
  "rendering-intent": "renderingIntent",
  "shape-rendering": "shapeRendering",
  "stop-color": "stopColor",
  "stop-opacity": "stopOpacity",
  "strikethrough-position": "strikethroughPosition",
  "strikethrough-thickness": "strikethroughThickness",
  "stroke-dasharray": "strokeDasharray",
  "stroke-dashoffset": "strokeDashoffset",
  "stroke-linecap": "strokeLinecap",
  "stroke-linejoin": "strokeLinejoin",
  "stroke-miterlimit": "strokeMiterlimit",
  "stroke-opacity": "strokeOpacity",
  "stroke-width": "strokeWidth",
  "text-anchor": "textAnchor",
  "text-decoration": "textDecoration",
  "text-rendering": "textRendering",
  "underline-position": "underlinePosition",
  "underline-thickness": "underlineThickness",
  "unicode-bidi": "unicodeBidi",
  "unicode-range": "unicodeRange",
  "units-per-em": "unitsPerEm",
  "v-alphabetic": "vAlphabetic",
  "v-hanging": "vHanging",
  "v-ideographic": "vIdeographic",
  "v-mathematical": "vMathematical",
  "vector-effect": "vectorEffect",
  "vert-adv-y": "vertAdvY",
  "vert-origin-x": "vertOriginX",
  "vert-origin-y": "vertOriginY",
  "word-spacing": "wordSpacing",
  "writing-mode": "writingMode",
  "x-height": "xHeight",
  "xlink:actuate": "xlinkActuate",
  "xlink:arcrole": "xlinkArcrole",
  "xlink:href": "xlinkHref",
  "xlink:role": "xlinkRole",
  "xlink:show": "xlinkShow",
  "xlink:title": "xlinkTitle",
  "xlink:type": "xlinkType",
  "xml:base": "xmlBase",
  "xml:lang": "xmlLang",
  "xml:space": "xmlSpace",
  "xmlns:xlink": "xmlnsXlink",
};

/** Strip desktop-editor namespaces/attributes and XML preambles for clean web `<svg>` use. */
export function toCompactWebSvg(svg: string): string {
  return svg
    .replace(/^\s*<\?xml[^>]*\?>\s*/i, "")
    .replace(/<!--[\s\S]*?-->\s*/g, "")
    .replace(/\s+xmlns:(?:inkscape|i|sodipodi)="[^"]*"/g, "")
    .replace(/\s+(?:inkscape|i|sodipodi):[a-zA-Z0-9_-]+="[^"]*"/g, "")
    .replace(/\s+data-name="[^"]*"/g, "")
    .trim();
}

function cssPropToCamel(prop: string): string {
  return prop.trim().replace(/-([a-z])/g, (_, ch: string) => ch.toUpperCase());
}

function inlineStyleToJsx(rawStyle: string): string {
  const entries: string[] = [];
  for (const part of rawStyle.split(";")) {
    const colon = part.indexOf(":");
    if (colon <= 0) continue;
    const key = cssPropToCamel(part.slice(0, colon));
    const val = part.slice(colon + 1).trim();
    if (!key || !val) continue;
    entries.push(`${key}: ${JSON.stringify(val)}`);
  }
  return entries.length ? `style={{ ${entries.join(", ")} }}` : "";
}

/** Convert a source filename (e.g. `my-badge_2.png`) into a PascalCase component identifier. */
export function toComponentName(filename: string): string {
  const base = filename.replace(/\.[^.]+$/, "").replace(/[^a-zA-Z0-9]+/g, " ").trim();
  const pascal = base
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w[0]!.toUpperCase() + w.slice(1))
    .join("");
  if (!pascal) return "PlateGraphic";
  return /^[0-9]/.test(pascal) ? `Svg${pascal}` : pascal;
}

/** Convert an SVG string into a ready-to-paste React/TypeScript JSX component. */
export function toReactJsx(svg: string, componentName = "PlateGraphic"): string {
  let jsx = toCompactWebSvg(svg);
  // Convert inline style="..." attributes into JSX style={{ ... }} objects.
  jsx = jsx.replace(/\bstyle="([^"]*)"/g, (_, css: string) => inlineStyleToJsx(css));
  // Convert <style>...</style> contents to template literal children so braces don't break JSX.
  jsx = jsx.replace(/<style([^>]*)>([\s\S]*?)<\/style>/g, (_, attrs: string, css: string) => {
    const safe = css.replace(/`/g, "\\`").replace(/\$\{/g, "\\${");
    return `<style${attrs}>{\`${safe}\`}</style>`;
  });
  // Convert SVG hyphenated/namespaced attributes inside tags to React camelCase.
  jsx = jsx.replace(/\s([a-zA-Z_][a-zA-Z0-9_.:-]*)=("[^"]*")/g, (full, attr: string, val: string) => {
    if (attr.startsWith("data-") || attr.startsWith("aria-")) return full;
    const mapped = JSX_ATTR_MAP[attr];
    return mapped ? ` ${mapped}=${val}` : full;
  });
  // Spread {...props} onto the root <svg ...> tag.
  jsx = jsx.replace(/^<svg\b([^>]*)>/, "<svg$1 {...props}>");

  const safeName = /^[A-Z][A-Za-z0-9_]*$/.test(componentName) ? componentName : "PlateGraphic";
  const indented = jsx
    .split("\n")
    .map((line) => `    ${line}`)
    .join("\n");
  return `import type * as React from "react";\n\nexport function ${safeName}(props: React.SVGProps<SVGSVGElement>) {\n  return (\n${indented}\n  );\n}\n`;
}
