"""Measure word-template reranking with OCR errors and missing font families.

Uses synthetic native-size words with known family labels. The full shipped
catalog is augmented with original-encoder prototypes for the query families.
Run in the separate FontID environment. No source images are uploaded.
"""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import time

import numpy as np

from scripts.bench_fontid_robustness import (
    bootstrap_metrics, family_split, metrics, normalize, select_fonts,
)
from scripts.bench_fontid_real_wordmarks import rerank_slots
from scripts.bench_fontid_text_rerank import (
    ENCODINGS, HEIGHTS, WORDS, canonical, native_word, similarity,
)
from scripts.evaluate_fontid_independent import GALLERY_WORDS, git_blob_sha
from scripts.train_fontid_lowres_pilot import render, windows

TRANSCRIPTIONS = {"Harbor": ("Harb0r", "Harbr"), "Ledger": ("Ledqer", "Leder")}
TEXT_MODES = ("correct", "substitution", "deletion")
ABSTAIN = -1e6


def transcriptions(word):
    a, b = TRANSCRIPTIONS[word]
    return dict(zip(TEXT_MODES, (word, a, b)))


def ranked_result(order, scores, target):
    ranked = rerank_slots(order, scores)
    winner = ranked[0]
    if winner not in scores or len(scores) < 2:
        score = margin = ABSTAIN
    else:
        score = scores[winner]
        margin = score - max(s for n, s in scores.items() if n != winner)
    rank = ranked.index(target) + 1 if target in ranked else None
    return {"correct": winner == target, "rank": rank, "score": score, "margin": margin}


def threshold_for(rows, signal, max_far):
    """Maximize correct accepted known queries subject to calibration FAR."""
    known = [r for r in rows if r["catalog_present"]]
    unknown = [r for r in rows if not r["catalog_present"]]
    if not known or not unknown:
        raise ValueError("Need known and missing-family calibration examples")
    values = sorted({r[signal] for r in rows if r[signal] > ABSTAIN})
    if not values:
        return 1e6
    feasible = []
    for t in values + [values[-1] + 1]:
        far = sum(r[signal] >= t for r in unknown) / len(unknown)
        if far <= max_far:
            good = sum(r[signal] >= t and r["correct"] for r in known)
            bad = sum(r[signal] >= t and not r["correct"] for r in known)
            feasible.append((good, -bad, -t, t))
    return max(feasible)[-1]


def summarize(rows, seed, max_far):
    cal = [r for r in rows if r["split"] == "calibration"]
    test = [r for r in rows if r["split"] == "test"]
    result = {}
    for label, modes in (("clean_calibration", {"correct"}), ("mixed_calibration", set(TEXT_MODES))):
        calibration = [r for r in cal if r["text_mode"] in modes]
        result[label] = {}
        for signal in ("score", "margin"):
            t = threshold_for(calibration, signal, max_far)
            result[label][signal] = {
                "threshold": t, "calibration": metrics(calibration, t, signal),
                "test": metrics(test, t, signal),
                "test_by_text_mode": {m: metrics([r for r in test if r["text_mode"] == m], t, signal)
                                      for m in TEXT_MODES},
                "test_family_bootstrap_95": bootstrap_metrics(test, t, signal, seed),
            }
    return result


