import test from "node:test";
import assert from "node:assert/strict";
import { decodeHalf, rankEmbeddings } from "../src/fontid.js";

test("decode the little-endian float16 index exported by FontID", () => {
  const bytes = Uint8Array.from([0x00, 0x3c, 0x00, 0xbc, 0x00, 0x38, 0x00, 0x00]);
  assert.deepEqual([...decodeHalf(bytes.buffer)], [1, -1, .5, 0]);
});

test("rank by cosine similarity and deduplicate styles by family", () => {
  const styles = [
    { family_name: "A", style_name: "A Regular", foundry: "", slug: "a" },
    { family_name: "A", style_name: "A Bold", foundry: "", slug: "a" },
    { family_name: "B", style_name: "B Regular", foundry: "", slug: "b" },
  ];
  const hits = rankEmbeddings(Float32Array.of(1, 0), Float32Array.of(0, 1, 2, 0, 1, 1), styles);
  assert.deepEqual(hits.map(hit => hit.style_name), ["A Bold", "B Regular"]);
  assert.throws(() => rankEmbeddings(Float32Array.of(1), Float32Array.of(1), styles));
});

test("include usable alternatives when closer matches cannot be loaded", () => {
  const styles = Array.from({ length: 11 }, (_, i) => ({
    family_name: `Family ${i}`, style_name: `Family ${i} Regular`, foundry: "", slug: `family-${i}`,
  }));
  const vectors = Float32Array.from(styles.flatMap((_, i) => [1, i / 10]));
  const hits = rankEmbeddings(Float32Array.of(1, 0), vectors, styles, new Set(["Family 9", "Family 10"]));
  assert.equal(hits.length, 10);
  assert.deepEqual(hits.slice(-2).map(hit => hit.family_name), ["Family 9", "Family 10"]);
  assert.equal(hits[0]?.family_name, "Family 0");
});
