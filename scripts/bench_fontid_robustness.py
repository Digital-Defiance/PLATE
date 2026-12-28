"""Evaluate FontID retrieval and abstention on degraded, catalog-in/out words.

Requires numpy, Pillow, fontTools, OpenCV and onnxruntime in a separate
environment. No font files or images are copied to the report.
"""
import argparse
import hashlib
import io
import json
import re
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

CONDITIONS = ("clean", "jpeg", "small", "blur", "rotate")


def normalize(name):
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def family_split(name, seed):
    bucket = int.from_bytes(hashlib.sha256(f"{seed}:{name}".encode()).digest()[:4], "big") % 100
    return "calibration" if bucket < 50 else "test"


def font_info(path):
    from fontTools.ttLib import TTFont
    with TTFont(str(path), lazy=True) as font:
        names = font["name"]
        family = names.getDebugName(16) or names.getDebugName(1) or path.stem
        return normalize(family), set((font.getBestCmap() or {}).keys())


def select_fonts(root, families, count, seed):
    paths = [p for p in root.rglob("*") if p.suffix.lower() in (".ttf", ".otf")
             and "italic" not in p.name.lower()]
    # Prefer regular faces, then use a deterministic order across directories.
    paths.sort(key=lambda p: (hashlib.sha256(f"{seed}:{p.parent.name}".encode()).digest(),
                              "regular" not in p.name.lower(), p.name))
    found, seen = [], set()
    for path in paths:
        try:
            family, cmap = font_info(path)
        except (OSError, KeyError, ValueError):
            continue
        if family in families and family not in seen and all(ord(c) in cmap for c in "RESEARCH Design"):
            found.append((family, path))
            seen.add(family)
            if len(found) == count:
                break
    return found


def render_word(path, text):
    font = ImageFont.truetype(str(path), 72)
    left, top, right, bottom = font.getbbox(text)
    image = Image.new("L", (right - left + 24, bottom - top + 24), 255)
    ImageDraw.Draw(image).text((12 - left, 12 - top), text, font=font, fill=0)
    return image


