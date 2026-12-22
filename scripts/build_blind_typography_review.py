"""Build a local blinded review packet. Keep the answer key private until voting ends."""
import argparse
import hashlib
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path


def sample_cases(groups, scores, count, seed):
    rng = random.Random(seed)
    ids = sorted(groups)
    if count < 1 or count > len(ids):
        raise ValueError("Count must be between 1 and the number of cases")
    # Half high-regret cases, half random from the remainder. This is a review
    # sample, so its preference rates cannot estimate population preferences.
    ranked = sorted(ids, key=lambda c: (
        -(max(scores[f["fit_id"]]["rewrite_ink_iou"] for f in groups[c]) -
          scores[min(groups[c], key=lambda f: f["rank"])["fit_id"]]["rewrite_ink_iou"]), c))
    high = ranked[:count // 2]
    rest = sorted(set(ids) - set(high))
    chosen = high + rng.sample(rest, count - len(high))
    rng.shuffle(chosen)
    return chosen


def build(root, output, count=60, seed=42):
    import pyarrow.parquet as pq

    if output.exists() or output.with_name(output.name + "-key.json").exists():
        raise ValueError("Output and private key must be new")
    def table(name):
        return pq.read_table(root / (name + ".parquet")).to_pylist()
    cases = {r["case_id"]: r for r in table("cases") if r["split"] == "test"}
    scores = {r["fit_id"]: r for r in table("evaluations")}
    groups = defaultdict(list)
    for fit in table("fits"):
        if fit["case_id"] in cases:
            groups[fit["case_id"]].append(fit)
    chosen = sample_cases(groups, scores, count, seed)
    rng = random.Random(seed + 1)
    output.mkdir(parents=True)
    key, cards = {}, []
    for number, case_id in enumerate(chosen, 1):
        case = cases[case_id]
        fits = sorted(groups[case_id], key=lambda f: f["rank"])
        if len(fits) != 3:
            raise ValueError("Review expects three candidates per case")
        rng.shuffle(fits)
        label = f"{number:03d}"
        folder = output / "images" / label
        folder.mkdir(parents=True)
        for name, path in (("source", case["source_png"]), ("reference", case["rewrite_reference_png"])):
            shutil.copy2(root / path, folder / (name + ".png"))
        key[label] = {"case_id": case_id, "fits": {}}
        for letter, fit in zip("ABC", fits):
            key[label]["fits"][letter] = fit["fit_id"]
            for suffix, field in (("original", "png"), ("rewrite", "rewrite_png")):
                shutil.copy2(root / fit[field], folder / f"{letter}-{suffix}.png")
        cards.append({"id": label, "original": case["original_text"], "rewrite": case["rewrite_text"]})
    release_id = hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest()
    packet_id = hashlib.sha256((release_id + json.dumps(chosen)).encode()).hexdigest()
    key_path = output.with_name(output.name + "-key.json")
    key_path.write_text(json.dumps({"release_sha256": release_id, "packet_id": packet_id, "seed": seed,
                                    "cases": key}, indent=2) + "\n")
    template = Path(__file__).with_name("blind_typography_review.html").read_text()
    payload = json.dumps({"release": release_id, "packet": packet_id, "cards": cards}, ensure_ascii=True).replace("<", "\\u003c")
    (output / "index.html").write_text(template.replace("__DATA__", payload), encoding="utf-8")
    return key_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print("Private key:", build(args.release, args.output, args.count, args.seed))


if __name__ == "__main__":
    main()
