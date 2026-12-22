import assert from "node:assert/strict";
import test from "node:test";
import { substituteFace } from "../src/substitution-faces.js";

const catalog = [{ family: "Example", variants: ["300", "400", "600", "700", "700i"] }];

test("maps benchmark styles to available variants", () => {
  assert.deepEqual(substituteFace("Example", "SemiBold", catalog), { family: "Example", weight: "600", style: "normal" });
  assert.deepEqual(substituteFace("Example", "Bold Italic", catalog), { family: "Example", weight: "700", style: "italic" });
  assert.deepEqual(substituteFace("Example", "Thin", catalog), { family: "Example", weight: "300", style: "normal" });
});

test("handles missing families and missing variants", () => {
  assert.equal(substituteFace("Missing", "Regular", catalog), null);
  assert.equal(substituteFace("Example", "Regular", [{ family: "Example", variants: [] }]), null);
  assert.deepEqual(substituteFace("Example", "Italic", catalog), { family: "Example", weight: "700", style: "italic" });
});
