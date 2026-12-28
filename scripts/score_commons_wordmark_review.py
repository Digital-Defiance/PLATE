"""Summarize blinded A/B wordmark preferences using the private packet key."""
import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


def summarize(key, votes):
    seen, by_case = set(), defaultdict(list)
    counts = Counter()
    methods = key.get("methods", ["combined", "glyph_equal_cost"])
    if len(methods) != 2 or len(set(methods)) != 2:
        raise ValueError("Invalid review methods")
    for vote in votes:
        case_id, reviewer, choice = vote.get("id"), vote.get("reviewer"), vote.get("choice")
        if (vote.get("packet") != key["packet"] or case_id not in key["cases"] or
                not isinstance(reviewer, str) or not reviewer.strip() or
                choice not in ("A", "B", "tie", "neither", "skip")):
            raise ValueError("Invalid vote or packet")
        identity = (case_id, reviewer.strip())
        if identity in seen:
            raise ValueError("Duplicate reviewer vote for case")
        seen.add(identity)
        candidates = key["cases"][case_id]["candidates"]
        if len(candidates) != 2 or {c["method"] for c in candidates} != set(methods):
            raise ValueError("Invalid candidate key")
        control = candidates[0]["key"] == candidates[1]["key"]
        if choice == "skip":
            outcome = "skip"
        elif control:
            outcome = "identical_candidate_" + ("selected" if choice in ("A", "B") else choice)
        elif choice in ("A", "B"):
            outcome = candidates["AB".index(choice)]["method"]
        else:
            outcome = choice
        counts[outcome] += 1
        by_case[case_id].append(outcome)
    pairs = [(a, b) for choices in by_case.values() for a, b in combinations(choices, 2)
             if a != "skip" and b != "skip"]
    return {"votes": len(seen), "reviewed_cases": len(by_case), "counts": dict(counts),
            "reviewer_pairs": len(pairs),
            "agreement": sum(a == b for a, b in pairs) / len(pairs) if pairs else None,
            "note": "Identical candidates are counted separately as controls. Preferences are exploratory."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path)
    parser.add_argument("votes", nargs="+", type=Path)
    args = parser.parse_args()
    key = json.loads(args.key.read_text())
    votes = [json.loads(line) for path in args.votes for line in path.read_text().splitlines() if line.strip()]
    print(json.dumps(summarize(key, votes), indent=2))


if __name__ == "__main__":
    main()
