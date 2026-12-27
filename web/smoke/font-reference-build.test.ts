import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { copyFontReferences } from "../build-font-references.js";

test("reference build checks the encoder, index and shard lengths", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "plate-refs-"));
  const model = path.join(root, "model"), source = path.join(root, "source"), output = path.join(root, "output");
  const hash = (b: Buffer) => createHash("sha256").update(b).digest("hex");
  try {
    await Promise.all([model, source, output].map(p => fs.mkdir(p)));
    const index = Buffer.from(JSON.stringify({ dim: 2, styles: [{}] })), encoder = Buffer.from("encoder");
    await fs.writeFile(path.join(model, "index.json"), index);
    await fs.writeFile(path.join(model, "embedder.onnx"), encoder);
    const manifest = { version: 1, dim: 2, words_per_style: 2, index_sha256: hash(index),
      encoder_sha256: hash(encoder), groups: { greek: { file: "greek.f16.bin", style_indices: [0] } } };
    await fs.writeFile(path.join(source, "manifest.json"), JSON.stringify(manifest));
    await fs.writeFile(path.join(source, "greek.f16.bin"), Buffer.alloc(8));
    await copyFontReferences(source, model, output);
    assert.equal(JSON.parse(await fs.readFile(path.join(output, "references.json"), "utf8")).available, true);
    await fs.writeFile(path.join(model, "embedder.onnx"), "different");
    await assert.rejects(copyFontReferences(source, model, output), /do not match/);
    await fs.writeFile(path.join(model, "embedder.onnx"), encoder);
    await fs.writeFile(path.join(source, "greek.f16.bin"), Buffer.alloc(2));
    await assert.rejects(copyFontReferences(source, model, output), /vector length/);
  } finally {
    await fs.rm(root, { recursive: true, force: true });
  }
});
