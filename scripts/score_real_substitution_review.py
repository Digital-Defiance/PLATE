"""Summarize blinded real-lettering votes using the private packet key."""
import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path


def summarize(key, votes):
    seen, by_case = set(), defaultdict(list)
    counts = Counter()
    for vote in votes:
        case, reviewer, choice = vote.get("id"), vote.get("reviewer"), vote.get("choice")
        if (vote.get("packet") != key["packet"] or case not in key["cases"] or
                not isinstance(reviewer, str) or not reviewer.strip() or choice not in ("A", "B", "C", "none", "skip")):
            raise ValueError("Invalid vote or packet")
        identity = (case, reviewer)
        if identity in seen:
            raise ValueError("Duplicate reviewer vote for case")
        seen.add(identity)
        by_case[case].append(choice)
        candidates = key["cases"][case]["candidates"]
        if choice in ("none", "skip"):
            counts[choice] += 1
        else:
            score = candidates["ABC".index(choice)]["score"]
            best = max(c["score"] for c in candidates)
            counts["selected_highest_fit" if score == best else "selected_other_fit"] += 1
    pairs = [(a, b) for choices in by_case.values() for a, b in combinations(choices, 2)
             if a != "skip" and b != "skip"]
    return {"votes": len(seen), "reviewed_cases": len(by_case), "counts": dict(counts),
            "reviewer_pairs": len(pairs),
            "agreement": sum(a == b for a, b in pairs) / len(pairs) if pairs else None,
            "note": "Exploratory review of supplied candidates. Highest fit refers to PLATE's estimated overlap."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", type=Path)
    parser.add_argument("votes", nargs="+", type=Path)
    args = parser.parse_args()
    key = json.loads(args.key.read_text())
    votes = [json.loads(line) for file in args.votes for line in file.read_text().splitlines() if line.strip()]
    print(json.dumps(summarize(key, votes), indent=2))


if __name__ == "__main__":
    main()
