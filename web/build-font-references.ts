import { createHash } from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import { referenceGroups, type ReferenceGroup } from "./src/fontid-scripts.js";

interface Manifest {
  version: number; dim: number; words_per_style: number;
  encoder_sha256: string; index_sha256: string;
  groups: Partial<Record<ReferenceGroup, { file: string; style_indices: number[] }>>;
}

const sha256 = (bytes: Buffer) => createHash("sha256").update(bytes).digest("hex");

/** Optional assets must match the exact encoder and index used by the browser. */
export async function copyFontReferences(source: string | undefined, model: string, output: string) {
  const availability = path.join(output, "references.json");
  if (!source) {
    await fs.writeFile(availability, JSON.stringify({ available: false }));
    return;
  }
  const manifest = JSON.parse(await fs.readFile(path.join(source, "manifest.json"), "utf8")) as Manifest;
  const indexBytes = await fs.readFile(path.join(model, "index.json"));
  const index = JSON.parse(indexBytes.toString("utf8")) as { dim: number; styles: unknown[] };
  const encoder = await fs.readFile(path.join(model, "embedder.onnx"));
  if (manifest.version !== 1 || manifest.dim !== index.dim || manifest.words_per_style !== 2 ||
      manifest.index_sha256 !== sha256(indexBytes) || manifest.encoder_sha256 !== sha256(encoder)) {
    throw new Error("Script references do not match the FontID encoder and index.");
  }
  const destination = path.join(output, "references");
  await fs.mkdir(destination, { recursive: true });
  const groups: Manifest["groups"] = {};
  for (const [name, entry] of Object.entries(manifest.groups)) {
    const group = name as ReferenceGroup;
    if (!referenceGroups.includes(group) || !entry || entry.file !== group + ".f16.bin" ||
        !entry.style_indices.length || new Set(entry.style_indices).size !== entry.style_indices.length ||
        entry.style_indices.some(i => !Number.isInteger(i) || i < 0 || i >= index.styles.length)) {
      throw new Error("Invalid script reference metadata.");
    }
    const bytes = await fs.readFile(path.join(source, entry.file));
    if (bytes.byteLength !== entry.style_indices.length * manifest.words_per_style * manifest.dim * 2) {
      throw new Error("Invalid script reference vector length.");
    }
    await fs.writeFile(path.join(destination, entry.file), bytes);
    groups[group] = entry;
  }
  for (const name of ["sources.json", "NOTICE.txt"]) {
    const present = await fs.access(path.join(source, name)).then(() => true, () => false);
    if (present) await fs.copyFile(path.join(source, name), path.join(destination, name));
  }
  await fs.writeFile(availability, JSON.stringify({ available: true, manifest: {
    version: manifest.version, dim: manifest.dim, words_per_style: manifest.words_per_style, groups,
  } }));
}
