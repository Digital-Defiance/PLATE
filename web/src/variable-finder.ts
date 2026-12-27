/**
 * Standalone browser UI for exploring the 584-font Google Fonts OFL variable index.
 * Uses only ``variable-index.json`` and ``variable-vectors.f16.bin`` (zero Adobe data).
 */
import {
  formatVariationSettings,
  parseVariableSpace,
  rankVariableFonts,
  type VariableSpaceIndex,
  type VariableSpaceMeta,
} from "./variable-space.js";
import type { CatalogFamily } from "./substitution-faces.js";
import { parseVariationValues } from "./inline-axes.js";

const BASE_PATH = "./fonts/variable";

function resolveCatalogEntry(familyLower: string, catalog: CatalogFamily[]): CatalogFamily | null {
  const target = familyLower.toLowerCase();
  return catalog.find((c) => c.family.toLowerCase() === target) ?? null;
}

function closestVariantWeight(targetWght: number | undefined, entry: CatalogFamily): string {
  const weights = entry.variants
    .filter((v) => !v.endsWith("i"))
    .map((v) => Number(v))
    .filter((n) => Number.isFinite(n));
  if (!weights.length) return "400";
  const want = typeof targetWght === "number" && Number.isFinite(targetWght) ? targetWght : 400;
  let best = weights[0]!;
  for (const w of weights) {
    if (Math.abs(w - want) < Math.abs(best - want)) best = w;
  }
  return String(best);
}

function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  attrs: Record<string, string> = {},
  children: (Node | string)[] = [],
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  for (const child of children) node.append(child);
  return node;
}

function googleFontsHref(family: string, axes: { tag: string; min: number; max: number }[]): string {
  const enc = encodeURIComponent(family.replace(/\b\w/g, (c) => c.toUpperCase())).replace(/%20/g, "+");
  const wght = axes.find((a) => a.tag === "wght");
  const range = wght && wght.min < wght.max ? `:wght@${Math.round(wght.min)}..${Math.round(wght.max)}` : "";
  return `https://fonts.googleapis.com/css2?family=${enc}${range}&display=swap`;
}

function ensureStylesheet(family: string, axes: { tag: string; min: number; max: number }[]): void {
  const id = "vf-" + family.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  if (document.getElementById(id)) return;
  const link = el("link", { id, rel: "stylesheet", href: googleFontsHref(family, axes) });
  document.head.append(link);
}

