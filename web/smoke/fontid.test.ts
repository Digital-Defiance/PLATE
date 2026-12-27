import test from "node:test";
import assert from "node:assert/strict";
import { adobeLinks, decodeHalf, rankEmbeddings, matchConfidence, matchName, smallLetteringWarning } from "../src/fontid.js";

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

test("show both the plain and Variable listings of a shared style", () => {
  const plain = { family_name: "Sample", slug: "sample" }, twin = { family_name: "Sample Variable", slug: "sample-variable", twin: true as const };
  const base = { foundry: "", source: "adobe" };
  const styles = [
    { ...base, ...twin, twin: undefined, style_name: "Bold", match_family: plain, adobe_listings: [plain, twin] },
    { ...base, ...plain, style_name: "Sample Bold", adobe_listings: [plain, twin] },
    { ...base, family_name: "Sample Variable", slug: "sample-variable", style_name: "Condensed Thin" },
    { ...base, family_name: "Other", slug: "other", style_name: "Other Regular" },
  ];
  const vectors = Float32Array.of(1, 0, 1, .1, 1, .2, 1, .3);
  const shared = rankEmbeddings(Float32Array.of(1, 0), vectors, styles);
  assert.deepEqual(shared.map(hit => hit.family_name), ["Sample", "Other"]);
  assert.deepEqual(adobeLinks(shared[0]!), [
    { name: "Sample", url: "https://fonts.adobe.com/fonts/sample" },
    { name: "Sample Variable", url: "https://fonts.adobe.com/fonts/sample-variable" },
  ]);
  // A style only the Variable listing has keeps that listing, and neither name is repeated.
  const only = rankEmbeddings(Float32Array.of(1, 0), Float32Array.of(1, .2, 1, .1, 1, 0, 1, .3), styles);
  assert.deepEqual(only.map(hit => hit.family_name), ["Sample Variable", "Sample", "Other"]);
  assert.deepEqual(only.map(hit => adobeLinks(hit).map(link => link.name)), [["Sample Variable"], ["Sample"], ["Other"]]);
});

test("name the Variable listing even when a plain-only style ranks first", () => {
  const twin = { family_name: "Sample Variable", slug: "sample-variable", twin: true as const };
  const styles = [
    { family_name: "Sample", slug: "sample", foundry: "", style_name: "Sample 18pt" },
    { family_name: "Sample Variable", slug: "sample-variable", foundry: "", style_name: "Bold",
      match_family: { family_name: "Sample", slug: "sample" }, adobe_listings: [twin] },
    { family_name: "Other", slug: "other", foundry: "", style_name: "Other" },
  ];
  const hits = rankEmbeddings(Float32Array.of(1, 0), Float32Array.of(1, 0, 1, .1, 1, .2), styles);
  assert.deepEqual(hits.map(hit => hit.style_name), ["Sample 18pt", "Other"]);
  assert.deepEqual(adobeLinks(hits[0]!).map(link => link.name), ["Sample Variable"]);
});

