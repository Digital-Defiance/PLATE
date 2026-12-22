"""Summarize substitution ranking and rewrite robustness on a release."""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def analyze(root):
    import pyarrow.parquet as pq

    cases = {r["case_id"]: r for r in pq.read_table(root / "cases.parquet").to_pylist()}
    evaluations = {r["fit_id"]: r for r in pq.read_table(root / "evaluations.parquet").to_pylist()}
    groups = defaultdict(list)
    for fit in pq.read_table(root / "fits.parquet").to_pylist():
        groups[fit["case_id"]].append((fit, evaluations[fit["fit_id"]]))

    report = {}
    for split in ("train", "test"):
        rows = [sorted(group, key=lambda pair: pair[0]["rank"])
                for case_id, group in groups.items() if cases[case_id]["split"] == split]
        if not rows:
            continue
        original = sum(group[0][1]["original_ink_iou"] for group in rows) / len(rows)
        rewrite = sum(group[0][1]["rewrite_ink_iou"] for group in rows) / len(rows)
        oracle = sum(max(score["rewrite_ink_iou"] for _, score in group) for group in rows) / len(rows)
        uniform = sum(sum(score["rewrite_ink_iou"] for _, score in group) / len(group)
                      for group in rows) / len(rows)
        report[split] = {
            "cases": len(rows), "rank_one_original_iou": original, "rank_one_rewrite_iou": rewrite,
            "uniform_candidate_rewrite_iou": uniform, "best_rewrite_iou": oracle,
            "rewrite_winner_differs": sum(
                group[0][1]["rewrite_ink_iou"] < max(score["rewrite_ink_iou"] for _, score in group)
                for group in rows),
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.release), indent=2))


if __name__ == "__main__":
    main()
