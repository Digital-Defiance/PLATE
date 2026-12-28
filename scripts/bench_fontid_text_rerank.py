"""Test text-conditioned template reranking on native small lettering.

Uses a restricted, font-file-backed gallery. This is a synthetic diagnostic,
not a full-catalog or OCR benchmark. Requires ONNX Runtime in a separate env.
"""
import argparse
import io
import json
from pathlib import Path
import time

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts.bench_fontid_robustness import family_split, font_info, select_fonts
from scripts.evaluate_fontid_independent import GALLERY_WORDS, git_blob_sha
from scripts.train_fontid_lowres_pilot import render, windows

WORDS = ("Harbor", "Ledger")
HEIGHTS = (8, 12, 18)
ENCODINGS = ("png", "jpeg")
CANONICAL = (192, 32)


def ink_bounds(gray):
    if gray.ndim != 2 or min(gray.shape) < 2:
        return None
    ys, xs = np.where(gray < 210)
    if not len(xs):
        return None
    return gray[ys.min():ys.max()+1, xs.min():xs.max()+1]


def canonical(gray):
    crop = ink_bounds(gray)
    if crop is None:
        return None
    h, w = crop.shape
    ink = (255 - crop).astype(np.float32) / 255
    image = cv2.resize(ink, CANONICAL, interpolation=cv2.INTER_AREA if w >= 192 else cv2.INTER_LINEAR)
    image -= image.mean()
    norm = float(np.linalg.norm(image))
    if norm < 1e-8:
        return None
    return image / norm, w / h


def native_word(path, word, height, encoding, template=False):
    reference = render(path, word)
    crop = ink_bounds(reference)
    if crop is None:
        raise ValueError("Empty font rendering")
    size = max(4, round(height * 72 / crop.shape[0]))
    if template:
        # Supersampling models antialiasing without copying the query rasterizer.
        high = render(path, word, size=size * 4)
        gray = cv2.resize(high, (max(2, round(high.shape[1] / 4)),
                                 max(2, round(high.shape[0] / 4))), interpolation=cv2.INTER_AREA)
    else:
        gray = render(path, word, size=size)
    if encoding == "jpeg":
        buf = io.BytesIO()
        Image.fromarray(gray).save(buf, "JPEG", quality=55 if template else 45)
        buf.seek(0)
        with Image.open(buf) as decoded:
            gray = np.asarray(decoded.convert("L")).copy()
    elif encoding != "png":
        raise ValueError("Unknown encoding")
    return gray


def similarity(query, candidate):
    if query is None or candidate is None:
        return -float("inf")
    a, ar = query
    b, br = candidate
    # Small shifts compensate for threshold and hinting differences.
    best = -float("inf")
    for dy in (-1, 0, 1):
        for dx in (-2, 0, 2):
            shifted = np.roll(b, (dy, dx), axis=(0, 1))
            best = max(best, float(np.sum(a * shifted)))
    return best - .15 * abs(np.log(ar / br))


def rerank(order, query, templates):
    scores = [similarity(query, templates[int(i)]) for i in order]
    return [int(order[i]) for i in sorted(range(len(order)), key=lambda i: (-scores[i], i))]


def load_families(args):
    manifest = json.loads(args.manifest.read_text())["families"]
    fresh = []
    for entry in manifest:
        path = args.font_root / entry["upstream_path"]
        if git_blob_sha(path) != entry["font_blob_sha"]:
            raise ValueError(f"Font hash mismatch: {entry['upstream_path']}")
        fresh.append((entry["family"], path))
    info = json.loads((args.index / "index.json").read_text())
    from scripts.bench_fontid_robustness import normalize
    names = {normalize(s["family_name"]) for s in info["styles"]}
    pool = select_fonts(args.font_root.parent, names, args.distractors * 4, args.seed)
    needed = set(map(ord, "".join(WORDS + GALLERY_WORDS)))
    fresh = [(n, p) for n, p in fresh if needed <= font_info(p)[1]]
    used = {n for n, _ in fresh}
    extra = [(n, p) for n, p in pool if n not in used and needed <= font_info(p)[1]][:args.distractors]
    if len(fresh) < 4 or len(extra) < 4:
        raise ValueError("Insufficient usable font families")
    return fresh, fresh + extra


