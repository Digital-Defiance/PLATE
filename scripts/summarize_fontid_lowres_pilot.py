"""Summarize a local low-resolution FontID pilot without rerunning inference."""
import argparse
import json
from pathlib import Path

import numpy as np

from scripts.bench_fontid_robustness import calibrate, metrics

CONDITIONS = ("clean", "small", "tiny", "jpeg", "blur", "rotate")


def confidence_rows(records):
    rows = []
    for r in records:
        rows.append({"catalog_present": True, "correct": r["rank"] == 1, "margin": r["margin"]})
        rows.append({"catalog_present": False, "correct": False, "margin": r["unknown_margin"]})
    return rows


def paired_delta(baseline, pilot, condition=None, seed=42, draws=2000):
    def groups(records):
        result = {}
        for r in records:
            if condition is None or r["condition"] == condition:
                key = (r["family"], r["word"], r["condition"])
                if key in result:
                    raise ValueError("Duplicate query")
                result[key] = int(r["rank"] == 1)
        return result
    a, b = groups(baseline), groups(pilot)
    if a.keys() != b.keys() or not a:
        raise ValueError("Expected paired queries")
    families = sorted({k[0] for k in a})
    delta = np.array([sum(b[k] - a[k] for k in a if k[0] == f) for f in families])
    counts = np.array([sum(k[0] == f for k in a) for f in families])
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(families), size=(draws, len(families)))
    boot = delta[indices].sum(1) / counts[indices].sum(1)
    return {"delta_top1": float(delta.sum() / counts.sum()),
            "family_bootstrap_95": [float(x) for x in np.percentile(boot, [2.5, 97.5])]}


def summarize(report):
    results = report["results"]
    summary = {"scope": report["scope"], "test_families": len(report["test_families"]), "models": {}}
    for model in results["test"]:
        validation = results["validation"][model]
        threshold = calibrate(confidence_rows(validation), .05)
        test = results["test"][model]
        by_condition = {}
        for condition in CONDITIONS:
            rows = [r for r in test if r["condition"] == condition]
            if not rows:
                continue
            by_condition[condition] = {"queries": len(rows), "top1": sum(r["rank"] == 1 for r in rows)/len(rows),
                                       "top5": sum(r["rank"] <= 5 for r in rows)/len(rows),
                                       "confidence": metrics(confidence_rows(rows), threshold)}
        summary["models"][model] = {"margin_threshold": threshold, "test_confidence":
            metrics(confidence_rows(test), threshold), "by_condition": by_condition}
    baseline, pilot = results["test"]["baseline"], results["test"]["pilot"]
    summary["paired_top1"] = {c: paired_delta(baseline, pilot, c, report["seed"]) for c in CONDITIONS}
    if "previous" in results["test"]:
        previous = results["test"]["previous"]
        summary["paired_vs_previous"] = {c: paired_delta(previous, pilot, c, report["seed"]) for c in CONDITIONS}
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    result = json.dumps(summarize(json.loads(args.report.read_text())), indent=2) + "\n"
    if args.output:
        args.output.write_text(result)
    print(result)


if __name__ == "__main__":
    main()
