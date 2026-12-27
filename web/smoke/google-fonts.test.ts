import assert from "node:assert/strict";
import test from "node:test";
import { googleCssUrl } from "../src/google-fonts.ts";

test("googleCssUrl emits static weight by default and variable range when supplied", () => {
  assert.equal(
    googleCssUrl({ family: "Roboto Flex", weight: "600", style: "normal" }),
    "https://fonts.googleapis.com/css2?family=Roboto+Flex:ital,wght@0,600&display=swap",
  );
  assert.equal(
    googleCssUrl({ family: "Roboto Flex", weight: "600", style: "normal", weightRange: [100, 900] }),
    "https://fonts.googleapis.com/css2?family=Roboto+Flex:ital,wght@0,100..900&display=swap",
  );
  assert.equal(
    googleCssUrl({ family: "Fraunces", weight: "700", style: "italic", weightRange: [300, 700] }),
    "https://fonts.googleapis.com/css2?family=Fraunces:ital,wght@1,300..700&display=swap",
  );
});