def summarize(rows, seed=42, draws=2000):
    families = sorted({r["family"] for r in rows})
    if not families:
        return {}
    counts = np.array([[sum(r[k] for r in rows if r["family"] == f)
                        for k in ("baseline_top1", "baseline_top5", "shortlist", "rerank_top1", "rerank_top5")]
                       for f in families], dtype=float)
    n = np.array([sum(r["family"] == f for r in rows) for f in families])
    rng = np.random.default_rng(seed)
    sample = rng.integers(0, len(families), (draws, len(families)))
    boot = counts[sample].sum(1) / n[sample].sum(1)[:, None]
    means = counts.sum(0) / n.sum()
    keys = ("baseline_top1", "baseline_top5", "shortlist", "rerank_top1", "rerank_top5")
    return {**dict(zip(keys, map(float, means))), "queries": int(n.sum()),
            "delta_top1": float(means[3] - means[0]),
            "delta_95": [float(x) for x in np.percentile(boot[:, 3] - boot[:, 0], [2.5, 97.5])]}


def run(args):
    import onnxruntime as ort

    fresh, gallery = load_families(args)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    model = ort.InferenceSession(str(args.index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])

    def embed(gray):
        batch = windows(gray).astype(np.float32) / 127.5 - 1
        v = model.run(["embedding"], {"image": batch})[0].mean(0)
        return v / max(float(np.linalg.norm(v)), 1e-12)

    vectors = []
    for _, path in gallery:
        v = np.stack([embed(render(path, word)) for word in GALLERY_WORDS]).mean(0)
        vectors.append(v / max(float(np.linalg.norm(v)), 1e-12))
    vectors = np.stack(vectors)
    names = [n for n, _ in gallery]
    templates = {(word, h, enc): [canonical(native_word(p, word, h, enc, True)) for _, p in gallery]
                 for word in WORDS for h in HEIGHTS for enc in ENCODINGS}
    rows = []
    for family, path in fresh:
        for word in WORDS:
            for height in HEIGHTS:
                for encoding in ENCODINGS:
                    gray = native_word(path, word, height, encoding)
                    scores = np.einsum("nd,d->n", vectors, embed(gray))
                    order = np.argsort(-scores, kind="stable")
                    short = order[:min(args.shortlist, len(order))]
                    ranked = rerank(short, canonical(gray), templates[(word, height, encoding)])
                    rank = int(np.flatnonzero(order == names.index(family))[0]) + 1
                    new_rank = ranked.index(names.index(family)) + 1 if names.index(family) in ranked else 10**9
                    rows.append({"family": family, "word": word, "height": height, "encoding": encoding,
                                 "split": family_split(family, args.seed), "baseline_top1": rank == 1,
                                 "baseline_top5": rank <= 5, "shortlist": rank <= args.shortlist,
                                 "rerank_top1": new_rank == 1, "rerank_top5": new_rank <= 5})
    test = [r for r in rows if r["split"] == "test"]
    return {"scope": "Exploratory synthetic native-size words; known transcription and true font file available. "
                     "Restricted gallery, reused independent-evaluation families. No OCR or real-logo accuracy.",
            "gallery_families": len(gallery), "query_families": len(fresh), "shortlist_size": args.shortlist,
            "test": summarize(test, args.seed), "test_by_height": {
                str(h): summarize([r for r in test if r["height"] == h], args.seed) for h in HEIGHTS},
            "test_by_encoding": {e: summarize([r for r in test if r["encoding"] == e], args.seed) for e in ENCODINGS},
            "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("index", "font-root", "manifest", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--distractors", type=int, default=120)
    parser.add_argument("--shortlist", type=int, default=20)
    parser.add_argument("--seed", type=int, default=714)
    args = parser.parse_args()
    if args.shortlist < 5 or args.distractors < 4:
        parser.error("Need at least five shortlist entries and four distractors")
    start = time.perf_counter()
    result = run(args)
    result["seconds"] = time.perf_counter() - start
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))
