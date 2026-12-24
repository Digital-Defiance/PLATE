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
from specimen_sets import SPECIMEN_TEXT

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
FACE = re.compile(r"^[a-zA-Z0-9_-]+\.png$")


def seed(dataset, output, specimen_set="latin"):
    # Run the scraper's migration on a copy to include previously missed faces.
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / "progress.sqlite"
        with sqlite3.connect((dataset / "progress.sqlite").as_uri() + "?mode=ro", uri=True) as source:
            with sqlite3.connect(copy) as destination:
                source.backup(destination)
        store = Store(copy)
        if specimen_set == "latin":
            urls = store.todo(False, None)
        else:
            urls = [row[0] for row in store.db.execute("""
                SELECT f.url FROM families f WHERE EXISTS (
                  SELECT 1 FROM styles s WHERE s.slug=f.slug AND NOT EXISTS (
                    SELECT 1 FROM specimens p WHERE p.slug=s.slug
                    AND p.css_family=s.css_family AND p.specimen_set=?
                  )
                ) ORDER BY f.url
            """, (specimen_set,))]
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


def merge(dataset, base, run, specimen_set="latin"):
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
    specimens_imported = specimens_skipped = 0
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
            if specimen_set == "latin" and row and row[0] == "done":
                skipped += 1
                continue
            with zipfile.ZipFile(io.BytesIO(fetch(base, f"results/{run}/{key}"))) as archive:
                family = json.loads(archive.read("family.json"))
                if family.get("specimen_set", "latin") != specimen_set:
                    raise ValueError("Checkpoint specimen set does not match requested merge")
                records = family["records"]
                if not records or any(record["slug"] != slug for record in records):
                    raise ValueError(f"Empty or invalid checkpoint for {slug}")
                files = []
                for record in records:
                    path = Path(record["image_path"])
                    if path.parts != ("images", slug, path.name) or not FACE.fullmatch(path.name):
                        raise ValueError("Invalid image path")
                    files.append((record, path.name, archive.read(path.as_posix())))
                target = (dataset / "images" / "cloud" / run / slug if specimen_set == "latin"
                          else dataset / "images" / "specimens" / specimen_set / run / slug)
                target.mkdir(parents=True, exist_ok=True)
                saved = []
                for record, name, data in files:
                    if specimen_set != "latin":
                        style = store.db.execute(
                            "SELECT axes FROM styles WHERE slug=? AND css_family=?",
                            (slug, record["css_family"])).fetchone()
                        exists = store.db.execute(
                            "SELECT 1 FROM specimens WHERE slug=? AND css_family=? AND specimen_set=?",
                            (slug, record["css_family"], specimen_set)).fetchone()
                        if not style or (style[0] or None) != (record.get("axes") or None) or exists:
                            specimens_skipped += 1
                            continue
                    (target / name).write_bytes(data)
                    record["image_path"] = str((target / name).relative_to(dataset))
                    saved.append(record)
            if specimen_set != "latin":
                with store.db:
                    for record in saved:
                        store.save_specimen(record, specimen_set)
                specimens_imported += len(saved)
                continue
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
    if specimen_set != "latin":
        print(f"Imported {specimens_imported} specimens, skipped {specimens_skipped} existing or unmatched styles.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    seed_parser = commands.add_parser("seed")
    seed_parser.add_argument("dataset", type=lambda p: Path(p).resolve())
    seed_parser.add_argument("output", type=Path)
    seed_parser.add_argument("--specimen", choices=SPECIMEN_TEXT, default="latin")
    merge_parser = commands.add_parser("merge")
    merge_parser.add_argument("dataset", type=lambda p: Path(p).resolve())
    merge_parser.add_argument("base")
    merge_parser.add_argument("run")
    merge_parser.add_argument("--specimen", choices=SPECIMEN_TEXT, default="latin")
    args = parser.parse_args()
    if args.command == "seed":
        seed(args.dataset, args.output, args.specimen)
    else:
        merge(args.dataset, args.base, args.run, args.specimen)
