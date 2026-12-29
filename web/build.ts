/**
 * Static shell bundler for the PLATE web page (deploy build).
 *
 * The deploy workflow (`.github/workflows/deploy-web.yml`, task 15.1) runs this
 * via `npm run build` to produce the publishable static shell. It bundles the
 * two shell entry points with esbuild — the UI app (`src/client.ts`, task 6.1)
 * and the Pyodide Web Worker (`src/worker.ts`, task 3.1) — into `dist/`, copies
 * `index.html` beside them, and leaves room for the workflow to drop the built
 * PLATE wheel next to the worker so the worker's same-origin relative wheel URL
 * (`PLATE_WHEEL_URL` in `src/worker.ts`) resolves on GitHub Pages.
 *
 * This mirrors the spike runner's esbuild call (`spike/run.ts`) so the deployed
 * worker is bundled exactly as the measured spike worker was. esbuild and tsx
 * are pinned in `package.json`; Pyodide itself is loaded from the pinned CDN by
 * the worker and is NOT bundled or vendored here.
 */

import fs from "node:fs/promises";
import { createHash } from "node:crypto";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

import { buildBrowserBundles, injectMainBundle } from "./build-bundles.js";
import { engineRevision } from "./build-revision.js";
import { copyFontReferences } from "./build-font-references.js";
import { OCR_LANGUAGES } from "./src/ocr-language.js";

const WEB_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)));
const SRC_DIR = path.join(WEB_DIR, "src");
const OUT_DIR = path.join(WEB_DIR, "dist");

/** Shell entry points: the page module, the UI app, and the Pyodide Worker. */
const ENTRY_POINTS = {
  // The page's module entry point (index.html loads ./main.js): composes the
  // finished shell modules (PlateClient + intake + settings + preview +
  // download + warnings + errors + links) and wires the DOM end-to-end.
  main: path.join(SRC_DIR, "main.ts"),
  // Task 6.1: the main-thread UI app wrapper (PlateClient + protocol).
  client: path.join(SRC_DIR, "client.ts"),
  // Task 3.1: the Pyodide runtime worker that runs the unchanged engine.
  worker: path.join(SRC_DIR, "worker.ts"),
};

