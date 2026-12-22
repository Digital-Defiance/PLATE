"""Append prepared FontID atlases using the existing browser embedder.

The previous index is preserved byte-for-byte as the prefix of the new index.
Run in the FontID environment with onnxruntime installed.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np


def normalized(value):
    return re.sub(r"[^a-z0-9]", "", (value or "").casefold())


def identities(row):
    style = normalized(row.get("style_name"))
    if not style:
        return set()
    return {(kind, value, style) for kind in ("slug", "family_name")
            if (value := normalized(row.get(kind)))}


def select_rows(previous_styles, rows):
    seen = set().union(*(identities(row) for row in previous_styles))
    selected, skipped = [], 0
    for row in rows:
        keys = identities(row)
        if row.get("glyph_ok") != "1" or not keys or seen.intersection(keys):
            skipped += 1
            continue
        seen.update(keys)
        selected.append(row)
    return selected, skipped


def extend(previous, data, output, fontid_root, renders=8, chunk=64):
    if output.exists():
        raise ValueError("Output directory must be new")
    sys.path.insert(0, str(fontid_root))
    from fontid.data import read_index, render_set
    import onnxruntime as ort

    info = json.loads((previous / "index.json").read_text())
    original = np.fromfile(previous / "index.f16.bin", dtype=np.float16)
    original = original.reshape(info["num_styles"], info["dim"])
    if len(info["styles"]) != len(original):
        raise ValueError("Previous index metadata and vectors disagree")
    rows, skipped = select_rows(info["styles"], read_index(data))

    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(previous / "embedder.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    vectors = [original]
    styles = list(info["styles"])
    for start in range(0, len(rows), chunk):
        part = rows[start:start + chunk]
        images = render_set(data / "atlas", [row["key"] for row in part], renders,
                            info["input_h"], info["input_w"], seed=303, light=True)
        embeddings = np.concatenate([
            session.run(["embedding"], {"image": images[i:i + 32]})[0]
            for i in range(0, len(images), 32)
        ])
        embeddings = embeddings.reshape(len(part), renders, info["dim"]).mean(1)
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        if not np.isfinite(embeddings).all() or (norms < 1e-8).any():
            raise ValueError("Invalid embedding")
        vectors.append((embeddings / norms).astype(np.float16))
        styles.extend({key: row.get(key, "") for key in
                       ("style_name", "family_name", "foundry", "slug")} for row in part)
        print(f"{start + len(part)}/{len(rows)} new styles embedded", flush=True)

    output.mkdir(parents=True)
    shutil.copy2(previous / "embedder.onnx", output / "embedder.onnx")
    np.concatenate(vectors).tofile(output / "index.f16.bin")
    info.update(num_styles=len(styles), styles=styles)
    (output / "index.json").write_text(json.dumps(info, ensure_ascii=False))
    return {"previous": len(original), "added": len(rows), "skipped": skipped,
            "total": len(styles)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fontid-root", type=Path, required=True)
    parser.add_argument("--renders", type=int, default=8)
    parser.add_argument("--chunk", type=int, default=64)
    args = parser.parse_args()
    if args.renders < 1 or args.chunk < 1:
        parser.error("--renders and --chunk must be positive")
    print(json.dumps(extend(args.previous, args.data, args.out, args.fontid_root,
                            args.renders, args.chunk), indent=2))


if __name__ == "__main__":
    main()