def degrade(image, condition):
    if condition == "clean":
        return image.copy()
    if condition == "jpeg":
        stream = io.BytesIO()
        image.save(stream, "JPEG", quality=35)
        stream.seek(0)
        with Image.open(stream) as decoded:
            return decoded.convert("L")
    if condition == "small":
        return image.resize((max(8, image.width // 4), max(8, image.height // 4)),
                            Image.Resampling.LANCZOS).resize(image.size, Image.Resampling.BICUBIC)
    if condition == "blur":
        return image.filter(ImageFilter.GaussianBlur(1.8))
    if condition == "rotate":
        return image.rotate(8, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    raise ValueError("Unknown condition")


def query_windows(gray, height, width):
    """Match the Python FontID reference preprocessing used for model evaluation."""
    threshold, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    border = np.concatenate((gray[0], gray[-1], gray[:, 0], gray[:, -1]))
    mask = gray < threshold if np.median(border) > threshold else gray > threshold
    ys, xs = np.where(mask)
    if len(ys) > 20:
        y0, y1 = np.percentile(ys, [.5, 99.5]).astype(int)
        x0, x1 = np.percentile(xs, [.5, 99.5]).astype(int)
        pad = int(.15 * max(1, y1 - y0))
        gray = gray[max(0, y0-pad):y1+pad+1, max(0, x0-pad):x1+pad+1]
    scale = height / gray.shape[0]
    img = cv2.resize(gray, (max(1, round(gray.shape[1]*scale)), height),
                     interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    if img.shape[1] <= width:
        fill = int(np.median(np.concatenate((img[:, 0], img[:, -1]))))
        return [np.pad(img, ((0, 0), (0, width-img.shape[1])), constant_values=fill)]
    n = min(8, int(np.ceil((img.shape[1]-width)/(width/2))) + 1)
    return [img[:, x:x+width] for x in np.linspace(0, img.shape[1]-width, n).astype(int)]


def family_hits(scores, names, excluded=None):
    best = {}
    for score, name in zip(scores, names):
        if name != excluded:
            best[name] = max(best.get(name, -np.inf), float(score))
    return sorted(best.items(), key=lambda item: (-item[1], item[0]))


def confidence(hits):
    if len(hits) < 2:
        raise ValueError("At least two distinct families required")
    return {"score": hits[0][1], "margin": hits[0][1] - hits[1][1]}


def metrics(rows, threshold, signal="margin"):
    known = [r for r in rows if r["catalog_present"]]
    unknown = [r for r in rows if not r["catalog_present"]]
    accept = lambda r: r[signal] >= threshold
    accepted = [r for r in known if accept(r)]
    return {"known": len(known), "unknown": len(unknown),
            "known_top1": sum(r["correct"] for r in known) / max(1, len(known)),
            "known_coverage": len(accepted) / max(1, len(known)),
            "accepted_known_accuracy": (sum(r["correct"] for r in accepted) / len(accepted)
                                        if accepted else None),
            "unknown_false_accept": sum(accept(r) for r in unknown) / max(1, len(unknown))}


def calibrate(rows, max_false_accept, signal="margin"):
    if not rows or not any(r["catalog_present"] for r in rows) or not any(not r["catalog_present"] for r in rows):
        raise ValueError("Calibration needs known and unknown queries")
    thresholds = sorted({r[signal] for r in rows} | {-2.000001, 2.000001})
    feasible = [(t, metrics(rows, t, signal)) for t in thresholds]
    feasible = [(t, m) for t, m in feasible if m["unknown_false_accept"] <= max_false_accept]
    return max(feasible, key=lambda pair: (pair[1]["known_coverage"],
                pair[1]["accepted_known_accuracy"] or 0, -pair[0]))[0]



def bootstrap_metrics(rows, threshold, signal, seed=42, draws=2000):
    """Percentile intervals resampling whole families, keeping paired variants together."""
    groups = {}
    for r in rows:
        counts = groups.setdefault(r["family"], np.zeros(6, dtype=np.int64))
        accepted = r[signal] >= threshold
        if r["catalog_present"]:
            counts[0] += 1
            counts[1] += int(r["correct"])
            counts[2] += int(accepted)
            counts[3] += int(accepted and r["correct"])
        else:
            counts[4] += 1
            counts[5] += int(accepted)
    if not groups:
        return {}
    values = np.stack(list(groups.values()))
    rng = np.random.default_rng(seed)
    totals = values[rng.integers(0, len(values), size=(draws, len(values)))].sum(axis=1)
    result = {}
    for label, numerator, denominator in (("known_top1", 1, 0), ("known_coverage", 2, 0),
                                          ("accepted_known_accuracy", 3, 2), ("unknown_false_accept", 5, 4)):
        valid = totals[:, denominator] > 0
        ratios = totals[valid, numerator] / totals[valid, denominator]
        result[label] = [float(v) for v in np.percentile(ratios, [2.5, 97.5])] if len(ratios) else None
    return result



def fingerprints(index):
    result = {}
    for name in ("index.json", "index.f16.bin", "embedder.onnx"):
        digest = hashlib.sha256()
        with (index / name).open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        result[name] = digest.hexdigest()
    return result


def confidence_config(result):
    return {"version": 1, "signal": "family-margin",
            "threshold": result["signals"]["margin"]["threshold"],
            "sha256": result["sha256"],
            "scope": "Synthetic family-split test; catalog-excluded unknowns. Advisory only."}


def run(index, fonts, count, seed, max_false_accept):
    import onnxruntime as ort

    info = json.loads((index / "index.json").read_text())
    names = [normalize(s["family_name"]) for s in info["styles"]]
    vectors = np.fromfile(index / "index.f16.bin", np.float16).reshape(len(names), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    session = ort.InferenceSession(str(index / "embedder.onnx"), options, providers=["CPUExecutionProvider"])
    selected = select_fonts(fonts, set(names), count, seed)
    if len(selected) < 4:
        raise ValueError("Need at least four matching font families")
    rows = []
    start = time.perf_counter()
    for family, path in selected:
        for text in ("RESEARCH", "Design"):
            image = render_word(path, text)
            for condition in CONDITIONS:
                gray = np.asarray(degrade(image, condition))
                windows = query_windows(gray, info["input_h"], info["input_w"])
                batch = (np.stack(windows).astype(np.float32)[:, None] / 255 - .5) / .5
                embedding = session.run(["embedding"], {"image": batch})[0].mean(0)
                embedding /= max(float(np.linalg.norm(embedding)), 1e-12)
                scores = vectors @ embedding
                if not np.isfinite(scores).all():
                    raise ValueError("Non-finite model scores")
                for present in (True, False):
                    hits = family_hits(scores, names, None if present else family)
                    rows.append({"family": family, "text": text, "condition": condition,
                                 "split": family_split(family, seed), "catalog_present": present,
                                 "correct": present and hits[0][0] == family, **confidence(hits)})
    calibration = [r for r in rows if r["split"] == "calibration"]
    test = [r for r in rows if r["split"] == "test"]
    if not calibration or not test:
        raise ValueError("Need families in both calibration and test splits")
    signals = {}
    for signal in ("margin", "score"):
        threshold = calibrate(calibration, max_false_accept, signal)
        signals[signal] = {"threshold": threshold, "calibration": metrics(calibration, threshold, signal),
                           "test": metrics(test, threshold, signal),
                           "test_family_bootstrap_95": bootstrap_metrics(test, threshold, signal, seed),
                           "test_by_condition": {c: metrics([r for r in test if r["condition"] == c], threshold, signal)
                                                 for c in CONDITIONS}}
    return {"families": len(selected), "seed": seed, "max_calibration_false_accept": max_false_accept,
            "sha256": fingerprints(index), "signals": signals,
            "seconds": time.perf_counter()-start, "rows": rows,
            "scope": "Synthetic words; unknown simulated by removing the source family from retrieval. "
                     "Family split separates threshold calibration and test, not model training. "
                     "Python preprocessing approximates browser resizing. No OCR evaluated."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-false-accept", type=float, default=.05)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--confidence-out", type=Path, help="Export advisory margin configuration after reviewing results")
    args = parser.parse_args()
    if args.count < 4 or not 0 <= args.max_false_accept <= 1:
        parser.error("count must be at least four and false-accept rate between zero and one")
    result = run(args.index, args.fonts, args.count, args.seed, args.max_false_accept)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    if args.confidence_out:
        args.confidence_out.write_text(json.dumps(confidence_config(result), indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
