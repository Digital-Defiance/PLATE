"""Create a cloud seed or merge family checkpoints into an idle local dataset."""
import argparse
import csv
import io
import json
import os
import re
import sqlite3
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from scrape_adobe_fonts import Store, now_iso

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FACE = re.compile(r"^[a-zA-Z0-9_-]+\.png$")


def seed(dataset, output):
    # Run the scraper's migration on a copy to include previously missed faces.
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / "progress.sqlite"
        with sqlite3.connect((dataset / "progress.sqlite").as_uri() + "?mode=ro", uri=True) as source:
            with sqlite3.connect(copy) as destination:
                source.backup(destination)
        store = Store(copy)
        urls = store.todo(False, None)
        store.db.close()
    output.write_text(json.dumps(urls), encoding="utf-8")
    print(f"Prepared {len(urls)} family URLs in {output}")


def fetch(base, path):
    token = os.environ["PLATE_CLOUD_TOKEN"]
    request = urllib.request.Request(base.rstrip("/") + "/" + path,
                                     headers={"Authorization": "Bearer " + token,
                                              "User-Agent": "PLATECloudClient/0.1 (mailto:info@digitaldefiance.org)"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def merge(dataset, base, run):
    if not SLUG.fullmatch(run):
        raise ValueError("Invalid run name")
    db_path = dataset / "progress.sqlite"
    if not db_path.is_file():
        raise ValueError("Existing progress.sqlite required")
    # The caller must stop the scraper first. The backup includes SQLite WAL data.
    backup_dir = Path(tempfile.mkdtemp(prefix="before-cloud-merge-", dir=dataset))
    with sqlite3.connect(db_path) as source, sqlite3.connect(backup_dir / "progress.sqlite") as backup:
        source.backup(backup)
    store = Store(db_path)
    imported = skipped = 0
    cursor = None
    from urllib.parse import quote
    while True:
        suffix = "?cursor=" + quote(cursor, safe="") if cursor else ""
        manifest = json.loads(fetch(base, "manifest/" + run + suffix))
        for key in manifest["keys"]:
            slug = key.removesuffix(".zip")
            if not key.endswith(".zip") or not SLUG.fullmatch(slug):
                raise ValueError("Invalid checkpoint name")
            row = store.db.execute("SELECT status FROM families WHERE slug=?", (slug,)).fetchone()
            if row and row[0] == "done":
                skipped += 1
                continue
            with zipfile.ZipFile(io.BytesIO(fetch(base, f"results/{run}/{key}"))) as archive:
                family = json.loads(archive.read("family.json"))
                records = family["records"]
                if not records or any(record["slug"] != slug for record in records):
                    raise ValueError(f"Empty or invalid checkpoint for {slug}")
                files = []
                for record in records:
                    path = Path(record["image_path"])
                    if path.parts != ("images", slug, path.name) or not FACE.fullmatch(path.name):
                        raise ValueError("Invalid image path")
                    files.append((record, path.name, archive.read(path.as_posix())))
                target = dataset / "images" / "cloud" / run / slug
                target.mkdir(parents=True, exist_ok=True)
                for record, name, data in files:
                    (target / name).write_bytes(data)
                    record["image_path"] = str((target / name).relative_to(dataset))
            # Replace earlier partial style rows only after all images were validated.
            store.db.execute("DELETE FROM styles WHERE slug=?", (slug,))
            try:
                store.save_family("https://fonts.adobe.com/fonts/" + slug, family["meta"], records)
                imported += 1
            except Exception:
                store.db.rollback()
                raise
        cursor = manifest.get("cursor")
        if not cursor:
            break
    store.export(dataset)
    store.db.close()
    print(f"Imported {imported} families, skipped {skipped} completed families. Backup at {backup_dir}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    seed_parser = commands.add_parser("seed")
    seed_parser.add_argument("dataset", type=lambda p: Path(p).resolve())
    seed_parser.add_argument("output", type=Path)
    merge_parser = commands.add_parser("merge")
    merge_parser.add_argument("dataset", type=lambda p: Path(p).resolve())
    merge_parser.add_argument("base")
    merge_parser.add_argument("run")
    args = parser.parse_args()
    if args.command == "seed":
        seed(args.dataset, args.output)
    else:
        merge(args.dataset, args.base, args.run)
