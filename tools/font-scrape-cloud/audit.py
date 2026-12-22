"""Audit exported specimens with the FontID glyph parser before training."""
import argparse
import csv
import hashlib
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--fontid", type=Path, required=True, help="plate-fontid/font_id directory")
    parser.add_argument("--output", type=Path, required=True, help="quality report CSV")
    parser.add_argument("--curated", type=Path, help="new directory for usable, unique specimens")
    args = parser.parse_args()
    sys.path.insert(0, str(args.fontid.resolve()))
    import cv2
    from fontid.segment import segment_sample

    counts = Counter()
    seen = {}
    curated_rows = []
    if args.curated and args.curated.exists():
        parser.error("--curated must name a new directory")
    with (args.dataset / "labels.csv").open(encoding="utf-8") as source, args.output.open(
        "w", newline="", encoding="utf-8"
    ) as output:
        writer = csv.DictWriter(output, fieldnames=[
            "slug", "style_name", "css_family", "axes", "image_path", "quality",
            "glyph_ok", "ink_cut_frac", "width_dev", "duplicate_of"
        ])
        writer.writeheader()
        reader = csv.DictReader(source)
        fields = reader.fieldnames
        for row in reader:
            result = {key: row.get(key, "") for key in writer.fieldnames}
            try:
                image = cv2.imread(str(args.dataset / row["image_path"]), cv2.IMREAD_GRAYSCALE)
                if image is None:
                    raise ValueError("unreadable image")
                parsed = segment_sample(image, row["sample_text"], row.get("missing_chars") or "")
                digest = hashlib.sha256(image.tobytes()).hexdigest()
                duplicate = seen.get((image.shape, digest))
                if duplicate:
                    result["duplicate_of"] = duplicate
                else:
                    seen[(image.shape, digest)] = row["slug"] + "/" + row["css_family"]
                result.update(glyph_ok=parsed.glyph_ok, **{
                    key: parsed.quality.get(key, "") for key in ("ink_cut_frac", "width_dev")
                })
                result["quality"] = "duplicate" if duplicate else "usable" if parsed.glyph_ok else "review"
            except Exception as error:
                result["quality"] = f"error: {type(error).__name__}: {error}"
            counts[result["quality"].split(":")[0]] += 1
            writer.writerow(result)
            if args.curated and result["quality"] == "usable":
                curated_rows.append(row)
    if args.curated:
        args.curated.mkdir(parents=True)
        for row in curated_rows:
            relative = Path(row["image_path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("Unsafe image path")
            source = (args.dataset / relative).resolve()
            target = args.curated / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(source, target)
            except OSError:
                shutil.copy2(source, target)
        with (args.curated / "labels.csv").open("w", newline="", encoding="utf-8") as output:
            writer = csv.DictWriter(output, fieldnames=fields)
            writer.writeheader()
            writer.writerows(curated_rows)
    print(json.dumps(dict(counts), indent=2))


if __name__ == "__main__":
    main()
