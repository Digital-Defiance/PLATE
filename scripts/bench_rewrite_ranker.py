"""Evaluate a rewrite-aware ranker using original-word images only at inference."""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image


def aligned_masks(root, case, fit, reference_fit):
    """Align the original reference to the candidate's coordinate system."""
    with Image.open(root / case["source_png"]) as source, Image.open(root / fit["png"]) as candidate:
        rendered = candidate.convert("L")
        target = Image.new("L", rendered.size, 255)
        offset = (round(fit["origin_x"] - reference_fit["origin_x"]),
                  round(fit["origin_y"] - reference_fit["origin_y"]))
        target.paste(source.convert("L"), offset)
        return np.asarray(target) < 160, np.asarray(rendered) < 160


def ink_iou(a, b):
    return float(np.count_nonzero(a & b) / max(1, np.count_nonzero(a | b)))


def dilate_one(mask):
    padded = np.pad(mask, 1)
    return np.logical_or.reduce([padded[y:y + mask.shape[0], x:x + mask.shape[1]]
                                 for y in range(3) for x in range(3)])


def features(a, b, sx, sy):
    """No rewrite text, rewrite image, source identity or evaluation labels enter here."""
    if a.shape != b.shape or sx <= 0 or sy <= 0:
        raise ValueError("Masks must align and scales must be positive")
    local = [ink_iou(x, y) for x, y in zip(np.array_split(a, 8, axis=1),
                                           np.array_split(b, 8, axis=1)) if (x | y).any()]
    def projection_iou(axis):
        return ink_iou(a.any(axis=axis), b.any(axis=axis))
    tolerant = (np.count_nonzero(a & dilate_one(b)) + np.count_nonzero(b & dilate_one(a)))
    tolerant /= max(1, np.count_nonzero(a) + np.count_nonzero(b))
    distortion = abs(math.log(sx / sy))
    return [ink_iou(a, b), distortion, abs(math.log(sx)), abs(math.log(sy)),
            projection_iou(0), projection_iou(1), float(tolerant),
            float(np.mean(local)) if local else 0., float(min(local)) if local else 0.,
            float(np.std(local)) if local else 0.]


def fit_ridge(x, y, penalty=1.0):
    if not len(x) or penalty <= 0:
        raise ValueError("Training data and positive penalty required")
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale = np.where(scale > 1e-8, scale, 1.)
    z = (x - mean) / scale
    intercept = y.mean()
    coef = np.linalg.solve(z.T @ z + penalty * np.eye(z.shape[1]), z.T @ (y - intercept))
    return mean, scale, intercept, coef


def predict(model, x):
    mean, scale, intercept, coef = model
    return intercept + ((x - mean) / scale) @ coef


def evaluate(root, bootstrap=2000):
    import pyarrow.parquet as pq

    def table(name):
        return pq.read_table(root / (name + ".parquet")).to_pylist()

    fonts = {r["font_id"]: r for r in table("fonts")}
    cases = {r["case_id"]: r for r in table("cases")}
    evaluations = {r["fit_id"]: r for r in table("evaluations")}
    groups = defaultdict(list)
    for fit in table("fits"):
        groups[fit["case_id"]].append(fit)
    rows = []
    family_splits = {}
    for case_id, fits in groups.items():
        case = cases[case_id]
        family = fonts[case["source_font_id"]]["family"].casefold()
        if family_splits.setdefault(family, case["split"]) != case["split"]:
            raise ValueError("Source family crosses splits")
        ref = min(fits, key=lambda f: f["rank"])
        for fit in fits:
            a, b = aligned_masks(root, case, fit, ref)
            feat = features(a, b, fit["scale_x"], fit["scale_y"])
            score = evaluations[fit["fit_id"]]
            if abs(feat[0] - score["original_ink_iou"]) > 1e-10:
                raise ValueError("Original image alignment disagrees with release score")
            rows.append((case_id, family, case["split"], fit["rank"], feat,
                         score["rewrite_ink_iou"], fit["fit_id"]))
    train = [r for r in rows if r[2] == "train"]
    test = [r for r in rows if r[2] == "test"]
    if not train or not test:
        raise ValueError("Both train and test splits are required")
    x = np.array([r[4] for r in train])
    y = np.array([r[5] for r in train])
    xt = np.array([r[4] for r in test])
    full = predict(fit_ridge(x, y), xt)
    simple = predict(fit_ridge(x[:, :4], y), xt[:, :4])
    by_case = defaultdict(list)
    for row, p, q in zip(test, full, simple):
        by_case[row[0]].append((row, float(p), float(q)))
    results, by_family = [], defaultdict(list)
    for group in by_case.values():
        base = min(group, key=lambda t: t[0][3])[0]
        chosen = max(group, key=lambda t: (t[1], -t[0][3]))[0]
        simple_chosen = max(group, key=lambda t: (t[2], -t[0][3]))[0]
        oracle = max(t[0][5] for t in group)
        result = [base[4][0], chosen[4][0], base[5], chosen[5], simple_chosen[5], oracle]
        results.append(result)
        by_family[base[1]].append(chosen[5] - base[5])
    arr = np.array(results)
    # Resample source families, keeping their cases together.
    families = list(by_family.values())
    sums = np.array([sum(v) for v in families])
    counts = np.array([len(v) for v in families])
    rng = np.random.default_rng(42)
    draws = rng.integers(0, len(families), size=(bootstrap, len(families)))
    deltas = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    delta = arr[:, 3] - arr[:, 2]
    return {
        "train_cases": len({r[0] for r in train}), "test_cases": len(results),
        "test_source_families": len(families),
        "original_iou_baseline": float(arr[:, 0].mean()), "original_iou_ranker": float(arr[:, 1].mean()),
        "rewrite_iou_baseline": float(arr[:, 2].mean()), "rewrite_iou_ranker": float(arr[:, 3].mean()),
        "rewrite_iou_simple_ridge": float(arr[:, 4].mean()), "rewrite_iou_oracle": float(arr[:, 5].mean()),
        "rewrite_delta": float(delta.mean()),
        "family_bootstrap_95pct": np.quantile(deltas, [.025, .975]).tolist(),
        "rewrite_wins": int((delta > 1e-12).sum()), "rewrite_losses": int((delta < -1e-12).sum()),
        "rewrite_ties": int((abs(delta) <= 1e-12).sum()),
        "notes": "Original clean images and candidate renders; no rewrite information at inference. "
                 "Only three preselected candidates; source-family split, shared phrase pool. "
                 "Candidate fonts can occur in both splits. Bootstrap is conditional on the fitted model."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(evaluate(args.release), indent=2) + "\n"
    if args.out:
        args.out.write_text(report)
    print(report, end="")


if __name__ == "__main__":
    main()
