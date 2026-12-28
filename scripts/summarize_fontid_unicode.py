"""Summarize paired FontID ranks with family-cluster bootstrap intervals."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np


def paired_metrics(rows, seed=714, resamples=5000):
    if not rows:
        raise ValueError("No queries")
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["family"]].append(row)
    groups = list(grouped.values())
    rng = np.random.default_rng(seed)
    draws = rng.integers(len(groups), size=(resamples, len(groups)))
    sizes = np.array([len(g) for g in groups])
    denominator = sizes[draws].sum(1)
    result = {"queries": len(rows), "families": len(groups)}
    for k in (1, 5):
        old = np.array([sum(r["baseline_rank"] <= k for r in g) for g in groups])
        new = np.array([sum(r["pilot_rank"] <= k for r in g) for g in groups])
        delta = (new[draws].sum(1) - old[draws].sum(1)) / denominator
        result[f"top{k}"] = {"baseline": float(old.sum() / len(rows)),
                              "pilot": float(new.sum() / len(rows)),
                              "delta": float((new.sum() - old.sum()) / len(rows)),
                              "delta_ci95": np.quantile(delta, [.025, .975]).tolist()}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--split", default="test", choices=("validation", "test"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    rows = [r for r in json.loads(args.results.read_text()) if r["split"] == args.split]
    report = {"overall": paired_metrics(rows),
              "groups": {g: paired_metrics([r for r in rows if r["group"] == g])
                         for g in sorted({r["group"] for r in rows})}}
    data = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(data)
    else:
        print(data, end="")


if __name__ == "__main__":
    main()
