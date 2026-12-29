/**
 * Plain-English vector summary badge + technical tooltip (Service #6).
 *
 * Designed for normal humans first ("37 editable shapes · Clean curves · 12.4 KB")
 * while tucking curve-point & primitive counts into the hover tooltip for
 * Illustrator / Figma / Cricut / laser-cutter power users.
 */
import type { ConvertStats } from "./protocol.js";
import { utf8Bytes } from "./zip.js";

export interface VectorSummary {
  /** Short, jargon-free summary shown in the SVG pane header. */
  label: string;
  /** Detailed technical breakdown shown on hover (`title`). */
  tooltip: string;
  shapes: number;
  liveText: number;
  bytes: number;
}

export function formatByteSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb < 10 ? kb.toFixed(1) : Math.round(kb)} KB`;
  return `${(kb / 1024).toFixed(2)} MB`;
}

/** Count drawable vector elements and live `<text>` elements outside `<defs>`. */
export function countSvgDrawables(svg: string): { shapes: number; liveText: number } {
  const withoutDefs = svg.replace(/<defs\b[\s\S]*?<\/defs>/gi, "");
  const shapeMatches = withoutDefs.match(/<(?:path|rect|circle|ellipse|polygon|polyline|line)\b/gi);
  const textMatches = withoutDefs.match(/<text\b/gi);
  return {
    shapes: shapeMatches ? shapeMatches.length : 0,
    liveText: textMatches ? textMatches.length : 0,
  };
}

export function describeVectorSummary(
  svg: string,
  stats?: Partial<ConvertStats> | null,
): VectorSummary {
  const bytes = utf8Bytes(svg).length;
  const sizeLabel = formatByteSize(bytes);
  const counted = countSvgDrawables(svg);
  const shapes = counted.shapes;
  const liveText = counted.liveText;

  const anchors = typeof stats?.anchors === "number" ? stats.anchors : undefined;
  const primitives = typeof stats?.primitives === "number" ? stats.primitives : undefined;
  const statShapes = typeof stats?.shapes === "number" && stats.shapes > 0 ? stats.shapes : shapes;
  const ptsPerShape = anchors !== undefined && statShapes > 0 ? anchors / statShapes : undefined;

  let curvePhrase = "Editable vectors";
  if (ptsPerShape !== undefined) {
    if (ptsPerShape <= 12) {
      curvePhrase = primitives !== undefined && primitives >= 0.5 * statShapes
        ? "Simple shapes"
        : "Clean curves";
    } else if (ptsPerShape <= 24) {
      curvePhrase = "Smooth paths";
    } else {
      curvePhrase = "Detailed paths";
    }
  }

  const parts: string[] = [
    `${shapes} editable ${shapes === 1 ? "shape" : "shapes"}`,
  ];
  if (liveText > 0) {
    parts.push(`${liveText} live ${liveText === 1 ? "text line" : "text lines"}`);
  }
  parts.push(curvePhrase, sizeLabel);

  const techParts: string[] = [
    `${shapes} vector ${shapes === 1 ? "shape" : "shapes"}`,
  ];
  if (primitives !== undefined && primitives > 0) {
    techParts.push(`${primitives} true geometric ${primitives === 1 ? "primitive" : "primitives"} (circles/rectangles/polygons)`);
  }
  if (liveText > 0) {
    techParts.push(`${liveText} editable SVG <text> ${liveText === 1 ? "layer" : "layers"}`);
  }
  if (anchors !== undefined && ptsPerShape !== undefined) {
    techParts.push(
      `${anchors} curve points (${ptsPerShape.toFixed(1)} points/shape — fewer points means smoother, easier editing in Illustrator, Figma, Inkscape, or cutters)`,
    );
  }
  techParts.push(`${sizeLabel} SVG`);

  return {
    label: parts.join(" · "),
    tooltip: techParts.join(", ") + ".",
    shapes,
    liveText,
    bytes,
  };
}
