import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  buildFontLookupIndex,
  buildGoogleFontsSnippet,
  fontDownloadLink,
  inferWeightAndStyle,
  parseGoogleCatalog,
  rankSubstitutesForStyle,
  resolveCatalogWeight,
  searchFontStyles,
  type FontIndexMeta,
} from "../src/font-lookup.js";

const WEB_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

test("parseGoogleCatalog handles both array entries and legacy { families } objects", () => {
  const arr = parseGoogleCatalog([
    { family: "Inter", variants: ["400", "700"], category: "Sans Serif" },
    { family: "Oxanium", variants: ["300", "400"], category: "Display" },
  ]);
  assert.equal(arr.families.has("Inter"), true);
  assert.equal(arr.byFamily.get("Oxanium")?.category, "Display");

  const obj = parseGoogleCatalog({ families: ["Roboto", "Lora"] });
  assert.equal(obj.families.has("Roboto"), true);
  assert.equal(obj.families.has("Lora"), true);
});

test("inferWeightAndStyle and resolveCatalogWeight map style labels to valid CSS weights", () => {
  assert.deepEqual(inferWeightAndStyle("Oxanium Light"), { weight: "300", italic: false });
  assert.deepEqual(inferWeightAndStyle("Sol Pro Black Italic"), { weight: "900", italic: true });
  assert.deepEqual(inferWeightAndStyle("Inter SemiBold"), { weight: "600", italic: false });
  assert.deepEqual(inferWeightAndStyle("Fira Code Regular"), { weight: "400", italic: false });

  assert.deepEqual(
    resolveCatalogWeight({ family: "Test", variants: ["400", "700", "400i"] }, "300", false),
    { weight: "400", italic: false },
  );
  assert.deepEqual(
    resolveCatalogWeight({ family: "Test", variants: ["400", "700", "400i"] }, "700", true),
    { weight: "400", italic: true },
  );
});

test("searchFontStyles and rankSubstitutesForStyle rank closest free Google substitutes on synthetic index", () => {
  const meta: FontIndexMeta = {
    dim: 3,
    styles: [
      { style_name: "Sol Pro Regular", family_name: "Sol", foundry: "Canada Type" },
      { style_name: "Sol Pro Bold", family_name: "Sol", foundry: "Canada Type" },
      { style_name: "Alpha Sans Light", family_name: "Alpha Sans" },
      { style_name: "Alpha Sans Regular", family_name: "Alpha Sans" },
      { style_name: "Beta Commercial", family_name: "Beta" },
    ],
  };
  const vecs = new Int8Array([
    100, 20, 0,   // Sol Pro Regular
    95, 30, 0,    // Sol Pro Bold (same family)
    99, 21, 0,    // Alpha Sans Light (free, closest)
    80, 60, 0,    // Alpha Sans Regular (free, same family as Light)
    100, 20, 1,   // Beta Commercial (commercial, closest overall)
  ]);
  const index = buildFontLookupIndex(meta, vecs, [
    { family: "Alpha Sans", variants: ["300", "400"], category: "Sans Serif" },
  ]);

  const found = searchFontStyles(index, "Sol Pro");
  assert.equal(found.length, 2);
  assert.equal(found[0]!.entry.style_name, "Sol Pro Bold");
  assert.equal(found[0]!.isFreeGoogle, false);

  const freeOnly = rankSubstitutesForStyle(index, 0, { freeOnly: true, dedupFamily: true });
  assert.equal(freeOnly.length, 1);
  assert.equal(freeOnly[0]!.familyName, "Alpha Sans");
  assert.equal(freeOnly[0]!.styleName, "Alpha Sans Light");
  assert.equal(freeOnly[0]!.weight, "300");

  const all = rankSubstitutesForStyle(index, 0, { freeOnly: false, dedupFamily: false });
  assert.equal(all[0]!.familyName, "Beta");
  assert.equal(all[1]!.familyName, "Alpha Sans");

  const snippet = buildGoogleFontsSnippet(freeOnly[0]!);
  assert.ok(snippet.includes("https://fonts.googleapis.com/css2?family=Alpha+Sans:wght@300&display=swap"));
  assert.ok(snippet.includes(`font-family: "Alpha Sans", sans-serif;`));

  assert.deepEqual(fontDownloadLink(freeOnly[0]!), {
    label: "Google Fonts ↗",
    url: "https://fonts.google.com/specimen/Alpha+Sans",
  });
  assert.deepEqual(
    fontDownloadLink({ familyName: "Sol", isFreeGoogle: false, source: "adobe", slug: "sol" }),
    { label: "Adobe Fonts ↗", url: "https://fonts.adobe.com/fonts/sol" },
  );
  assert.equal(fontDownloadLink({ familyName: "Unknown", isFreeGoogle: false }), null);
});

test("real FontID index resolves Sol Pro Regular to free Google Fonts (OFL) substitutes", () => {
  const indexPath = path.join(WEB_DIR, "fonts", "fontid", "index.json");
  const binPath = path.join(WEB_DIR, "fonts", "fontid", "index.i8.bin");
  const catPath = path.join(WEB_DIR, "fonts", "google-catalog.json");
  if (!fs.existsSync(indexPath) || !fs.existsSync(binPath)) return;

  const meta = JSON.parse(fs.readFileSync(indexPath, "utf8")) as FontIndexMeta;
  const bin = fs.readFileSync(binPath);
  const cat = JSON.parse(fs.readFileSync(catPath, "utf8")) as unknown;
  const index = buildFontLookupIndex(meta, bin, cat);

  const solHits = searchFontStyles(index, "Sol Pro Regular", { limit: 5 });
  assert.ok(solHits.length >= 1, "expected Sol Pro Regular in bundled FontID index");
  assert.equal(solHits[0]!.entry.style_name, "Sol Pro Regular");

  const subs = rankSubstitutesForStyle(index, solHits[0]!.index, { top: 10, freeOnly: true, dedupFamily: true });
  assert.equal(subs.length, 10);
  assert.ok(subs[0]!.similarity > 0.7, `expected strong free match for Sol Pro Regular, got ${subs[0]!.similarity}`);
  assert.ok(subs.every((s) => s.isFreeGoogle));
});
