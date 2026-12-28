/**
 * Standalone browser UI for exploring the 584-font (2,728-preset) Google Fonts OFL
 * variable index + 1,561-family (6,410-cut) static OFL index.
 * Uses only public Google/OFL descriptor files (zero Adobe data).
 */
import {
  decodeQueryVector,
  formatVariationSettings,
  parseVariableSpace,
  rankVariableFonts,
  type VariableSpaceIndex,
  type VariableSpaceMeta,
} from "./variable-space.js";
import {
  loadBundledStaticOflIndex,
  rankStaticOflFonts,
  type StaticOflIndex,
} from "./static-ofl-space.js";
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

function googleStaticHref(family: string, weight: string, style: "normal" | "italic"): string {
  const enc = encodeURIComponent(family).replace(/%20/g, "+");
  const spec = style === "italic" ? `:ital,wght@1,${weight}` : `:wght@${weight}`;
  return `https://fonts.googleapis.com/css2?family=${enc}${spec}&display=swap`;
}

function ensureStylesheet(family: string, axes: { tag: string; min: number; max: number }[]): void {
  const id = "vf-" + family.toLowerCase().replace(/[^a-z0-9]+/g, "-");
  if (document.getElementById(id)) return;
  const link = el("link", { id, rel: "stylesheet", href: googleFontsHref(family, axes) });
  document.head.append(link);
}

