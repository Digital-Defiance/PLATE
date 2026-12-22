import * as ort from "onnxruntime-web/wasm";
import { queryWindows } from "./fontid-prep.js";

export { queryWindows };

interface Style { style_name: string; family_name: string; foundry: string; slug: string }
interface Index {
  input_h: number; input_w: number; dim: number; num_styles: number; styles: Style[];
}
export interface FontHit extends Style { score: number }

/** IEEE 754 binary16, as written by export_onnx.py. */
export function decodeHalf(bytes: ArrayBuffer): Float32Array {
  const raw = new DataView(bytes);
  const result = new Float32Array(bytes.byteLength / 2);
  for (let i = 0; i < result.length; i++) {
    const bits = raw.getUint16(i * 2, true), sign = bits & 0x8000 ? -1 : 1;
    const exponent = (bits >> 10) & 31, mantissa = bits & 1023;
    result[i] = sign * (exponent === 0 ? mantissa * 2 ** -24 :
      exponent === 31 ? (mantissa ? NaN : Infinity) : (1 + mantissa / 1024) * 2 ** (exponent - 15));
  }
  return result;
}

export function rankEmbeddings(query: Float32Array, vectors: Float32Array, styles: Style[],
  usableFamilies?: ReadonlySet<string>): FontHit[] {
  const dim = query.length;
  if (!dim || vectors.length !== dim * styles.length) throw new Error("Font index dimensions do not match.");
  const norm = Math.hypot(...query) || 1;
  const ranked = styles.map((style, i) => {
    let dot = 0, length = 0;
    for (let j = 0; j < dim; j++) {
      const v = vectors[i * dim + j]!;
      dot += v * query[j]!;
      length += v * v;
    }
    return { ...style, score: dot / (norm * (Math.sqrt(length) || 1)) };
  }).sort((a, b) => b.score - a.score);
  const seen = new Set<string>();
  const families = ranked.filter(hit => {
    const key = hit.slug || hit.family_name;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  const top = families.slice(0, 8);
  if (!usableFamilies) return top;
  // Preserve the closest names while also offering fonts the editor can load.
  const usable = families.filter(hit => usableFamilies.has(hit.family_name)).slice(0, 4);
  const included = new Set(top.map(hit => hit.slug || hit.family_name));
  return [...top, ...usable.filter(hit => !included.has(hit.slug || hit.family_name))];
}

let loaded: Promise<{ index: Index; vectors: Float32Array; session: ort.InferenceSession }> | undefined;
async function load() {
  const base = new URL("./fonts/fontid/", import.meta.url);
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = new URL("../runtime/", base).href;
  const [meta, bytes, session] = await Promise.all([
    fetch(new URL("index.json", base)).then(r => { if (!r.ok) throw new Error("Font index unavailable."); return r.json() as Promise<Index>; }),
    fetch(new URL("index.f16.bin", base)).then(r => { if (!r.ok) throw new Error("Font vectors unavailable."); return r.arrayBuffer(); }),
    ort.InferenceSession.create(new URL("embedder.onnx", base).href, { executionProviders: ["wasm"] }),
  ]);
  if (meta.styles.length !== meta.num_styles || bytes.byteLength !== meta.num_styles * meta.dim * 2) throw new Error("Invalid font index.");
  return { index: meta, vectors: decodeHalf(bytes), session };
}

export async function identify(source: HTMLCanvasElement, usableFamilies?: ReadonlySet<string>): Promise<FontHit[]> {
  loaded ??= load().catch(error => { loaded = undefined; throw error; });
  const { index, vectors, session } = await loaded;
  const windows = queryWindows(source, index.input_h, index.input_w);
  const mean = new Float32Array(index.dim);
  for (const window of windows) {
    const result = await session.run({ image: new ort.Tensor("float32", window, [1, 1, index.input_h, index.input_w]) });
    const embedding = result.embedding!.data as Float32Array;
    for (let i = 0; i < mean.length; i++) mean[i]! += embedding[i]!;
  }
  return rankEmbeddings(mean, vectors, index.styles, usableFamilies);
}
