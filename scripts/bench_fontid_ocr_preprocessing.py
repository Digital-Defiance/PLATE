"""Compare local OCR preprocessing using the editor's binary crop as control."""
import argparse
import base64
import io
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from scripts.bench_fontid_ocr_crosscheck import edit_counts
from scripts.bench_fontid_real_wordmarks import read_crop, source_cases
from scripts.bench_fontid_robustness import family_split
from scripts.bench_fontid_text_rerank import ENCODINGS, HEIGHTS, WORDS, native_word
from scripts.evaluate_fontid_independent import git_blob_sha

METHODS = ("binary3", "gray3", "soft3", "otsu3", "native_binary3", "gray1")


def prepare_image(gray, method):
    """Approximate the editor's 3× crop, threshold and 16px white border."""
    if gray.ndim != 2 or min(gray.shape) < 3 or method not in METHODS:
        raise ValueError("Expected a grayscale image and a known method")
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    if np.median(border) < 128:
        gray = 255 - gray
    scale = 1 if method == "gray1" else min(3, 1600 / max(gray.shape))
    size = (max(1, round(gray.shape[1] * scale)), max(1, round(gray.shape[0] * scale)))
    enlarged = cv2.resize(gray, size, interpolation=cv2.INTER_LINEAR)
    bg = float(np.median(np.concatenate((enlarged[0], enlarged[-1], enlarged[:, 0], enlarged[:, -1]))))
    diff = np.abs(enlarged.astype(float) - bg)
    peak = float(diff.max())
    if peak < 20:
        return np.full((33, 33), 255, np.uint8)
    mask = diff > max(20, peak * .47)
    ys, xs = np.where(mask)
    if not len(xs):
        return np.full((33, 33), 255, np.uint8)
    if method == "binary3":
        result = np.where(mask, 0, 255).astype(np.uint8)
    elif method == "gray3" or method == "gray1":
        result = enlarged
    elif method == "soft3":
        result = np.clip(255 - diff * 255 / peak, 0, 255).astype(np.uint8)
    elif method == "otsu3":
        _, result = cv2.threshold(enlarged, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    else:
        native_bg = float(np.median(border))
        native_diff = np.abs(gray.astype(float) - native_bg)
        native_mask = native_diff > max(20, float(native_diff.max()) * .47)
        result = cv2.resize(np.where(native_mask, 0, 255).astype(np.uint8), size,
                            interpolation=cv2.INTER_NEAREST)
    crop = result[ys.min():ys.max()+1, xs.min():xs.max()+1]
    return np.pad(crop, 16, constant_values=255)


def prepare(manifest, root, output, wavestead=None):
    families = json.loads(manifest.read_text())["families"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w") as f:
        def write(gray, meta):
            for method in METHODS:
                buf = io.BytesIO()
                Image.fromarray(prepare_image(gray, method)).save(buf, format="PNG")
                f.write(json.dumps({**meta, "method": method,
                                    "image": base64.b64encode(buf.getvalue()).decode()}) + "\n")
        for item in families:
            path = root / item["upstream_path"]
            if git_blob_sha(path) != item["font_blob_sha"]:
                raise ValueError("Font hash mismatch")
            for word in WORDS:
                for height in HEIGHTS:
                    for encoding in ENCODINGS:
                        write(native_word(path, word, height, encoding),
                              {"family": item["family"], "word": word, "height": height, "encoding": encoding,
                               "split": family_split(item["family"], 714)})
        for label, path, box, word, curved in source_cases(wavestead):
            write(read_crop(path, box, curved, label == "wavestead"),
                  {"family": label, "word": word, "height": None, "encoding": "source", "split": "real"})


def measure(rows):
    edits = deleted = chars = exact = 0
    for row in rows:
        ref = " ".join(row["word"].casefold().split())
        actual = " ".join(row["reading"].casefold().split())
        cost, _, d, _ = edit_counts(ref, actual)
        chars += len(ref)
        edits += cost
        deleted += d
        exact += cost == 0
    return {"queries": len(rows), "cer": edits / max(1, chars), "deletion_rate": deleted / max(1, chars),
            "exact": exact / max(1, len(rows))}


def paired_change(rows, method, draws=2000, seed=714):
    """Bootstrap whole families for paired CER and exact-match changes."""
    groups = {}
    for row in rows:
        key = (row["family"], row["word"], row["height"], row["encoding"])
        pair = groups.setdefault(key, {})
        if row["method"] in pair:
            raise ValueError("Duplicate preprocessing query")
        pair[row["method"]] = row
    families = {}
    for (family, *_), pair in groups.items():
        if "binary3" not in pair or method not in pair:
            raise ValueError("Unpaired preprocessing query")
        a, b = pair["binary3"], pair[method]
        if a["word"] != b["word"]:
            raise ValueError("Mismatched transcription")
        counts = families.setdefault(family, np.zeros(4, dtype=np.float64))
        ref = " ".join(a["word"].casefold().split())
        ca = edit_counts(ref, " ".join(a["reading"].casefold().split()))[0]
        cb = edit_counts(ref, " ".join(b["reading"].casefold().split()))[0]
        counts += (cb - ca, len(ref), int(cb == 0) - int(ca == 0), 1)
    if not families:
        return None
    values = np.stack(list(families.values()))
    rng = np.random.default_rng(seed)
    totals = values[rng.integers(0, len(values), (draws, len(values)))].sum(1)
    overall = values.sum(0)
    return {"cer_delta": float(overall[0] / max(1, overall[1])),
            "cer_delta_95": list(map(float, np.percentile(totals[:, 0] / np.maximum(1, totals[:, 1]), [2.5, 97.5]))),
            "exact_delta": float(overall[2] / max(1, overall[3])),
            "exact_delta_95": list(map(float, np.percentile(totals[:, 2] / np.maximum(1, totals[:, 3]), [2.5, 97.5])))}


def score(rows):
    groups = {split: {method: [r for r in rows if r["split"] == split and r["method"] == method]
                      for method in METHODS} for split in ("calibration", "test", "real")}
    if any(not groups[s][m] for s in ("calibration", "test") for m in METHODS):
        raise ValueError("Need all methods on calibration and test families")
    results = {split: {m: measure(group) for m, group in methods.items() if group}
               for split, methods in groups.items()}
    selected = min(METHODS, key=lambda m: (results["calibration"][m]["cer"], METHODS.index(m)))
    real = [{"case": r["family"], "method": r["method"], "reading": r["reading"], "reference": r["word"]}
            for r in rows if r["split"] == "real"]
    by_height = {str(h): {m: measure([r for r in groups["test"][m] if r["height"] == h])
                          for m in METHODS} for h in HEIGHTS}
    return {"selected_on_calibration": selected, "results": results, "test_by_height": by_height,
            "real_readings": real, "paired_test_vs_binary3": {m: paired_change(groups["test"][m] + groups["test"]["binary3"] if m != "binary3" else groups["test"][m], m) for m in METHODS},
            "scope": "Synthetic family-separated words and five qualitative real crops. "
                     "Python grayscale preprocessing approximates the browser's colour-mask crop."}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    for name in ("manifest", "font-root", "output"):
        prep.add_argument("--" + name, type=Path, required=True)
    prep.add_argument("--wavestead", type=Path)
    scoring = sub.add_parser("score")
    scoring.add_argument("input", type=Path)
    scoring.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.manifest, args.font_root, args.output, args.wavestead)
    else:
        report = score([json.loads(line) for line in args.input.read_text().splitlines() if line])
        args.output.write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({k: v for k, v in report.items() if k != "real_readings"}, indent=2))
