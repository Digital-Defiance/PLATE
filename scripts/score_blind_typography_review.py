"""Decode completed blinded votes against the private review key."""
import argparse
import json
from collections import Counter
from pathlib import Path


def tally(key, votes, fits):
    counts, seen = Counter(), set()
    for vote in votes:
        if vote["release_sha256"] != key["release_sha256"] or vote["packet_id"] != key["packet_id"]:
            raise ValueError("Vote belongs to a different packet")
        ident, choice = vote["review_id"], vote["choice"]
        if ident in seen or ident not in key["cases"] or choice not in ("A", "B", "C", "none", "skip"):
            raise ValueError("Invalid or duplicate vote")
        seen.add(ident)
        if choice in ("none", "skip"):
            counts[choice] += 1
        else:
            fit_id = key["cases"][ident]["fits"][choice]
            counts["selected_rank_" + str(fits[fit_id]["rank"])] += 1
    return {"responses": len(seen), "packet_cases": len(key["cases"]), "counts": dict(counts),
            "note": "Exploratory sample enriched for high rewrite regret; not a population preference estimate."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("key", type=Path)
    parser.add_argument("votes", type=Path)
    args = parser.parse_args()
    import hashlib
    import pyarrow.parquet as pq
    key = json.loads(args.key.read_text())
    digest = hashlib.sha256((args.release / "manifest.json").read_bytes()).hexdigest()
    if digest != key["release_sha256"]:
        raise ValueError("Key belongs to a different release")
    fits = {r["fit_id"]: r for r in pq.read_table(args.release / "fits.parquet").to_pylist()}
    votes = [json.loads(line) for line in args.votes.read_text().splitlines() if line.strip()]
    print(json.dumps(tally(key, votes, fits), indent=2))


if __name__ == "__main__":
    main()
