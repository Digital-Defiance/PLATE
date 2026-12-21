/** Assets are served by PLATE. The image is sent only to the browser worker. */
export async function readLine(canvas: HTMLCanvasElement): Promise<{ words: string; confidence: number }> {
  return (await readLines([canvas]))[0]!;
}

/** Reads several single-line images with one OCR worker. */
export async function readLines(canvases: HTMLCanvasElement[]): Promise<{ words: string; confidence: number }[]> {
  const assets = new URL("./ocr/", import.meta.url);
  const moduleUrl = new URL("tesseract.esm.min.js", assets).href;
  const module: { default: typeof import("tesseract.js") } = await import(moduleUrl);
  const { createWorker, PSM } = module.default;
  let initializationFailed: (error: Error) => void = () => {};
  const failed = new Promise<never>((_, reject) => { initializationFailed = reject; });
  const starting = createWorker("eng", 1, {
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
    await worker.setParameters({ tessedit_pageseg_mode: PSM.SINGLE_LINE });
    const results: { words: string; confidence: number }[] = [];
    for (const canvas of canvases) {
      const { data } = await worker.recognize(canvas);
      // Stray marks at the ends (rules, ring fragments) come back as dashes and quotes.
      const words = data.text.trim().replace(/\s+/g, " ").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}.!?)]+$/gu, "");
      results.push({ words, confidence: data.confidence });
    }
    return results;
  } finally {
    await worker.terminate();
  }
}
