import assert from "node:assert/strict";
import test from "node:test";
import { localFontFallbacks } from "../src/font-fallback.js";

test("weak fits try only available common fonts without duplicating choices", () => {
  const choices = [{ family: "Arial", weight: "400" }];
  assert.deepEqual(localFontFallbacks(choices, ["Arial", "Helvetica Neue"], .9), []);
  assert.deepEqual(localFontFallbacks(choices, ["Arial", "Helvetica Neue", "Missing"], .3), [
    { family: "Helvetica Neue", weight: "400", style: "normal" },
    { family: "Helvetica Neue", weight: "700", style: "normal" },
    { family: "Arial", weight: "700", style: "normal" },
  ]);
});
