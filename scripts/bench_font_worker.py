"""Run optional FontID inference for bench_real_design.py in its Python environment."""
import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--fontid-root", type=Path, required=True)
    parser.add_argument("queries", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fontid_root))
    from fontid.synth import query_windows, to_tensor_array

    info = json.loads((args.index / "index.json").read_text())
    vectors = np.fromfile(args.index / "index.f16.bin", dtype=np.float16)
    vectors = vectors.reshape(info["num_styles"], info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    results = []
    for path in json.loads(args.queries.read_text()):
        gray = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise ValueError(f"Cannot read {path}")
        border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
        if np.median(border) < 128:
            gray = 255 - gray
        windows = query_windows(gray, info["input_h"], info["input_w"])
        embedding = session.run(["embedding"], {"image": to_tensor_array(windows)})[0].mean(0)
        embedding /= max(float(np.linalg.norm(embedding)), 1e-12)
        scores = np.einsum("nd,d->n", vectors, embedding)
        hits, seen, places = [], set(), {}
        for i in np.argsort(-scores):
            style = dict(info["styles"][int(i)])
            style.update(style.pop("match_family", {}))
            family = style["family_name"].casefold().strip()
            # A style in both the plain and Variable listings takes one place and names both.
            listings = [x for x in style.get("adobe_listings", [])
                        if not x.get("twin") or x["family_name"].casefold().strip() not in seen]
            twins = {x["family_name"].casefold().strip() for x in listings if x.get("twin")}
            if family in places:
                if not twins:
                    continue
                known = hits[places[family]].setdefault("adobe_listings", [])
                known.extend(x for x in listings if x["slug"] not in {k["slug"] for k in known})
            elif family not in seen and len(hits) < 5:
                places[family] = len(hits)
                if "adobe_listings" in style:
                    style["adobe_listings"] = listings
                hits.append({**style, "score": round(float(scores[i]), 4)})
            else:
                continue
            seen.update({family}, twins)
        results.append(hits)
    print(json.dumps(results))


if __name__ == "__main__":
    main()