test("match a misfiled style as its own family and keep its Adobe page", () => {
  const styles = [
    { family_name: "Parent", slug: "parent", foundry: "", style_name: "Parent Alternates Light",
      match_family: { family_name: "Parent Alternates", slug: "parent-alternates" },
      adobe_listings: [{ family_name: "Parent", slug: "parent" }] },
    { family_name: "Parent", slug: "parent", foundry: "", style_name: "Parent Light" },
  ];
  const hits = rankEmbeddings(Float32Array.of(1, 0), Float32Array.of(1, 0, 1, .1), styles);
  assert.deepEqual(hits.map(hit => hit.family_name), ["Parent Alternates", "Parent"]);
  assert.deepEqual(adobeLinks(hits[0]!).map(link => link.name), ["Parent"]);
  assert.deepEqual(adobeLinks(hits[1]!), []);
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

test("confidence uses the next distinct family and abstains on invalid data", () => {
  const hits = [{ family_name: "A", score: .9 }, { family_name: "A", score: .89 },
    { family_name: "B", score: .5 }];
  assert.equal(matchConfidence(hits, .3), "strong");
  assert.equal(matchConfidence(hits, .5), "uncertain");
  assert.equal(matchConfidence(hits.slice(0, 2), .1), null);
  assert.equal(matchConfidence(hits, NaN), null);
});

test("warn only for valid small source-pixel lettering", () => {
  assert.match(smallLetteringWarning(12)!, /12 pixels/);
  assert.equal(smallLetteringWarning(16), null);
  assert.equal(smallLetteringWarning(undefined), null);
  assert.equal(smallLetteringWarning(NaN), null);
});

test("bound the expanded usable-font shortlist", () => {
  const styles = Array.from({ length: 30 }, (_, i) => ({
    family_name: `Family ${i}`, style_name: `Family ${i} Regular`, foundry: "", slug: `family-${i}`,
  }));
  const vectors = Float32Array.from(styles.flatMap((_, i) => [1, i / 10]));
  const usable = new Set(styles.map(s => s.family_name));
  const hits = rankEmbeddings(Float32Array.of(1, 0), vectors, styles, usable, 1000);
  assert.equal(hits.length, 16);
  assert.equal(rankEmbeddings(Float32Array.of(1, 0), vectors, styles, usable).length, 8);
});

test("select script references only for unambiguous lettering", async () => {
  const { referenceGroup } = await import("../src/fontid-scripts.js");
  assert.equal(referenceGroup("Ελληνικά γράμματα"), "greek");
  assert.equal(referenceGroup("Русский текст"), "cyrillic");
  assert.equal(referenceGroup("اللغة العربية 123"), "arabic");
  assert.equal(referenceGroup("עברית"), "hebrew");
  assert.equal(referenceGroup("हिन्दी भाषा"), "devanagari");
  assert.equal(referenceGroup("日本語かな"), "japanese");
  assert.equal(referenceGroup("한국어 漢字"), "korean");
  assert.equal(referenceGroup("中文漢字"), "chinese");
  assert.equal(referenceGroup("日本語", "jpn"), "japanese");
  assert.equal(referenceGroup("漢字", "kor"), "korean");
  assert.equal(referenceGroup("Latin العربية"), null);
  assert.equal(referenceGroup("123 —"), null);
  assert.equal(referenceGroup("Research"), null);
});

test("keep general matches without duplicating reference families", async () => {
  const { withGeneralAlternatives } = await import("../src/fontid.js");
  const style = (name: string) => ({ family_name: name, style_name: name + " Regular", foundry: "", slug: name, score: .5 });
  const ref = { ...style("A"), reference: true as const };
  assert.deepEqual(withGeneralAlternatives([ref], [style("A"), style("B")]).map(h => h.family_name), ["A", "B"]);
});

test("name the family when a catalog style is only a weight", () => {
  const name = (style_name: string, family_name: string) => matchName({ style_name, family_name });
  assert.equal(name("Text Bold", "Atlante Variable"), "Atlante Variable Text Bold");
  assert.equal(name("Bold", "Archivo"), "Archivo Bold");
  assert.equal(name("Display Medium", "Graveur Display Variable"), "Graveur Display Variable Display Medium");
  assert.equal(name("Runda Bold", "Runda"), "Runda Bold");
  assert.equal(name("Karbid Pro Black Italic", "FF Karbid"), "Karbid Pro Black Italic");
  assert.equal(name("Aktiv Grotesk Deva Italic", "Aktiv Grotesk Devanagari"), "Aktiv Grotesk Deva Italic");
  assert.equal(name("Marine Bold", "Mariné"), "Marine Bold");
  assert.equal(name("", "Runda"), "Runda");
});

test("int8 rows rank like the vectors they were scaled from", () => {
  const styles = ["A", "B"].map(name => ({ family_name: name, style_name: name, foundry: "", slug: name }));
  const hits = rankEmbeddings(Float32Array.from([1, .5]), Float32Array.from(Int8Array.from([127, 64, -20, 127])), styles);
  assert.deepEqual(hits.map(hit => hit.family_name), ["A", "B"]);
  assert.ok(hits[0]!.score > .999 && hits[0]!.score <= 1.0001);
});
