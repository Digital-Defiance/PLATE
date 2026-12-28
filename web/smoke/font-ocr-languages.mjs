/** Compare English and the matching language on prepared Latin OCR crops. */
import fs from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { createWorker, PSM } from "tesseract.js";

const [input, output] = process.argv.slice(2);
if (!input || !output) throw new Error("Provide input and output JSONL paths.");
const codes = { ascii: "eng", punctuation: "eng", french: "fra", spanish: "spa",
  german: "deu", polish: "pol", turkish: "tur", vietnamese: "vie" };
const rows = (await fs.readFile(input, "utf8")).trim().split("\n").map(line => JSON.parse(line));
if (rows.some(row => !Object.hasOwn(codes, row.language))) throw new Error("Unknown sample language.");
const stream = await fs.open(output, "wx");
try {
  for (const code of ["eng", "fra", "spa", "deu", "pol", "tur", "vie"]) {
    const subset = rows.filter(row => code === "eng" || codes[row.language] === code);
    if (!subset.length) continue;
    const langPath = fileURLToPath(new URL(`../node_modules/@tesseract.js-data/${code}/4.0.0_best_int/`, import.meta.url));
    const worker = await createWorker(code, 1, { langPath, cacheMethod: "none" });
    try {
      await worker.setParameters({ tessedit_pageseg_mode: PSM.SINGLE_LINE });
      for (const { image, ...row } of subset) {
        const { data } = await worker.recognize(Buffer.from(image, "base64"));
        await stream.writeFile(JSON.stringify({ ...row, ocr_language: code,
          reading: data.text.trim().replace(/\s+/g, " "), confidence: data.confidence }) + "\n");
      }
    } finally { await worker.terminate(); }
  }
} finally { await stream.close(); }
