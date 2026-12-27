import assert from "node:assert/strict";
import test from "node:test";
import { buildFontHintText, buildFontLinkTag, FONT_HINT_PREFIX, upsertFontHintComment } from "../src/font-hints.js";
import type { VariableFontEntry } from "../src/variable-space.js";

test("buildFontHintText returns empty for local/embedded fonts", () => {
  const google = new Set(["DM Sans"]);
  const vars = new Map<string, VariableFontEntry>();
  assert.equal(buildFontHintText([{ family: "Arial" }], google, vars), "");
  assert.equal(buildFontHintText([{ family: "DM Sans", embedded: true }], google, vars), "");
});

test("buildFontHintText emits deduplicated CSS2 URLs with variable ranges", () => {
  const google = new Set(["DM Sans", "Calistoga"]);
  const vars = new Map<string, VariableFontEntry>([
    ["dm sans", { family: "DM Sans", category: "Sans Serif", axes: [{ tag: "wght", min: 100, default: 400, max: 1000 }] }],
  ]);
  const text = buildFontHintText(
    [
      { family: "DM Sans", weight: "650", style: "normal" },
      { family: "DM Sans", weight: "400", style: "normal" }, // duplicate
      { family: "Calistoga", weight: "400", style: "normal" },
    ],
    google,
    vars,
  );
  assert.ok(text.includes(FONT_HINT_PREFIX));
  assert.ok(text.includes("DM+Sans:ital,wght@0,100..900"));
  assert.ok(text.includes("Calistoga:ital,wght@0,400"));
  assert.equal(text.split("DM Sans").length - 1, 1);

  const linkTag = buildFontLinkTag(
    [
      { family: "DM Sans", weight: "650", style: "normal" },
      { family: "Calistoga", weight: "400", style: "normal" },
      { family: "Arial", weight: "400", style: "normal" },
    ],
    google,
    vars,
  );
  assert.equal(
    linkTag,
    `<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=DM+Sans:ital,wght@0,100..900&family=Calistoga:ital,wght@0,400&display=swap">`,
  );
});

test("upsertFontHintComment replaces prior hint comment idempotently", () => {
  const comments: Array<{ nodeType: number; nodeValue: string; remove: () => void }> = [];
  const root = {
    childNodes: comments,
    prepend(node: { nodeType: number; nodeValue: string; remove: () => void }) {
      comments.unshift(node);
    },
  };
  const doc = {
    documentElement: root,
    createComment(val: string) {
      const node = {
        nodeType: 8,
        nodeValue: val,
        remove() {
          const i = comments.indexOf(node);
          if (i >= 0) comments.splice(i, 1);
        },
      };
      return node;
    },
  } as unknown as Document;

  upsertFontHintComment(doc, ` ${FONT_HINT_PREFIX} first -- test `);
  assert.equal(comments.length, 1);
  assert.ok(!comments[0]!.nodeValue.includes("--"));
  upsertFontHintComment(doc, ` ${FONT_HINT_PREFIX} second `);
  assert.equal(comments.length, 1);
  assert.ok(comments[0]!.nodeValue.includes("second"));
  upsertFontHintComment(doc, "");
  assert.equal(comments.length, 0);
});
