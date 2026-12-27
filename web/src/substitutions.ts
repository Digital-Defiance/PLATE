import { substituteFace, type CatalogFamily, type SubstituteFace } from "./substitution-faces.js";

interface Choice {
  family: string; style: string; original_iou: number; rewrite_iou: number;
  cases: number; sample: string; rewrite: string;
}
interface Source { id: string; family: string; style: string; choices: Choice[] }
interface Index { version: string; rows: Source[] }

const el = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const source = el<HTMLSelectElement>("source");
const cards = el<HTMLElement>("cards");
const status = el<HTMLElement>("status");
const original = el<HTMLButtonElement>("original");
const rewrite = el<HTMLButtonElement>("rewrite");
let rows: Source[] = [];
let catalog: CatalogFamily[] = [];
let changed = false;

function useFace(face: SubstituteFace) {
  const params = new URLSearchParams(location.search);
  if (params.get("from") === "editor" && window.opener && !window.opener.closed) {
    window.opener.postMessage({ type: "plate:substitute", ...face }, location.origin);
    status.textContent = "Sent " + face.family + " to the PLATE editor. You can return to its tab.";
  } else {
    const query = new URLSearchParams({ substitute: face.family, weight: face.weight, style: face.style });
    location.href = "./?" + query.toString();
  }
}

function render() {
  const row = rows[Number(source.value)];
  cards.replaceChildren();
  if (!row) return;
  original.setAttribute("aria-pressed", String(!changed));
  rewrite.setAttribute("aria-pressed", String(changed));
  el<HTMLButtonElement>("prev").disabled = Number(source.value) <= 0;
  el<HTMLButtonElement>("next").disabled = Number(source.value) >= rows.length - 1;
  status.textContent = row.family + " · " + row.style + " — " + row.choices.length + " measured alternatives";
  const varLink = document.querySelector<HTMLAnchorElement>('a[href^="./variable-finder.html"]');
  if (varLink) {
    const next = new URLSearchParams();
    next.set("font", row.family);
    if (new URLSearchParams(location.search).get("from") === "editor") next.set("from", "editor");
    varLink.href = "./variable-finder.html?" + next.toString();
  }
  row.choices.forEach((choice, slot) => {
    const card = document.createElement("article");
    card.className = "card";
    const title = document.createElement("h2");
    title.textContent = choice.family + " · " + choice.style;
    const labels = document.createElement("div");
    labels.className = "labels";
    for (const label of ["Original", "Substitute"]) {
      const span = document.createElement("span"); span.textContent = label; labels.append(span);
    }
    const preview = document.createElement("div");
    preview.className = "preview";
    preview.style.backgroundImage = "url('./fonts/substitutions/previews/" + row.id + ".webp')";
    preview.style.backgroundPosition = "0 " + ((slot * 2 + Number(changed)) / 7 * 100) + "%";
    const sample = document.createElement("p");
    sample.className = "muted";
    sample.textContent = changed ? choice.rewrite : choice.sample;
    preview.setAttribute("role", "img");
    preview.setAttribute("aria-label", "Original and substitute comparison for " + sample.textContent);
    const scores = document.createElement("p");
    scores.className = "scores";
    scores.textContent =  "Original text IoU " + choice.original_iou.toFixed(2) +
       " · Changed text IoU " + choice.rewrite_iou.toFixed(2) + " · " + choice.cases + " cases";
    const button = document.createElement("button");
    button.type = "button"; button.className = "primary"; button.textContent = "Use in PLATE";
    const face = substituteFace(choice.family, choice.style, catalog);
    button.disabled = !face;
    button.addEventListener("click", () => { if (face) useFace(face); });
    card.append(title, labels, preview, sample, scores, button);
    cards.append(card);
  });
}

source.addEventListener("change", render);
el("prev").addEventListener("click", () => { source.value = String(Number(source.value) - 1); render(); });
el("next").addEventListener("click", () => { source.value = String(Number(source.value) + 1); render(); });
original.addEventListener("click", () => { changed = false; render(); });
rewrite.addEventListener("click", () => { changed = true; render(); });

async function init() {
  try {
    const [indexResponse, catalogResponse] = await Promise.all([
      fetch(new URL("./fonts/substitutions/index.json", import.meta.url)),
      fetch(new URL("./fonts/google-catalog.json", import.meta.url)),
    ]);
    if (!indexResponse.ok || !catalogResponse.ok) throw new Error("Benchmark unavailable");
    const index = await indexResponse.json() as Index;
    catalog = await catalogResponse.json() as CatalogFamily[];
    rows = index.rows;
    if (!rows.length) throw new Error("No benchmark entries");
    source.replaceChildren();
    rows.forEach((row, i) => {
      const option = document.createElement("option");
      option.value = String(i); option.textContent = row.family + " · " + row.style;
      source.append(option);
    });
    const font = new URLSearchParams(location.search).get("font");
    const match = rows.findIndex(row => row.family.toLowerCase() === font?.toLowerCase());
    source.value = String(match < 0 ? 0 : match);
    source.disabled = false;
    render();
    if (font && match < 0) status.textContent = "No measured alternatives for " + font + ". Showing " + rows[0]!.family + " instead.";
  } catch {
    status.textContent = "The font benchmark could not be loaded. Please reload the page.";
  }
}
void init();
