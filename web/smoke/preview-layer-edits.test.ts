import assert from "node:assert/strict";
import test from "node:test";
import { serializeCleanSvg } from "../src/preview.js";

interface FakeNode {
  tag: string;
  attrs: Map<string, string>;
  style: { transform: string };
  children: FakeNode[];
  removeAttribute(name: string): void;
  getAttribute(name: string): string | null;
  querySelectorAll(sel: string): FakeNode[];
  cloneNode(deep?: boolean): FakeNode;
  outerHTML: string;
}

function makeFakeSvg(attrs: Record<string, string>, children: FakeNode[] = [], transform = ""): FakeNode {
  const attrMap = new Map(Object.entries(attrs));
  const styleObj = { transform };
  const node: FakeNode = {
    tag: "svg",
    attrs: attrMap,
    style: styleObj,
    children,
    removeAttribute(name: string) {
      attrMap.delete(name);
    },
    getAttribute(name: string) {
      if (name === "style" && styleObj.transform) {
        return `transform: ${styleObj.transform};`;
      }
      return attrMap.get(name) ?? null;
    },
    querySelectorAll() {
      const out: FakeNode[] = [];
      const walk = (n: FakeNode) => {
        for (const c of n.children) {
          if (c.attrs.has("data-layer-highlight") || c.attrs.has("data-text-selected")) {
            out.push(c);
          }
          walk(c);
        }
      };
      walk(node);
      return out;
    },
    cloneNode() {
      const clonedKids = children.map((c) => c.cloneNode(true));
      return makeFakeSvg(Object.fromEntries(attrMap), clonedKids, styleObj.transform);
    },
    get outerHTML() {
      const stylePair = styleObj.transform ? ` style="transform: ${styleObj.transform};"` : "";
      const pairs = Array.from(attrMap.entries())
        .filter(([k]) => k !== "style")
        .map(([k, v]) => ` ${k}="${v}"`)
        .join("");
      const body = children.map((c) => c.outerHTML).join("");
      return `<${node.tag}${pairs}${stylePair}>${body}</${node.tag}>`;
    },
  };
  return node;
}

function makeFakeChild(tag: string, attrs: Record<string, string>): FakeNode {
  const n = makeFakeSvg(attrs);
  n.tag = tag;
  return n;
}

test("serializeCleanSvg strips transient highlight/selection attributes and preview zoom without mutating live DOM", () => {
  const child1 = makeFakeChild("path", {
    id: "p1",
    fill: "#ff0088",
    "data-layer-highlight": "true",
  });
  const child2 = makeFakeChild("circle", {
    id: "c1",
    display: "none",
    "data-text-selected": "true",
  });
  const liveRoot = makeFakeSvg(
    { viewBox: "0 0 100 100", style: "transform: scale(2);", "data-layer-highlight": "true" },
    [child1, child2],
    "scale(2)",
  );

  const clean = serializeCleanSvg(liveRoot as unknown as Element);

  assert.match(clean, /fill="#ff0088"/);
  assert.match(clean, /display="none"/);
  assert.ok(!clean.includes("data-layer-highlight"), "must strip data-layer-highlight");
  assert.ok(!clean.includes("data-text-selected"), "must strip data-text-selected");
  assert.ok(!clean.includes("scale(2)"), "must strip preview zoom transform");

  // Live DOM stays untouched so preview zoom and active highlight keep rendering.
  assert.equal(liveRoot.style.transform, "scale(2)");
  assert.equal(child1.attrs.get("data-layer-highlight"), "true");
  assert.equal(child2.attrs.get("data-text-selected"), "true");
});
