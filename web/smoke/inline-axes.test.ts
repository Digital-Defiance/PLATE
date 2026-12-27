import assert from "node:assert/strict";
import test from "node:test";
import { autoFitAxes, defaultAxisValues, parseVariationValues, pickEditableAxes } from "../src/inline-axes.js";
import type { VariableAxisSpec } from "../src/variable-space.js";

const AXES: VariableAxisSpec[] = [
  { tag: "CASL", min: 0, default: 0, max: 1 },
  { tag: "opsz", min: 9, default: 14, max: 144 },
  { tag: "wdth", min: 75, default: 100, max: 125 },
  { tag: "wght", min: 100, default: 400, max: 900 },
  { tag: "SOFT", min: 0, default: 0, max: 100 },
  { tag: "BADX", min: 5, default: 5, max: 5 }, // degenerate axis must be filtered out
];

test("pickEditableAxes prioritizes wght/wdth/opsz and filters degenerate axes", () => {
  const picked = pickEditableAxes(AXES, 4);
  assert.deepEqual(picked.map(a => a.tag), ["wght", "wdth", "opsz", "SOFT"]);
});

test("parseVariationValues restores valid declarations and clamps out-of-range values", () => {
  const vals = parseVariationValues(`"wght" 999, "wdth" 88.5, "XXXX" 12`, pickEditableAxes(AXES, 4));
  assert.equal(vals.wght, 900);
  assert.equal(vals.wdth, 88.5);
  assert.equal(vals.opsz, 14);
  assert.equal(vals.SOFT, 0);
});

test("autoFitAxes converges onto target wght and wdth with bounded evaluations", () => {
  const axes = pickEditableAxes(AXES, 2); // wght, wdth
  const targetW = 675;
  const targetWdth = 90;
  const res = autoFitAxes(
    axes,
    defaultAxisValues(axes),
    vals => 1 - Math.abs((vals.wght ?? 400) - targetW) / 800 - Math.abs((vals.wdth ?? 100) - targetWdth) / 100,
    { optimizeTags: ["wght", "wdth"], coarseSteps: 5, refineRounds: 2 },
  );
  assert.equal(res.improved, true);
  assert.ok(Math.abs((res.values.wght ?? 0) - targetW) <= 50, `wght=${res.values.wght}`);
  assert.ok(Math.abs((res.values.wdth ?? 0) - targetWdth) <= 5, `wdth=${res.values.wdth}`);
  assert.ok(res.evaluations <= 22, `too many evals: ${res.evaluations}`);
  assert.match(res.variations, /"wght"/);
  assert.match(res.variations, /"wdth"/);
  // Must be bare declaration value compatible with text-editor.ts VARIATION_RE.
  assert.match(res.variations, /^"[A-Za-z0-9 ]{4}" -?\d+(?:\.\d+)?(?:, "[A-Za-z0-9 ]{4}" -?\d+(?:\.\d+)?)*$/);
});