def run(args):
    import onnxruntime as ort

    manifest = json.loads(args.manifest.read_text())["families"]
    fresh = []
    for entry in manifest:
        path = args.font_root / entry["upstream_path"]
        if git_blob_sha(path) != entry["font_blob_sha"]:
            raise ValueError("Font hash mismatch: " + entry["upstream_path"])
        fresh.append((entry["family"], path))
    info = json.loads((args.index / "index.json").read_text())
    styles = [normalize(s["family_name"]) for s in info["styles"]]
    names, ids = np.unique(styles + [n for n, _ in fresh], return_inverse=True)
    if len(names) != len(set(styles)) + len(fresh):
        raise ValueError("Query families must be absent from the shipped index")
    base = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(styles), info["dim"]).astype(np.float32)
    base /= np.maximum(np.linalg.norm(base, axis=1, keepdims=True), 1e-12)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), options, providers=["CPUExecutionProvider"])

    def embed(gray):
        batch = windows(gray).astype(np.float32) / 127.5 - 1
        v = session.run(["embedding"], {"image": batch})[0].mean(0)
        return v / max(float(np.linalg.norm(v)), 1e-12)

    extra = []
    for _, path in fresh:
        v = np.stack([embed(render(path, word)) for word in GALLERY_WORDS]).mean(0)
        extra.append(v / max(float(np.linalg.norm(v)), 1e-12))
    vectors = np.concatenate((base, np.stack(extra)))
    lookup = {str(n): i for i, n in enumerate(names)}
    local = {lookup[n]: p for n, p in select_fonts(args.font_root.parent, set(styles), len(set(styles)), args.seed)}
    local.update({lookup[n]: p for n, p in fresh})

    @lru_cache(maxsize=4096)
    def template(path, text, height, encoding):
        try:
            return canonical(native_word(path, text, height, encoding, template=True))
        except (OSError, ValueError):
            return None

    rows = []
    for family, path in fresh:
        target = lookup[family]
        for word in WORDS:
            for height in HEIGHTS:
                for encoding in ENCODINGS:
                    gray = native_word(path, word, height, encoding)
                    query = canonical(gray)
                    scores = np.einsum("nd,d->n", vectors, embed(gray))
                    if not np.isfinite(scores).all():
                        raise ValueError("Non-finite similarities")
                    best = np.full(len(names), -np.inf, dtype=np.float32)
                    np.maximum.at(best, ids, scores)
                    order = list(map(int, np.argsort(-best, kind="stable")))
                    for mode, text in transcriptions(word).items():
                        # The missing-family case removes every style of the target.
                        for present in (True, False):
                            short = (order if present else [i for i in order if i != target])[:args.shortlist]
                            fits = {}
                            for i in short:
                                if i in local:
                                    score = similarity(query, template(local[i], text, height, encoding))
                                    if np.isfinite(score):
                                        fits[i] = score
                            result = ranked_result(short, fits, target)
                            rows.append({"family": family, "word": word, "height": height, "encoding": encoding,
                                         "text_mode": mode, "catalog_present": present,
                                         "split": family_split(family, args.seed),
                                         "baseline_correct": present and short[0] == target, **result})
    known = [r for r in rows if r["split"] == "test" and r["catalog_present"]]
    accuracy = {m: {"queries": len(part), "baseline_top1": sum(r["baseline_correct"] for r in part) / len(part),
                    "rerank_top1": sum(r["correct"] for r in part) / len(part),
                    "rerank_top5": sum(r["rank"] is not None and r["rank"] <= 5 for r in part) / len(part)}
                for m in TEXT_MODES if (part := [r for r in known if r["text_mode"] == m])}
    return {"scope": "Synthetic native-size words with deterministic single-character OCR errors. "
                     "Missing families are simulated by removing the true family. "
                     "The source families and gallery were used in earlier exploratory evaluations.",
            "families": len(fresh), "shortlist": args.shortlist, "seed": args.seed,
            "max_calibration_false_accept": args.max_false_accept, "test_accuracy": accuracy,
            "confidence": summarize(rows, args.seed, args.max_false_accept), "rows": rows}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("index", "font-root", "manifest", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--shortlist", type=int, default=20)
    p.add_argument("--seed", type=int, default=714)
    p.add_argument("--max-false-accept", type=float, default=.05)
    a = p.parse_args()
    if a.shortlist < 2 or not 0 <= a.max_false_accept <= 1:
        p.error("Invalid shortlist or false-accept target")
    start = time.perf_counter()
    result = run(a)
    result["seconds"] = time.perf_counter() - start
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("rows", "confidence")}, indent=2))