async function main(): Promise<void> {
  // Fail clearly if a shell entry point is missing rather than emitting a
  // half-built site (e.g. if run before task 6.1's client.ts lands).
  for (const [name, entry] of Object.entries(ENTRY_POINTS)) {
    try {
      await fs.access(entry);
    } catch {
      throw new Error(`missing shell entry point "${name}": ${path.relative(WEB_DIR, entry)}`);
    }
  }

  await fs.rm(OUT_DIR, { recursive: true, force: true });
  await fs.mkdir(OUT_DIR, { recursive: true });

  const revision = await engineRevision(path.resolve(WEB_DIR, ".."));
  const bundles = await buildBrowserBundles(SRC_DIR, OUT_DIR, revision);
  const fontsOut = path.join(OUT_DIR, "fonts");
  await fs.mkdir(fontsOut, { recursive: true });
  await fs.copyFile(path.join(WEB_DIR, "fonts", "google-catalog.json"), path.join(fontsOut, "google-catalog.json"));
  await fs.copyFile(path.join(WEB_DIR, "fonts", "google-coverage.json"), path.join(fontsOut, "google-coverage.json"));
  await fs.cp(path.join(WEB_DIR, "fonts", "substitutions"), path.join(fontsOut, "substitutions"), { recursive: true });
  await fs.copyFile(path.join(WEB_DIR, "substitutions.html"), path.join(OUT_DIR, "substitutions.html"));
  await build({ entryPoints: [path.join(SRC_DIR, "substitutions.ts")], outfile: path.join(OUT_DIR, "substitutions.js"),
    bundle: true, format: "esm", platform: "browser", target: "es2022", minify: true });
  await fs.cp(path.join(WEB_DIR, "fonts", "variable"), path.join(fontsOut, "variable"), { recursive: true });
  await fs.cp(path.join(WEB_DIR, "fonts", "static-ofl"), path.join(fontsOut, "static-ofl"), { recursive: true });
  await fs.copyFile(path.join(WEB_DIR, "variable-finder.html"), path.join(OUT_DIR, "variable-finder.html"));
  await build({ entryPoints: [path.join(SRC_DIR, "variable-finder.ts")], outfile: path.join(OUT_DIR, "variable-finder.js"),
    bundle: true, format: "esm", platform: "browser", target: "es2022", minify: true });
  await fs.copyFile(path.join(WEB_DIR, "identify-font.html"), path.join(OUT_DIR, "identify-font.html"));
  await build({ entryPoints: [path.join(SRC_DIR, "identify-font.ts")], outfile: path.join(OUT_DIR, "identify-font.js"),
    bundle: true, format: "esm", platform: "browser", target: "es2022", minify: true,
    external: ["./fontid.js", "./google-fonts.js"] });
  const fontIdSource = process.env.PLATE_FONTID_MODEL || path.join(WEB_DIR, "fonts", "fontid");
  const fontIdOut = path.join(fontsOut, "fontid");
  await fs.mkdir(fontIdOut, { recursive: true });
  // The index names its own vector format; exports without one are float16.
  const fontIdMeta = await fs.readFile(path.join(fontIdSource, "index.json"), "utf8").then(JSON.parse, () => ({})) as { vectors?: string };
  const fontIdFiles = ["embedder.onnx", "index.json", fontIdMeta.vectors === "int8" ? "index.i8.bin" : "index.f16.bin"];
  const hasModel = (await Promise.all(fontIdFiles.map(name =>
    fs.access(path.join(fontIdSource, name)).then(() => true, () => false)))).every(Boolean);
  await fs.writeFile(path.join(fontIdOut, "available.json"), JSON.stringify({ available: hasModel }));
  if (hasModel) {
    for (const name of fontIdFiles) await fs.copyFile(path.join(fontIdSource, name), path.join(fontIdOut, name));
  }
  const bundledReferences = path.join(fontIdSource, "references");
  const referenceSource = process.env.PLATE_FONTID_REFERENCES ??
    (await fs.access(path.join(bundledReferences, "manifest.json")).then(() => true, () => false)
      ? bundledReferences : undefined);
  if (referenceSource && !hasModel) throw new Error("Script references require a FontID model.");
  await copyFontReferences(referenceSource, fontIdSource, fontIdOut);
  // Calibration belongs to this exact model and index only.
  const calibration = JSON.parse(await fs.readFile(path.join(WEB_DIR, "fonts", "fontid-confidence.json"), "utf8")) as
    { sha256: Record<string, string> };
  const matchesCalibration = hasModel && (await Promise.all(fontIdFiles.map(async name => {
    const bytes = await fs.readFile(path.join(fontIdSource, name));
    return createHash("sha256").update(bytes).digest("hex") === calibration.sha256[name];
  }))).every(Boolean);
  await fs.writeFile(path.join(fontIdOut, "confidence.json"),
    JSON.stringify(matchesCalibration ? calibration : { available: false }));
  const runtimeOut = path.join(fontsOut, "runtime");
  await fs.mkdir(runtimeOut, { recursive: true });
  for (const name of ["ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"]) {
    await fs.copyFile(path.join(WEB_DIR, "node_modules", "onnxruntime-web", "dist", name), path.join(runtimeOut, name));
  }
  await build({
    entryPoints: [path.join(SRC_DIR, "fontid.ts")], outfile: path.join(OUT_DIR, "fontid.js"),
    bundle: true, format: "esm", platform: "browser", target: "es2022", minify: true,
  });
  await build({
    entryPoints: [path.join(SRC_DIR, "google-fonts.ts")], outfile: path.join(OUT_DIR, "google-fonts.js"),
    bundle: true, format: "esm", platform: "browser", target: "es2022", minify: true,
  });
  const html = await fs.readFile(path.join(WEB_DIR, "index.html"), "utf8");
  await fs.writeFile(path.join(OUT_DIR, "index.html"), injectMainBundle(html, bundles.mainFile));

  // Same-origin synthetic examples make the product usable before a visitor brings a file.
  await fs.mkdir(path.join(OUT_DIR, "examples"), { recursive: true });
  for (const name of ["badge.png", "shaded.png", "overlap.png", "noisy_badge.png"]) {
    await fs.copyFile(path.join(WEB_DIR, "..", "samples", name),
      path.join(OUT_DIR, "examples", name));
  }

  // OCR is loaded only when requested and served entirely from this origin.
  const modules = path.join(WEB_DIR, "node_modules");
  const ocr = path.join(OUT_DIR, "ocr");
  await fs.mkdir(ocr);
  const ocrAssets = {
    "tesseract.esm.min.js": "tesseract.js/dist/tesseract.esm.min.js",
    "worker.min.js": "tesseract.js/dist/worker.min.js",
    "tesseract-core-lstm.wasm.js": "tesseract.js-core/tesseract-core-lstm.wasm.js",
    "tesseract-core-simd-lstm.wasm.js": "tesseract.js-core/tesseract-core-simd-lstm.wasm.js",
    "eng.traineddata.gz": "@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz",
    "tesseract-LICENSE.txt": "tesseract.js/LICENSE.md",
    "tesseract-core-LICENSE.txt": "tesseract.js-core/LICENSE",
    "worker.min.js.LICENSE.txt": "tesseract.js/dist/worker.min.js.LICENSE.txt",
    "tessdata-README.txt": "@tesseract.js-data/eng/README.md",
    "tessdata-LICENSE.txt": "tesseract.js/LICENSE.md",
  };
  await Promise.all(Object.entries(ocrAssets).map(([name, source]) =>
    fs.copyFile(path.join(modules, source), path.join(ocr, name))));
  for (const language of Object.keys(OCR_LANGUAGES).filter(name => name !== "eng")) {
    const name = `${language}.traineddata.gz`;
    await fs.copyFile(path.join(modules, `@tesseract.js-data/${language}/4.0.0_best_int`, name), path.join(ocr, name));
  }

  // Ship the Pages custom-domain file so every artifact deploy re-asserts the
  // domain (this workflow publishes only the artifact; without CNAME in it a
  // deploy would drop the custom domain and revert to the github.io URL).
  await fs.copyFile(path.join(WEB_DIR, "CNAME"), path.join(OUT_DIR, "CNAME"));

  console.log(
    `[build] wrote shell bundle to ${path.relative(WEB_DIR, OUT_DIR)}/ ` +
      `(${bundles.mainFile}, ${bundles.clientFile}, ${bundles.workerFile}, index.html)`,
  );
}

main().catch((err: unknown) => {
  console.error(`[build] FAILED: ${err instanceof Error ? (err.stack ?? err.message) : String(err)}`);
  process.exitCode = 1;
});