async function init(): Promise<void> {
  const statusEl = document.getElementById("status")!;
  const searchEl = document.getElementById("search") as HTMLInputElement;
  const selectEl = document.getElementById("source") as HTMLSelectElement;
  const weightEl = document.getElementById("layout-weight") as HTMLInputElement;
  const weightValEl = document.getElementById("weight-val")!;
  const dedupEl = document.getElementById("dedup") as HTMLInputElement;
  const serifEl = document.getElementById("serif-gate") as HTMLInputElement;
  const sampleEl = document.getElementById("sample") as HTMLInputElement;
  const resultsEl = document.getElementById("results")!;

  let index: VariableSpaceIndex;
  let catalog: CatalogFamily[] = [];
  try {
    const [meta, cat] = await Promise.all([
      fetch(`${BASE_PATH}/variable-index.json`).then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<VariableSpaceMeta>;
      }),
      fetch("./fonts/google-catalog.json").then((r) =>
        r.ok ? (r.json() as Promise<CatalogFamily[]>) : ([] as CatalogFamily[]),
      ),
    ]);
    const bin = await fetch(`${BASE_PATH}/${meta.vectors_file}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.arrayBuffer();
    });
    index = parseVariableSpace(meta, bin);
    catalog = cat;
    statusEl.textContent = `Loaded ${meta.count} Google Fonts OFL variable fonts (${meta.dim} descriptors).`;
  } catch (err) {
    statusEl.textContent = `Could not load variable index from ${BASE_PATH}: ${String(err)}`;
    return;
  }

  const params = new URLSearchParams(location.search);
  const fromEditor = params.get("from") === "editor";
  const requestedFont = params.get("font")?.trim().toLowerCase() ?? "";
  const requestedVariations = params.get("variations")?.trim() ?? "";
  const requestedCategory = params.get("category")?.trim().toLowerCase() ?? "";

  const staticLink = document.querySelector<HTMLAnchorElement>('a[href^="./substitutions.html"]');
  const syncCrossLink = (): void => {
    if (!staticLink) return;
    const next = new URLSearchParams();
    const sel = index.meta.fonts[Number(selectEl.value)];
    const fontName = sel ? sel.family : requestedFont;
    if (fontName) next.set("font", fontName);
    if (fromEditor) next.set("from", "editor");
    staticLink.href = next.size ? `./substitutions.html?${next.toString()}` : "./substitutions.html";
  };

  const useFace = (family: string, weight: string, variations: string): void => {
    if (fromEditor && window.opener && !window.opener.closed) {
      window.opener.postMessage(
        { type: "plate:substitute", family, weight, style: "normal", variations },
        location.origin,
      );
      statusEl.textContent = `Sent ${family} (${variations || weight}) to the PLATE editor. You can return to its tab.`;
    } else {
      const q = new URLSearchParams({ substitute: family, weight, style: "normal" });
      if (variations) q.set("variations", variations);
      location.href = `./?${q.toString()}`;
    }
  };

  const populateSelect = (): void => {
    const q = searchEl.value.trim().toLowerCase();
    const prev = selectEl.value;
    selectEl.replaceChildren();
    index.meta.fonts.forEach((f, i) => {
      const catLower = f.category.toLowerCase();
      if (q === "serif") {
        if (catLower !== "serif") return;
      } else if (q && !f.family.toLowerCase().includes(q) && !catLower.includes(q)) {
        return;
      }
      const opt = el("option", { value: String(i) }, [`${f.family}${f.category ? ` (${f.category})` : ""}`]);
      selectEl.append(opt);
    });
    if (prev && Array.from(selectEl.options).some((o) => o.value === prev)) {
      selectEl.value = prev;
    }
  };

  const render = (): void => {
    const idxVal = Number(selectEl.value);
    if (!Number.isFinite(idxVal) || idxVal < 0 || idxVal >= index.meta.count) return;
    syncCrossLink();
    const lw = Number(weightEl.value);
    weightValEl.textContent = `${lw.toFixed(2)} layout / ${(1 - lw).toFixed(2)} style`;
    const query = index.vectors.slice(idxVal * index.meta.dim, (idxVal + 1) * index.meta.dim);
    const hits = rankVariableFonts(query, index, {
      top: 12,
      layoutWeight: lw,
      dedupLatin: dedupEl.checked,
      preferSerifCategory: serifEl.checked,
    });
    const text = sampleEl.value || "Handgloves 012345";
    resultsEl.replaceChildren();
    for (const h of hits) {
      const displayName = h.family.replace(/\b\w/g, (c) => c.toUpperCase());
      const catEntry = resolveCatalogEntry(h.family, catalog);
      ensureStylesheet(h.family, h.axes);
      const axisValues: Record<string, number> = requestedVariations
        ? parseVariationValues(requestedVariations, h.axes)
        : Object.fromEntries(h.axes.map((a) => [a.tag, a.default]));
      const preview = el("div", { class: "preview" }, [text]);
      preview.style.fontFamily = `"${displayName}", sans-serif`;
      const css = el("pre", {}, [formatVariationSettings(axisValues)]);
      const copyBtn = el("button", { type: "button", class: "copy-btn" }, ["Copy CSS"]);
      const useBtn = el("button", { type: "button", class: "use-btn" }, ["Use in PLATE"]);
      useBtn.disabled = !catEntry;
      useBtn.addEventListener("click", () => {
        if (!catEntry) return;
        const w = closestVariantWeight(axisValues.wght, catEntry);
        const varValue = Object.entries(axisValues)
          .map(([tag, val]) => `"${tag}" ${val.toFixed(1)}`)
          .join(", ");
        useFace(catEntry.family, w, varValue);
      });
      const applyAxes = (): void => {
        const parts = Object.entries(axisValues).map(([tag, val]) => `"${tag}" ${val.toFixed(1)}`);
        preview.style.fontVariationSettings = parts.join(", ");
        if (typeof axisValues.wght === "number") {
          preview.style.fontWeight = String(Math.round(axisValues.wght));
        }
        css.textContent = formatVariationSettings(axisValues);
      };
      applyAxes();
      copyBtn.addEventListener("click", () => {
        const textToCopy = css.textContent || "";
        const flash = (label: string): void => {
          copyBtn.textContent = label;
          window.setTimeout(() => {
            copyBtn.textContent = "Copy CSS";
          }, 1200);
        };
        if (navigator.clipboard?.writeText) {
          navigator.clipboard.writeText(textToCopy).then(
            () => flash("Copied"),
            () => {
              const sel = window.getSelection();
              const range = document.createRange();
              range.selectNodeContents(css);
              sel?.removeAllRanges();
              sel?.addRange(range);
              flash("Selected");
            },
          );
        } else {
          const sel = window.getSelection();
          const range = document.createRange();
          range.selectNodeContents(css);
          sel?.removeAllRanges();
          sel?.addRange(range);
          flash("Selected");
        }
      });

      const sliderBox = el("div", { class: "axis-sliders" });
      for (const a of h.axes.slice(0, 6)) {
        const initVal = axisValues[a.tag] ?? a.default;
        const valSpan = el("span", {}, [initVal.toFixed(0)]);
        const step = a.max - a.min <= 20 ? "0.5" : "1";
        const slider = el("input", {
          type: "range",
          min: String(a.min),
          max: String(a.max),
          step,
          value: String(initVal),
          "aria-label": `${displayName} ${a.tag}`,
        });
        slider.addEventListener("input", () => {
          const v = Number(slider.value);
          axisValues[a.tag] = v;
          valSpan.textContent = step === "1" ? v.toFixed(0) : v.toFixed(1);
          applyAxes();
        });
        sliderBox.append(
          el("label", {}, [
            el("span", { class: "range-head" }, [el("span", {}, [a.tag]), valSpan]),
            slider,
          ]),
        );
      }

      const axesLabel = h.axes.map((a) => `${a.tag} ${a.min}–${a.max}`).join(" · ");
      const card = el("article", { class: "card" }, [
        el("div", { class: "head" }, [
          el("strong", {}, [displayName]),
          el("span", { class: "badge" }, [h.category || "OFL"]),
          el("span", { class: "score" }, [
            `d=${h.distance.toFixed(3)} (L=${h.layoutDist.toFixed(2)}, S=${h.styleDist.toFixed(2)})`,
          ]),
        ]),
        el("div", { class: "axes" }, [axesLabel]),
        preview,
        sliderBox,
        el("div", { class: "css-row" }, [css, copyBtn, useBtn]),
      ]);
      applyAxes();
      resultsEl.append(card);
    }
  };

  searchEl.addEventListener("input", () => {
    populateSelect();
    render();
  });
  for (const node of [selectEl, weightEl, dedupEl, serifEl, sampleEl]) {
    node.addEventListener("input", render);
  }
  populateSelect();
  if (requestedFont) {
    const matchIdx = index.meta.fonts.findIndex((f) => f.family.toLowerCase() === requestedFont);
    if (matchIdx >= 0) {
      selectEl.value = String(matchIdx);
    } else {
      searchEl.value = requestedFont;
      populateSelect();
    }
  } else if (requestedCategory) {
    searchEl.value = requestedCategory;
    populateSelect();
  }
  render();
}

void init();
