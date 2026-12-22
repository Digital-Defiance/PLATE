import assert from "node:assert/strict";
import test from "node:test";
import { assessTextFit, shiftCharacter } from "../src/letter-quality.js";

test("only confident, sufficiently overlapping fits are selected by default", () => {
  assert.equal(assessTextFit(.85, 91, 7, "LANTERN").eligible, true);
  assert.deepEqual(assessTextFit(.7, 65, 1, "LANTERN").reasons,
    ["low ink overlap", "uncertain text", "uncertain outline selection"]);
  assert.equal(assessTextFit(NaN, 95, 7, "LANTERN").eligible, false);
  assert.equal(assessTextFit(.9, NaN, 7, "LANTERN").eligible, false);
  assert.equal(assessTextFit(.9, 95, 50, "LANTERN").eligible, false);
  assert.equal(assessTextFit(.9, 95, 0, "").eligible, false);
});

test("nudging one character compensates the next SVG dx offset", () => {
  assert.equal(shiftCharacter("ABC", "0, 2, -1", 1, .5), "0, 2.5, -1.5");
  assert.equal(shiftCharacter("ABC", "", 0, 1), "1, -1, 0");
  assert.equal(shiftCharacter("ABC", "", 2, -1), "0, 0, -1");
  assert.equal(shiftCharacter("A B", "", 2, .25), "0, 0, 0.25");
  assert.equal(shiftCharacter("ABC", "0, 2", 4, 1), "0, 2");
  assert.equal(shiftCharacter("ABC", "bad", 1, 1), "bad");
});
