"""Incrementally materialize cloud browse checkpoints as a local FontID dataset."""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import zipfile
from pathlib import Path
from urllib.parse import quote

from dataset import fetch
from export_browse import font_metadata

FIELDS = ["slug", "css_family", "family_name", "style_name", "foundry",
          "image_path", "sample_text", "missing_chars", "axes"]


def sync(base, run, output, fetch_object=fetch):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", run):
        raise ValueError("Invalid run name")
    output.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(output / "browse.sqlite")
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS checkpoints (
                run TEXT NOT NULL, page TEXT NOT NULL, PRIMARY KEY (run, page)
            );
            CREATE TABLE IF NOT EXISTS specimens (
                slug TEXT PRIMARY KEY, css_family TEXT, family_name TEXT,
                style_name TEXT, foundry TEXT, image_path TEXT, sample_text TEXT,
                missing_chars TEXT, axes TEXT
            );
        """)
        imported = 0
        cursor = None
        while True:
            suffix = "?cursor=" + quote(cursor, safe="") if cursor else ""
            manifest = json.loads(fetch_object(base, f"manifest/{run}{suffix}"))
            for key in manifest["keys"]:
                if not re.fullmatch(r"page-\d{5}\.zip", key):
                    raise ValueError("Unexpected checkpoint name")
                if db.execute("SELECT 1 FROM checkpoints WHERE run=? AND page=?", (run, key)).fetchone():
                    continue
                payload = fetch_object(base, f"results/{run}/{key}")
                with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                    page = json.loads(archive.read("page.json"))
                    prepared = []
                    for record in page["records"]:
                        slug = record["slug"]
                        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug) or record["image_path"] != slug + ".png":
                            raise ValueError("Invalid specimen path")
                        prepared.append((record, archive.read(record["image_path"])))
                with db:
                    for record, image in prepared:
                        slug = record["slug"]
                        if db.execute("SELECT 1 FROM specimens WHERE slug=?", (slug,)).fetchone():
                            continue
                        relative = Path("images") / slug / "preview.png"
                        target = output / relative
                        target.parent.mkdir(parents=True, exist_ok=True)
                        temporary = target.with_suffix(".tmp")
                        temporary.write_bytes(image)
                        os.replace(temporary, target)
                        row = {"slug": slug, "css_family": "preview", **font_metadata(record),
                               "image_path": str(relative), "sample_text": record["text"],
                               "missing_chars": "", "axes": json.dumps({"weight": record.get("weight")})}
                        db.execute("INSERT INTO specimens VALUES (?,?,?,?,?,?,?,?,?)",
                                   [row[field] for field in FIELDS])
                    db.execute("INSERT INTO checkpoints VALUES (?,?)", (run, key))
                imported += 1
            cursor = manifest.get("cursor")
            if not cursor:
                break
        temporary = output / "labels.csv.tmp"
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(dict(row) for row in db.execute("SELECT * FROM specimens ORDER BY slug"))
        os.replace(temporary, output / "labels.csv")
        total = db.execute("SELECT count(*) FROM specimens").fetchone()[0]
        return imported, total
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("run")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    pages, styles = sync(args.base, args.run, args.output)
    print(f"Imported {pages} new pages, {styles} local family previews")