function ensureStaticStylesheet(family: string, weight: string, style: "normal" | "italic"): void {
  const id = `sf-${family.toLowerCase().replace(/[^a-z0-9]+/g, "-")}-${weight}-${style}`;
  if (document.getElementById(id)) return;
  const link = el("link", { id, rel: "stylesheet", href: googleStaticHref(family, weight, style) });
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
  const staticSectionEl = document.getElementById("static-section");
  const staticResultsEl = document.getElementById("static-results");

  let index: VariableSpaceIndex;
  let staticIndex: StaticOflIndex | null = null;
  let catalog: CatalogFamily[] = [];
  try {
    const [meta, cat, sIdx] = await Promise.all([
      fetch(`${BASE_PATH}/variable-index.json`).then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json() as Promise<VariableSpaceMeta>;
      }),
      fetch("./fonts/google-catalog.json").then((r) =>
        r.ok ? (r.json() as Promise<CatalogFamily[]>) : ([] as CatalogFamily[]),
      ),
      loadBundledStaticOflIndex(location.href),
    ]);
    const bin = await fetch(`${BASE_PATH}/${meta.vectors_file}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.arrayBuffer();
    });
    index = parseVariableSpace(meta, bin);
    staticIndex = sIdx;
    catalog = cat;
    const presetInfo = meta.instances ? `${meta.instances.length.toLocaleString("en-US")} axis presets, ` : "";
    const staticInfo = staticIndex ? ` + ${staticIndex.meta.family_count.toLocaleString("en-US")} static OFL families` : "";
    statusEl.textContent = `Loaded ${meta.count} Google Fonts OFL variable fonts (${presetInfo}${meta.dim} descriptors)${staticInfo}.`;
  } catch (err) {
    statusEl.textContent = `Could not load variable index from ${BASE_PATH}: ${String(err)}`;
    return;
  }

  const params = new URLSearchParams(location.search);
  const fromEditor = params.get("from") === "editor";
  const rawRequestedFont = params.get("font")?.trim() ?? "";
  const requestedFont = rawRequestedFont.toLowerCase();
  const requestedVariations = params.get("variations")?.trim() ?? "";
  const requestedCategory = params.get("category")?.trim().toLowerCase() ?? "";
  const requestedSample = params.get("sample")?.trim() ?? "";
  const cropVec = params.get("vec") ? decodeQueryVector(params.get("vec")!, index.meta.dim) : null;

  if (requestedSample) {
    sampleEl.value = requestedSample;
  }

  const staticStyleIdx =
    requestedFont && staticIndex
      ? staticIndex.meta.styles.findIndex(([famId]) => staticIndex!.meta.families[famId]?.toLowerCase() === requestedFont)
      : -1;

  const staticLink = document.querySelector<HTMLAnchorElement>('a[href^="./substitutions.html"]');
  const syncCrossLink = (): void => {
    if (!staticLink) return;
    const next = new URLSearchParams();
    const rawVal = selectEl.value;
    let fontName = rawRequestedFont || requestedFont;
    if (/^\d+$/.test(rawVal)) {
      const sel = index.meta.fonts[Number(rawVal)];
      if (sel) fontName = sel.family;
    } else if (rawVal.startsWith("static:") && staticIndex) {
      const sRow = Number(rawVal.slice("static:".length));
      const famId = staticIndex.meta.styles[sRow]?.[0];
      if (famId !== undefined) fontName = staticIndex.meta.families[famId] ?? fontName;
    }
    if (fontName) next.set("font", fontName);
    if (fromEditor) next.set("from", "editor");
    if (sampleEl.value.trim()) next.set("sample", sampleEl.value.trim());
    const vecParam = params.get("vec")?.trim();
    if (vecParam) next.set("vec", vecParam);
    staticLink.href = next.size ? `./substitutions.html?${next.toString()}` : "./substitutions.html";
  };

  const useFace = (family: string, weight: string, style: "normal" | "italic", variations: string): void => {
    if (fromEditor && window.opener && !window.opener.closed) {
      window.opener.postMessage(
        { type: "plate:substitute", family, weight, style, variations },
        location.origin,
      );
      statusEl.textContent = `Sent ${family} (${variations || weight}) to the PLATE editor. You can return to its tab.`;
    } else {
      const q = new URLSearchParams({ substitute: family, weight, style });
      if (variations) q.set("variations", variations);
      location.href = `./?${q.toString()}`;
    }
  };

  const populateSelect = (): void => {
    const q = searchEl.value.trim().toLowerCase();
    const prev = selectEl.value;
    selectEl.replaceChildren();
    if (cropVec && !q) {
      const label = rawRequestedFont
        ? `Measured lettering (near ${rawRequestedFont})`
        : "Measured lettering from editor";
      selectEl.append(el("option", { value: "crop" }, [label]));
    }
    if (staticStyleIdx >= 0 && staticIndex && !q) {
      const [famId, wInt] = staticIndex.meta.styles[staticStyleIdx]!;
      selectEl.append(
        el("option", { value: `static:${staticStyleIdx}` }, [
          `${staticIndex.meta.families[famId]} ${wInt} (Static OFL)`,
        ]),
      );
    }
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

  const resolveQueryVector = (): Float32Array | null => {
    const val = selectEl.value;
    if (val === "crop" && cropVec) return cropVec;
    if (val.startsWith("static:") && staticIndex) {
      const sRow = Number(val.slice("static:".length));
      if (Number.isFinite(sRow) && sRow >= 0 && sRow < staticIndex.meta.count) {
        return staticIndex.vectors.slice(sRow * staticIndex.meta.dim, (sRow + 1) * staticIndex.meta.dim);
      }
    }
    const idxVal = Number(val);
    if (!Number.isFinite(idxVal) || idxVal < 0 || idxVal >= index.meta.count) return null;
    return index.vectors.slice(idxVal * index.meta.dim, (idxVal + 1) * index.meta.dim);
  };

  const render = (): void => {
    const query = resolveQueryVector();
    if (!query) return;
    syncCrossLink();
    const lw = Number(weightEl.value);
    weightValEl.textContent = `${lw.toFixed(2)} layout / ${(1 - lw).toFixed(2)} style`;
    const hits = rankVariableFonts(query, index, {
      top: 12,
      layoutWeight: lw,
      dedupLatin: dedupEl.checked,
      preferSerifCategory: serifEl.checked,
    });
    const text = sampleEl.value || "Handgloves 012345";
    resultsEl.replaceChildren();
    const shownFamilies = new Set<string>();
    for (const h of hits) {
      shownFamilies.add(h.family.toLowerCase());
      const displayName = h.family.replace(/\b\w/g, (c) => c.toUpperCase());
      const catEntry = resolveCatalogEntry(h.family, catalog);
      ensureStylesheet(h.family, h.axes);
      const axisValues: Record<string, number> = requestedVariations
        ? parseVariationValues(requestedVariations, h.axes)
        : Object.fromEntries(
            h.axes.map((a) => {
              const pv = h.presetAxes?.[a.tag];
              const v = typeof pv === "number" && Number.isFinite(pv)
                ? Math.max(a.min, Math.min(a.max, pv))
                : a.default;
              return [a.tag, v];
            }),
          );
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
        useFace(catEntry.family, w, "normal", varValue);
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

    if (staticIndex && staticSectionEl && staticResultsEl) {
      const staticHits = rankStaticOflFonts(query, staticIndex, {
        top: 14,
        layoutWeight: lw,
        preferSerifCategory: serifEl.checked,
      }).filter((s) => !shownFamilies.has(s.family.toLowerCase())).slice(0, 6);
      staticResultsEl.replaceChildren();
      staticSectionEl.hidden = staticHits.length === 0;
      for (const s of staticHits) {
        ensureStaticStylesheet(s.family, s.weight, s.style);
        const preview = el("div", { class: "preview" }, [text]);
        preview.style.fontFamily = `"${s.family}", sans-serif`;
        preview.style.fontWeight = s.weight;
        preview.style.fontStyle = s.style;
        const cssDecl = `font-family: "${s.family}", sans-serif; font-weight: ${s.weight};${s.style === "italic" ? " font-style: italic;" : ""}`;
        const css = el("pre", {}, [cssDecl]);
        const useBtn = el("button", { type: "button", class: "use-btn" }, ["Use in PLATE"]);
        useBtn.addEventListener("click", () => useFace(s.family, s.weight, s.style, ""));
        const sCard = el("article", { class: "static-card" }, [
          el("div", { class: "head" }, [
            el("strong", {}, [s.family]),
            el("span", { class: "badge" }, [`Static OFL · ${s.category || "Google"} · ${s.weight}${s.style === "italic" ? "i" : ""}`]),
            el("span", { class: "score" }, [
              `d=${s.distance.toFixed(3)} (L=${s.layoutDist.toFixed(2)}, S=${s.styleDist.toFixed(2)})`,
            ]),
          ]),
          preview,
          el("div", { class: "css-row" }, [css, useBtn]),
        ]);
        staticResultsEl.append(sCard);
      }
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
    } else if (cropVec) {
      selectEl.value = "crop";
      statusEl.textContent = `Matching free OFL variable & static substitutes to your measured lettering (near ${rawRequestedFont}).`;
    } else if (staticStyleIdx >= 0) {
      selectEl.value = `static:${staticStyleIdx}`;
    } else if (
      index.meta.fonts.some(
        (f) => f.family.toLowerCase().includes(requestedFont) || f.category.toLowerCase().includes(requestedFont),
      )
    ) {
      searchEl.value = requestedFont;
      populateSelect();
    } else {
      statusEl.textContent = `“${rawRequestedFont}” is commercial/not in OFL — browse free variable & static OFL matches below, or open from the PLATE editor to match by lettering shape.`;
    }
  } else if (cropVec) {
    selectEl.value = "crop";
  } else if (requestedCategory) {
    searchEl.value = requestedCategory;
    populateSelect();
  }
  render();
}

void init();
