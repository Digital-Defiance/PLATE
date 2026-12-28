"""Measure the shipped FontID index on paired accented and ASCII font samples.

Requires Pillow, fontTools, numpy, OpenCV and onnxruntime. Uses local Google
Fonts files and reports family ranking across the full shipped style index.
"""
import argparse
import hashlib
import json
from pathlib import Path
import unicodedata

import numpy as np

from scripts.bench_fontid_robustness import font_info, normalize
from scripts.bench_google_latin_coverage import SAMPLES
from scripts.train_fontid_lowres_pilot import render, windows

LANGUAGES = ("french", "spanish", "german", "polish", "turkish", "vietnamese")


def ascii_control(text):
    text = text.translate(str.maketrans({"ß": "ss", "ł": "l", "Ł": "L", "ı": "i",
                                         "đ": "d", "Đ": "D", "œ": "oe", "Œ": "OE"}))
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


def select_faces(root, names, count, seed):
    needed = {ord(c) for lang in LANGUAGES for c in SAMPLES[lang] if not c.isspace()}
    dirs = sorted((p for part in ("ofl", "apache", "ufl") for p in (root / part).iterdir() if p.is_dir()),
                  key=lambda p: hashlib.sha256(f"{seed}:{p.name}".encode()).digest())
    selected, seen = [], set()
    for directory in dirs:
        files = sorted((p for p in directory.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                        and "italic" not in p.name.lower() and "oblique" not in p.name.lower()),
                       key=lambda p: ("regular" not in p.name.lower(), p.name))
        if not files:
            continue
        path = files[0]
        try:
            family, cmap = font_info(path)
        except (OSError, ValueError, KeyError):
            continue
        if family in names and family not in seen and needed <= cmap:
            selected.append((family, path))
            seen.add(family)
            if len(selected) == count:
                break
    return selected


def run(root, index_dir, count, seed):
    import onnxruntime as ort

    meta = json.loads((index_dir / "index.json").read_text())
    names, style_ids = np.unique([normalize(s["family_name"]) for s in meta["styles"]], return_inverse=True)
    lookup = {name: i for i, name in enumerate(names)}
    faces = select_faces(root, set(names), count, seed)
    if not faces:
        raise ValueError("No eligible catalog families.")
    vectors = np.fromfile(index_dir / "index.f16.bin", np.float16).reshape(len(style_ids), meta["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    model = ort.InferenceSession(str(index_dir / "embedder.onnx"), options, providers=["CPUExecutionProvider"])
    rows = []
    for family, path in faces:
        for lang in LANGUAGES:
            for condition, word in (("accented", SAMPLES[lang]), ("ascii_control", ascii_control(SAMPLES[lang]))):
                gray = render(path, word)
                batch = windows(gray).astype(np.float32) / 127.5 - 1
                embedding = model.run(["embedding"], {"image": batch})[0].mean(0)
                embedding /= max(float(np.linalg.norm(embedding)), 1e-12)
                scores = np.einsum("nd,d->n", vectors, embedding)
                best = np.full(len(names), -np.inf, dtype=np.float32)
                np.maximum.at(best, style_ids, scores)
                order = np.argsort(-best, kind="stable")
                rank = int(np.flatnonzero(order == lookup[family])[0]) + 1
                rows.append({"family": family, "language": lang, "condition": condition, "rank": rank})
    summary = {}
    for lang in LANGUAGES:
        for condition in ("accented", "ascii_control"):
            ranks = [r["rank"] for r in rows if r["language"] == lang and r["condition"] == condition]
            summary[f"{lang}/{condition}"] = {"queries": len(ranks), "top1": sum(r == 1 for r in ranks) / len(ranks),
                                              "top5": sum(r <= 5 for r in ranks) / len(ranks)}
    return {"scope": "Synthetic clean regular faces with full sample coverage. Family rank across the shipped index.",
            "catalog_families": len(names), "query_families": len(faces), "seed": seed, "summary": summary, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("index", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--families", type=int, default=20)
    parser.add_argument("--seed", type=int, default=714)
    args = parser.parse_args()
    if args.families < 1:
        parser.error("--families must be positive")
    args.output.write_text(json.dumps(run(args.checkout, args.index, args.families, args.seed), indent=2))
