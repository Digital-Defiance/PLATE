"""Prepare and score local Tesseract cross-checks on synthetic wordmarks."""
import argparse
import base64
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.bench_fontid_missing_letters import character_count
from scripts.bench_fontid_robustness import family_split
from scripts.bench_fontid_text_rerank import ENCODINGS, HEIGHTS, WORDS, native_word
from scripts.evaluate_fontid_independent import git_blob_sha


def prepare(manifest, root, output):
    families = json.loads(manifest.read_text())["families"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w") as f:
        for item in families:
            path = root / item["upstream_path"]
            if git_blob_sha(path) != item["font_blob_sha"]:
                raise ValueError("Font hash mismatch")
            for word in WORDS:
                for height in HEIGHTS:
                    for encoding in ENCODINGS:
                        gray = native_word(path, word, height, encoding)
                        buf = io.BytesIO()
                        Image.fromarray(gray).save(buf, format="PNG")
                        row = {"family": item["family"], "word": word, "height": height,
                               "encoding": encoding, "split": family_split(item["family"], 714),
                               "image": base64.b64encode(buf.getvalue()).decode()}
                        f.write(json.dumps(row) + "\n")


def edit_counts(reference, actual):
    """Levenshtein distance with deterministic substitution/deletion counts."""
    a, b = reference.casefold(), actual.casefold()
    previous = [(j, 0, 0, j) for j in range(len(b) + 1)]
    for i, x in enumerate(a, 1):
        current = [(i, 0, i, 0)]
        for j, y in enumerate(b, 1):
            cost, sub, delete, insert = previous[j-1]
            diagonal = (cost + (x != y), sub + (x != y), delete, insert)
            cost, sub, delete, insert = previous[j]
            deletion = (cost + 1, sub, delete + 1, insert)
            cost, sub, delete, insert = current[j-1]
            insertion = (cost + 1, sub, delete, insert + 1)
            current.append(min(diagonal, deletion, insertion, key=lambda t: t[0]))
        previous = current
    return previous[-1]


def choose(row, rule):
    a, b = row["single"], row["raw"]
    if rule == "single":
        return a["words"]
    if rule == "raw":
        return b["words"]
    if rule == "confidence":
        return (b if b["confidence"] > a["confidence"] else a)["words"]
    if rule == "longer":
        extra = character_count(b["words"]) - character_count(a["words"])
        return b["words"] if 0 < extra <= 2 and b["confidence"] >= 50 else a["words"]
    raise ValueError("Unknown rule")


RULES = ("single", "raw", "confidence", "longer")


def measure(rows, rule):
    total = edits = deletions = exact = 0
    for row in rows:
        reference = row["word"].casefold()
        actual = " ".join(choose(row, rule).casefold().split())
        cost, _, deleted, _ = edit_counts(reference, actual)
        total += len(reference)
        edits += cost
        deletions += deleted
        exact += cost == 0
    return {"queries": len(rows), "character_error_rate": edits / max(1, total),
            "deletion_rate": deletions / max(1, total), "exact": exact / max(1, len(rows))}


def score(rows):
    cal = [r for r in rows if r["split"] == "calibration"]
    test = [r for r in rows if r["split"] == "test"]
    if not cal or not test:
        raise ValueError("Need calibration and test families")
    calibration = {rule: measure(cal, rule) for rule in RULES}
    selected = min(RULES, key=lambda r: (calibration[r]["character_error_rate"], RULES.index(r)))
    return {"selected_on_calibration": selected, "calibration": calibration,
            "test": {rule: measure(test, rule) for rule in RULES},
            "test_by_height": {str(h): {rule: measure([r for r in test if r["height"] == h], rule)
                                       for rule in RULES} for h in HEIGHTS},
            "scope": "Synthetic words and family-separated calibration/test. Tesseract.js uses the "
                     "local English model. This is a cross-check experiment, not real-logo accuracy."}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    for name in ("manifest", "font-root", "output"):
        prep.add_argument("--" + name, type=Path, required=True)
    scoring = sub.add_parser("score")
    scoring.add_argument("input", type=Path)
    scoring.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if a.command == "prepare":
        prepare(a.manifest, a.font_root, a.output)
    else:
        rows = [json.loads(line) for line in a.input.read_text().splitlines() if line]
        result = score(rows)
        a.output.write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result, indent=2))
