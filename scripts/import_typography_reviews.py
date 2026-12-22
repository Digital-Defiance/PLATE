"""Convert Atlas review JSONL to a separate Parquet table for analysis."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def import_reviews(release, reviews_path, output):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if output.exists():
        raise ValueError("Output file already exists")
    release_id = hashlib.sha256((release / "manifest.json").read_bytes()).hexdigest()[:20]
    fits = {r["fit_id"]: r["case_id"] for r in pq.read_table(release / "fits.parquet").to_pylist()}
    rows, seen = [], set()
    for line in reviews_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        fit_id = row["fit_id"]
        if row["release_id"] != release_id or fits.get(fit_id) != row["case_id"]:
            raise ValueError("Review belongs to a different release or fit")
        if fit_id in seen or row["verdict"] not in ("accept", "reject", "correct", "neither"):
            raise ValueError("Duplicate fit or invalid verdict")
        for mode, recipe in row["recipes"].items():
            if mode not in ("original", "rewrite") or not isinstance(recipe["text"], str):
                raise ValueError("Invalid review recipe")
            for key in ("scale_x", "scale_y", "origin_x", "origin_y"):
                if not isinstance(recipe[key], (int, float)) or not math.isfinite(recipe[key]):
                    raise ValueError("Invalid transform")
            if recipe["scale_x"] <= 0 or recipe["scale_y"] <= 0:
                raise ValueError("Scale must be positive")
        seen.add(fit_id)
        rows.append({"release_id": release_id, "fit_id": fit_id, "case_id": row["case_id"],
                     "verdict": row["verdict"], "notes": row.get("notes", ""),
                     "reviewed_at": row.get("reviewed_at"),
                     "recipes_json": json.dumps(row["recipes"], ensure_ascii=False),
                     "corrected_svgs_json": json.dumps(row.get("corrected_svgs", {}), ensure_ascii=False)})
    if not rows:
        raise ValueError("No reviews found")
    pq.write_table(pa.Table.from_pylist(rows), output, compression="zstd")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("reviews", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(f"Imported {import_reviews(args.release, args.reviews, args.output)} reviews")


if __name__ == "__main__":
    main()
