import assert from "node:assert/strict";
import test from "node:test";
import { catalogFace, localFontFallbacks, withCurrentFace } from "../src/font-fallback.js";

test("predicted Google styles resolve to downloadable catalog faces", () => {
  assert.deepEqual(catalogFace(["400"], "500", "normal"), { weight: "400", style: "normal" });
  assert.deepEqual(catalogFace(["400", "700", "700i"], "600", "italic"), { weight: "700", style: "italic" });
  assert.deepEqual(catalogFace(["400", "700"], "650", "italic"), { weight: "700", style: "normal" });
});

test("weak fits try only available common fonts without duplicating choices", () => {
  const choices = [{ family: "Arial", weight: "400" }];
  assert.deepEqual(localFontFallbacks(choices, ["Arial", "Helvetica Neue"], .9), []);
  assert.deepEqual(localFontFallbacks(choices, ["Arial", "Helvetica Neue", "Missing"], .3), [
    { family: "Helvetica Neue", weight: "400", style: "normal" },
    { family: "Helvetica Neue", weight: "700", style: "normal" },
    { family: "Arial", weight: "700", style: "normal" },
  ]);
});

test("expanded search retains the current face without duplicating styles", () => {
  const choices = [{ family: "Arial", weight: "400" }];
  assert.deepEqual(withCurrentFace(choices, { family: "arial", weight: "400", style: "normal" }), choices);
  const bold = { family: "Arial", weight: "700", style: "normal" as const };
  assert.deepEqual(withCurrentFace(choices, bold), [...choices, bold]);
  assert.deepEqual(withCurrentFace(choices, null), choices);
  assert.equal(choices.length, 1);
});

test("reference families compare only available upright weights", async () => {
  const { referenceWeights } = await import("../src/font-fallback.js");
  assert.deepEqual(referenceWeights(["300", "400", "700", "700i"]), ["400", "700"]);
  assert.deepEqual(referenceWeights(["500", "500i"]), ["500"]);
  assert.deepEqual(referenceWeights(["400", "600"]), ["400", "600"]);
  assert.deepEqual(referenceWeights(), ["400", "700"]);
});
