import { normalizeReadText } from "./lettering-unicode.js";
import type { OcrLanguage } from "./ocr-language.js";

export interface OcrReading { words: string; confidence: number }

/** Try a second preprocessing pass only when the first reading is uncertain. */
export function tryGrayscaleReading(reading: OcrReading): boolean {
  return !reading.words.trim() || reading.confidence < 85;
}

/** OCR confidence is heuristic. Require a useful margin before changing text. */
export function preferGrayscaleReading(first: OcrReading, gray: OcrReading): boolean {
  const baseline = first.words.trim() ? first.confidence : 0;
  return Boolean(gray.words.trim()) && Number.isFinite(gray.confidence) &&
    gray.confidence >= 65 && gray.confidence >= baseline + 5;
}

/** Assets are served by PLATE. The image is sent only to the browser worker. */
export async function readLine(canvas: HTMLCanvasElement, mode: "single" | "raw" = "single", language: OcrLanguage = "eng"): Promise<{ words: string; confidence: number }> {
  return (await readLines([canvas], mode, language))[0]!;
}

/** Reads several single-line images with one OCR worker. */
export async function readLines(canvases: HTMLCanvasElement[], mode: "single" | "raw" = "single", language: OcrLanguage = "eng"): Promise<{ words: string; confidence: number }[]> {
  const assets = new URL("./ocr/", import.meta.url);
  const moduleUrl = new URL("tesseract.esm.min.js", assets).href;
  const module: { default: typeof import("tesseract.js") } = await import(moduleUrl);
  const { createWorker, PSM } = module.default;
  let initializationFailed: (error: Error) => void = () => {};
  const failed = new Promise<never>((_, reject) => { initializationFailed = reject; });
  const starting = createWorker(language, 1, {
    workerPath: new URL("worker.min.js", assets).href,
    corePath: assets.href,
    langPath: assets.href,
    workerBlobURL: false,
    cacheMethod: "none",
    errorHandler: error => initializationFailed(new Error(String(error))),
  });
  let worker: Awaited<typeof starting>;
  try {
    worker = await Promise.race([starting, failed]);
  } catch (error) {
    void starting.then(instance => instance.terminate(), () => {});
    throw error;
  }
  try {
    await worker.setParameters({ tessedit_pageseg_mode: mode === "raw" ? PSM.RAW_LINE : PSM.SINGLE_LINE });
    const results: { words: string; confidence: number }[] = [];
    for (const canvas of canvases) {
      const { data } = await worker.recognize(canvas);
      const words = normalizeReadText(data.text, language);
      results.push({ words, confidence: data.confidence });
    }
    return results;
  } finally {
    await worker.terminate();
  }
}
