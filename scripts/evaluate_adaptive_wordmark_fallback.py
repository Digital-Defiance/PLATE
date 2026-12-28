"""Evaluate a low-score shortlist expansion using saved browser fit results."""
import argparse
import json
from pathlib import Path


def index_cases(cases):
    indexed = {}
    for case in cases:
        text = case["text"]
        if text in indexed:
            raise ValueError("Duplicate transcription: " + text)
        indexed[text] = case
    return indexed


def evaluate(baseline, expanded, threshold):
    """Retain the baseline candidates when adding expanded browser candidates."""
    rows = []
    for text, case in baseline.items():
        original = case["methods"]["combined"]
        if not original:
            raise ValueError("Missing baseline candidates: " + text)
        best = original[0]
        triggered = best["score"] < threshold
        extra = []
        if triggered:
            if text not in expanded or not expanded[text]["methods"]["combined"]:
                raise ValueError("Missing expanded candidates: " + text)
            extra = expanded[text]["methods"]["combined"]
        original_keys = {face["key"] for face in original}
        winner = max([best, *extra], key=lambda face: face["score"])
        rows.append({"text": text, "triggered": triggered, "baseline_score": best["score"],
                     "score": winner["score"], "winner": winner["key"],
                     "gain": winner["score"] - best["score"],
                     "additional_browser_faces": len({f["key"] for f in extra} - original_keys)})
    return {"threshold": threshold, "cases": len(rows),
            "triggered": sum(r["triggered"] for r in rows),
            "improved": sum(r["gain"] > 1e-6 for r in rows),
            "mean_gain": sum(r["gain"] for r in rows) / max(1, len(rows)),
            "additional_browser_faces": sum(r["additional_browser_faces"] for r in rows),
            "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("expanded", nargs="+", type=Path)
    parser.add_argument("--thresholds", type=float, nargs="+", default=[.4, .5, .55, .6, .65])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    baseline = index_cases(json.loads(args.baseline.read_text())["cases"])
    expanded = index_cases([case for path in args.expanded for case in json.loads(path.read_text())["cases"]])
    reports = [evaluate(baseline, expanded, t) for t in args.thresholds]
    args.output.write_text(json.dumps({"reports": reports,
        "note": "In-sample browser scores. Extra face counts exclude retrieval cost and are estimates."},
        indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
