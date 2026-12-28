"""Compare small-text preprocessing against the shipped FontID model.

Run in a separate environment with numpy, OpenCV, Pillow, fontTools and
onnxruntime. The original low-resolution pixels are the control input.
"""
import argparse
import io
import json
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts.bench_fontid_robustness import (
    family_split, normalize, query_windows, render_word, select_fonts,
)

METHODS = ("baseline", "cubic", "sharpen", "binary")
SCALES = (.5, .25, .125)


def low_resolution(image, scale, encoding):
    size = (max(4, round(image.width * scale)), max(4, round(image.height * scale)))
    small = image.resize(size, Image.Resampling.LANCZOS)
    if encoding == "jpeg":
        buf = io.BytesIO()
        small.save(buf, "JPEG", quality=50)
        buf.seek(0)
        with Image.open(buf) as decoded:
            return np.asarray(decoded.convert("L")).copy()
    if encoding != "png":
        raise ValueError("Unknown encoding")
    return np.asarray(small).copy()


def prepare(gray, method):
    if gray.ndim != 2 or min(gray.shape) < 1:
        raise ValueError("Expected a grayscale image")
    if method == "baseline":
        return gray.copy()
    if method not in METHODS:
        raise ValueError("Unknown method")
    up = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    if method == "cubic":
        return up
    if method == "sharpen":
        return cv2.addWeighted(up, 1.8, cv2.GaussianBlur(up, (0, 0), .9), -.8, 0)
    _, binary = cv2.threshold(up, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary


def summarize(rows, seed=42, draws=2000):
    """Paired accuracy change from baseline, resampling whole source families."""
    if not rows:
        return {}
    families = sorted({r["family"] for r in rows})
    by_family = {f: {m: [] for m in METHODS} for f in families}
    for row in rows:
        by_family[row["family"]][row["method"]].append(int(row["correct"]))
    counts = np.array([[sum(by_family[f][m]) for m in METHODS] for f in families], dtype=float)
    n = np.array([len(by_family[f]["baseline"]) for f in families])
    if np.any(n == 0) or any(len(by_family[f][m]) != n[i]
                             for i, f in enumerate(families) for m in METHODS):
        raise ValueError("Methods must have paired queries for every family")
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(families), size=(draws, len(families)))
    boot = counts[indices].sum(axis=1) / n[indices].sum(axis=1)[:, None]
    accuracy = counts.sum(axis=0) / n.sum()
    top5 = {m: sum(r["top5"] for r in rows if r["method"] == m) / n.sum() for m in METHODS}
    return {m: {"top1": float(accuracy[i]), "top5": float(top5[m]), "delta_vs_baseline": float(accuracy[i] - accuracy[0]),
                "delta_95": [float(x) for x in np.percentile(boot[:, i] - boot[:, 0], [2.5, 97.5])]}
            for i, m in enumerate(METHODS)}


def run(index, fonts, count, seed):
    import onnxruntime as ort

    info = json.loads((index / "index.json").read_text())
    names = np.array([normalize(s["family_name"]) for s in info["styles"]])
    unique, family_ids = np.unique(names, return_inverse=True)
    vectors = np.fromfile(index / "index.f16.bin", np.float16).reshape(len(names), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    model = ort.InferenceSession(str(index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])
    selected = select_fonts(fonts, set(names), count, seed)
    if len(selected) < 4:
        raise ValueError("Need at least four catalog families")
    rows, start = [], time.perf_counter()
    for family, path in selected:
        for word in ("RESEARCH", "Design"):
            image = render_word(path, word)
            for scale in SCALES:
                for encoding in ("png", "jpeg"):
                    small = low_resolution(image, scale, encoding)
                    for method in METHODS:
                        gray = prepare(small, method)
                        windows = query_windows(gray, info["input_h"], info["input_w"])
                        batch = (np.stack(windows).astype(np.float32)[:, None] / 255 - .5) / .5
                        vector = model.run(["embedding"], {"image": batch})[0].mean(0)
                        vector /= max(float(np.linalg.norm(vector)), 1e-12)
                        scores = np.einsum("nd,d->n", vectors, vector)
                        if not np.isfinite(scores).all():
                            raise ValueError("Non-finite model scores")
                        # Maximum style score per family, matching the browser's family ranking.
                        best = np.full(len(unique), -np.inf, dtype=np.float32)
                        np.maximum.at(best, family_ids, scores)
                        order = np.argsort(-best, kind="stable")
                        rows.append({"family": family, "word": word, "scale": scale, "encoding": encoding,
                                     "method": method, "split": family_split(family, seed),
                                     "correct": bool(unique[order[0]] == family),
                                     "top5": bool(family in unique[order[:5]])})
    cal = [r for r in rows if r["split"] == "calibration"]
    test = [r for r in rows if r["split"] == "test"]
    if not cal or not test:
        raise ValueError("Need both calibration and test families")
    calibration = summarize(cal, seed)
    chosen = max(METHODS, key=lambda m: (calibration[m]["top1"], -METHODS.index(m)))
    return {"families": len(selected), "seed": seed, "chosen_on_calibration": chosen,
            "calibration": calibration, "test": summarize(test, seed),
            "test_by_scale": {str(scale): summarize([r for r in test if r["scale"] == scale], seed)
                              for scale in SCALES},
            "seconds": time.perf_counter() - start, "rows": rows,
            "scope": "Synthetic native low-resolution words; selection and test families are separate. "
                     "Model training may include these families. No OCR or real-logo accuracy measured."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--count", type=int, default=120)
    parser.add_argument("--seed", type=int, default=91)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.count < 4:
        parser.error("count must be at least four")
    result = run(args.index, args.fonts, args.count, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
