"""Evaluate FontID on representative non Latin strings using local Google faces.

The full shipped index is the gallery. Reports family ranking and the number
of eligible source faces for each sample. Requires HarfBuzz and FreeType
Python bindings, fontTools, OpenCV, numpy and ONNX Runtime.
"""
import argparse
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from scripts.audit_font_character_coverage import SAMPLES, characters
from scripts.bench_fontid_robustness import font_info, normalize
from scripts.train_fontid_lowres_pilot import windows

GROUPS = ("typographic_punctuation", "greek", "cyrillic", "arabic", "hebrew",
          "devanagari", "japanese", "korean", "chinese", "currency_math", "symbols")


def run(root, index_dir, limit, seed):
    import onnxruntime as ort

    meta = json.loads((index_dir / "index.json").read_text())
    names, ids = np.unique([normalize(s["family_name"]) for s in meta["styles"]], return_inverse=True)
    lookup = {name: i for i, name in enumerate(names)}
    vectors = np.fromfile(index_dir / "index.f16.bin", np.float16).reshape(len(ids), meta["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    directories = sorted((p for part in ("ofl", "apache", "ufl") for p in (root / part).iterdir() if p.is_dir()),
                         key=lambda p: hashlib.sha256(f"{seed}:{p.name}".encode()).digest())
    selected = {group: [] for group in GROUPS}
    eligible = {group: set() for group in GROUPS}
    for directory in directories:
        files = sorted((p for p in directory.iterdir() if p.suffix.lower() in (".ttf", ".otf")
                        and "italic" not in p.name.lower() and "oblique" not in p.name.lower()),
                       key=lambda p: ("regular" not in p.name.lower(), p.name))
        if not files:
            continue
        try:
            family, cmap = font_info(files[0])
        except (OSError, ValueError, KeyError):
            continue
        if family not in lookup:
            continue
        for group in GROUPS:
            if characters(SAMPLES[group]) <= cmap and family not in eligible[group]:
                eligible[group].add(family)
                if len(selected[group]) < limit:
                    selected[group].append((family, files[0]))
    # Isolate native font rendering from the inference process.
    rendered, render_failures = [], []
    for group, faces in selected.items():
        for family, path in faces:
            try:
                result = subprocess.run([sys.executable, "-m", "scripts.render_shaped_text", str(path), SAMPLES[group]],
                                        capture_output=True, timeout=20, check=True)
                rendered.append((group, family, np.load(io.BytesIO(result.stdout), allow_pickle=False)))
            except (subprocess.SubprocessError, OSError, ValueError):
                render_failures.append({"group": group, "family": family})
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    model = ort.InferenceSession(str(index_dir / "embedder.onnx"), options, providers=["CPUExecutionProvider"])
    rows = []
    for group, family, gray in rendered:
        batch = windows(gray).astype(np.float32) / 127.5 - 1
        embedding = model.run(["embedding"], {"image": batch})[0].mean(0)
        embedding /= max(float(np.linalg.norm(embedding)), 1e-12)
        scores = np.einsum("nd,d->n", vectors, embedding)
        best = np.full(len(names), -np.inf, dtype=np.float32)
        np.maximum.at(best, ids, scores)
        order = np.argsort(-best, kind="stable")
        rank = int(np.flatnonzero(order == lookup[family])[0]) + 1
        rows.append({"group": group, "family": family, "rank": rank})
    summary = {}
    for group in GROUPS:
        ranks = [r["rank"] for r in rows if r["group"] == group]
        summary[group] = {"eligible_families": len(eligible[group]), "queries": len(ranks),
                          "top1": sum(r == 1 for r in ranks) / len(ranks) if ranks else None,
                          "top5": sum(r <= 5 for r in ranks) / len(ranks) if ranks else None}
    return {"catalog_families": len(names), "seed": seed, "shaper": "HarfBuzz + FreeType",
            "scope": "Clean synthetic samples from one face per family. Training overlap is possible. "
                     "Cmap coverage alone cannot establish correct shaping.", "render_failures": render_failures,
            "summary": summary, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("index", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--families", type=int, default=8)
    parser.add_argument("--seed", type=int, default=714)
    args = parser.parse_args()
    if args.families < 1:
        parser.error("--families must be positive")
    args.output.write_text(json.dumps(run(args.checkout, args.index, args.families, args.seed), indent=2))
