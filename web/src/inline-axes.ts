/**
 * Pure variable-font axis selection and bounded coarse-to-fine pixel auto-fit helper.
 *
 * Works strictly with the public Google Fonts OFL axis specs from ``variable-index.json``
 * and a caller-supplied pixel-overlap scoring callback — zero DOM dependencies, zero Adobe data.
 */

import type { VariableAxisSpec } from "./variable-space.js";
import { formatVariationSettings } from "./variable-space.js";

const AXIS_PRIORITY = ["wght", "wdth", "opsz", "GRAD", "SOFT", "slnt", "CRSV", "MONO", "CASL", "ROND"];

export function pickEditableAxes(axes: readonly VariableAxisSpec[], max = 4): VariableAxisSpec[] {
  const valid = axes.filter(a => Number.isFinite(a.min) && Number.isFinite(a.max) && a.max > a.min);
  const rank = (tag: string) => {
    const idx = AXIS_PRIORITY.indexOf(tag);
    return idx >= 0 ? idx : AXIS_PRIORITY.length;
  };
  return [...valid].sort((a, b) => rank(a.tag) - rank(b.tag)).slice(0, Math.max(0, max));
}

export function defaultAxisValues(axes: readonly VariableAxisSpec[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const a of axes) {
    out[a.tag] = clampAxis(a, a.default);
  }
  return out;
}

export function clampAxis(axis: VariableAxisSpec, value: number): number {
  if (!Number.isFinite(value)) return axis.default;
  return Math.max(axis.min, Math.min(axis.max, value));
}

/** Parse CSS ``font-variation-settings`` declarations into axis values bounded by ``axes``. */
export function parseVariationValues(variations: string, axes: readonly VariableAxisSpec[]): Record<string, number> {
  const out = defaultAxisValues(axes);
  if (!variations) return out;
  const byTag = new Map(axes.map(a => [a.tag, a]));
  const re = /["']([A-Za-z0-9]{4})["']\s+(-?\d+(?:\.\d+)?)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(variations)) !== null) {
    const axis = byTag.get(m[1]!);
    if (axis) out[axis.tag] = clampAxis(axis, Number(m[2]));
  }
  return out;
}

/** Format axis values as a raw CSS declaration value (no property name or semicolon). */
export function formatAxisValues(values: Record<string, number>): string {
  return formatVariationSettings(values)
    .replace(/^font-variation-settings:\s*/i, "")
    .replace(/;\s*$/, "")
    .trim();
}

export interface AutoFitResult {
  values: Record<string, number>;
  score: number;
  initialScore: number;
  improved: boolean;
  evaluations: number;
  variations: string;
}

export interface AutoFitOptions {
  optimizeTags?: readonly string[];
  coarseSteps?: number;
  refineRounds?: number;
}

function snapValue(axis: VariableAxisSpec, v: number): number {
  const clamped = clampAxis(axis, v);
  if (axis.tag === "wght" || axis.tag === "wdth") {
    return clampAxis(axis, Math.round(clamped / 5) * 5);
  }
  if (axis.max - axis.min >= 10) {
    return Math.round(clamped);
  }
  return Math.round(clamped * 10) / 10;
}

/**
 * Bounded coarse-to-fine coordinate search maximizing ``score(values)`` over
 * editable variable axes (default: ``wght`` and ``wdth``).
 */
export function autoFitAxes(
  axes: readonly VariableAxisSpec[],
  initial: Record<string, number>,
  scoreFn: (values: Record<string, number>) => number,
  options: AutoFitOptions = {},
): AutoFitResult {
  const optimizeTags = options.optimizeTags ?? ["wght", "wdth"];
  const coarseSteps = Math.max(3, Math.min(9, options.coarseSteps ?? 5));
  const refineRounds = Math.max(0, Math.min(3, options.refineRounds ?? 2));

  const current: Record<string, number> = {};
  for (const a of axes) current[a.tag] = clampAxis(a, initial[a.tag] ?? a.default);

  const cache = new Map<string, number>();
  let evaluations = 0;
  const evalScore = (vals: Record<string, number>): number => {
    const key = axes.map(a => `${a.tag}=${vals[a.tag]}`).join(",");
    const hit = cache.get(key);
    if (hit !== undefined) return hit;
    evaluations++;
    const s = scoreFn({ ...vals });
    const clean = Number.isFinite(s) ? s : -Infinity;
    cache.set(key, clean);
    return clean;
  };

  const initialScore = evalScore(current);
  let bestScore = initialScore;

  const targetAxes = optimizeTags
    .map(tag => axes.find(a => a.tag === tag))
    .filter((a): a is VariableAxisSpec => a !== undefined && a.max > a.min);

  for (const axis of targetAxes) {
    const span = axis.max - axis.min;
    // 1. Coarse grid across the full axis range.
    for (let i = 0; i < coarseSteps; i++) {
      const candidate = snapValue(axis, axis.min + (span * i) / (coarseSteps - 1));
      const trial = { ...current, [axis.tag]: candidate };
      const s = evalScore(trial);
      if (s > bestScore + 1e-6) {
        bestScore = s;
        current[axis.tag] = candidate;
      }
    }
    // 2. Local halving refinement around the current best value.
    let step = span / (2 * (coarseSteps - 1));
    for (let r = 0; r < refineRounds; r++) {
      for (const delta of [-step, step]) {
        const candidate = snapValue(axis, (current[axis.tag] ?? axis.default) + delta);
        const trial = { ...current, [axis.tag]: candidate };
        const s = evalScore(trial);
        if (s > bestScore + 1e-6) {
          bestScore = s;
          current[axis.tag] = candidate;
        }
      }
      step *= 0.5;
    }
  }

  return {
    values: current,
    score: bestScore,
    initialScore,
    improved: bestScore > initialScore + 1e-4,
    evaluations,
    variations: formatAxisValues(current),
  };
}
