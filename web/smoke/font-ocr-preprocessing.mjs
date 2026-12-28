/** Read preprocessed local crops using the same English single-line model. */
import fs from "node:fs";
import readline from "node:readline";
import { fileURLToPath } from "node:url";
import { createWorker, PSM } from "tesseract.js";

const [input, output] = process.argv.slice(2);
if (!input || !output) throw new Error("Provide input and output JSONL paths.");
const langPath = fileURLToPath(new URL("../node_modules/@tesseract.js-data/eng/4.0.0_best_int/", import.meta.url));
const worker = await createWorker("eng", 1, { langPath, cacheMethod: "none" });
const stream = fs.createWriteStream(output, { flags: "wx" });
try {
  await worker.setParameters({ tessedit_pageseg_mode: PSM.SINGLE_LINE });
  const lines = readline.createInterface({ input: fs.createReadStream(input), crlfDelay: Infinity });
  for await (const line of lines) {
    if (!line) continue;
    const { image, ...row } = JSON.parse(line);
    const { data } = await worker.recognize(Buffer.from(image, "base64"));
    row.reading = data.text.trim().replace(/\s+/g, " ");
    row.confidence = data.confidence;
    if (!stream.write(JSON.stringify(row) + "\n")) await new Promise(resolve => stream.once("drain", resolve));
  }
} finally {
  await worker.terminate();
  await new Promise((resolve, reject) => stream.end(error => error ? reject(error) : resolve()));
}
