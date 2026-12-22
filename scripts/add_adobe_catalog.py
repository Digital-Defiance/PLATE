"""Add Adobe specimen metadata to a new copy of a typography release."""
import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path


def add_catalog(release, labels, output):
    import pyarrow as pa
    import pyarrow.parquet as pq

    if output.exists():
        raise ValueError("Output directory must be new")
    rows = []
    with labels.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            axes = json.loads(row["axes"]) if row["axes"] else None
            rows.append({
                "specimen_id": hashlib.sha256(
                    (row["slug"] + ":" + row["css_family"]).encode()).hexdigest()[:24],
                "family_slug": row["slug"], "family": row["family_name"],
                "style": row["style_name"], "foundry": row["foundry"],
                "designers": row["designers"], "css_family": row["css_family"],
                "axes_json": json.dumps(axes, sort_keys=True) if axes else None,
                "sample_text": row["sample_text"], "captured_at": row["scraped_at"],
                "source_url": "https://fonts.adobe.com/fonts/" + row["slug"],
                "source": "Adobe Fonts public specimen metadata",
            })
    if len({row["specimen_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate Adobe specimen identifiers")
    shutil.copytree(release, output)
    pq.write_table(pa.Table.from_pylist(rows), output / "adobe_catalog.parquet", compression="zstd")
    (output / "schema" / "adobe_catalog.json").write_text(
        json.dumps({field.name: str(field.type) for field in pa.Table.from_pylist(rows).schema}, indent=2) + "\n")
    shutil.copy2(Path(__file__), output / "tools" / Path(__file__).name)
    with (output / "README.md").open("a") as stream:
        stream.write("\n## Adobe catalog\n\nThe separate `adobe_catalog.parquet` table contains public specimen metadata, "
                     "including family, style, foundry, recorded axis coordinates and source links. "
                     "It contains no Adobe image files, font binaries or glyph atlases. "
                     "The synthetic substitution cases remain based on Google Fonts.\n")
    manifest = json.loads((output / "manifest.json").read_text())
    manifest["sha256"] = {str(path.relative_to(output)): hashlib.sha256(path.read_bytes()).hexdigest()
                          for path in sorted(output.rglob("*"))
                          if path.is_file() and path.name != "manifest.json"}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(f"Added {add_catalog(args.release, args.labels, args.out)} metadata records")


if __name__ == "__main__":
    main()
