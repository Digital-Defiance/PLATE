/** Run the same local English Tesseract model with two page segmentation modes. */
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { createWorker, PSM } from "tesseract.js";
import { fileURLToPath } from "node:url";

const [input, output] = process.argv.slice(2);
if (!input || !output) throw new Error("Provide input and output JSONL paths.");
const langPath = fileURLToPath(new URL("../node_modules/@tesseract.js-data/eng/4.0.0_best_int/", import.meta.url));
const worker = await createWorker("eng", 1, { langPath, cacheMethod: "none" });
const stream = fs.createWriteStream(output, { flags: "wx" });
try {
  const lines = readline.createInterface({ input: fs.createReadStream(input), crlfDelay: Infinity });
  for await (const line of lines) {
    if (!line) continue;
    const { image, ...row } = JSON.parse(line);
    const buffer = Buffer.from(image, "base64");
    for (const [name, mode] of [["single", PSM.SINGLE_LINE], ["raw", PSM.RAW_LINE]]) {
      await worker.setParameters({ tessedit_pageseg_mode: mode });
      const { data } = await worker.recognize(buffer);
      row[name] = { words: data.text.trim().replace(/\s+/g, " "), confidence: data.confidence };
    }
    if (!stream.write(JSON.stringify(row) + "\n")) await new Promise(resolve => stream.once("drain", resolve));
  }
} finally {
  await worker.terminate();
  await new Promise((resolve, reject) => stream.end(error => error ? reject(error) : resolve()));
}
