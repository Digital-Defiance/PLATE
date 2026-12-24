"""Run with the scraper's Python environment: python -B -m unittest test_dataset."""
import csv
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import dataset
from scrape_adobe_fonts import Store


class DatasetTests(unittest.TestCase):
    def test_existing_database_backfills_latin_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "progress.sqlite"
            store = Store(path)
            url = "https://fonts.adobe.com/fonts/example"
            store.add_urls([url])
            record = {"slug": "example", "css_family": "abc-n4", "style": "Regular",
                      "image_path": "images/example/abc-n4.png", "text": "ABC",
                      "missing": "", "size_px": 48, "scale": 2}
            store.save_family(url, {}, [record])
            with store.db:
                store.db.execute("DROP TABLE specimens")
                store.db.execute("PRAGMA user_version=1")
            store.db.close()
            store = Store(path)
            with store.db:
                store.save_specimen(dict(record, text="H ! H"), "punctuation")
            store.db.close()
            store = Store(path)
            self.assertEqual(store.db.execute(
                "SELECT specimen_set FROM specimens ORDER BY specimen_set").fetchall(),
                [("latin",), ("punctuation",)])
            store.db.close()

    def test_supplement_joins_existing_style_without_replacing_latin(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            store = Store(root / "progress.sqlite")
            url = "https://fonts.adobe.com/fonts/example"
            store.add_urls([url])
            record = {"slug": "example", "css_family": "abc-n4", "style": "Regular",
                      "image_path": "images/example/abc-n4.png", "text": "ABC",
                      "missing": "", "size_px": 48, "scale": 2, "axes": '{"wght":400}'}
            store.save_family(url, {"family_name": "Example"}, [record])
            store.db.close()
            extra = dict(record, text="H . ! H")
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr("family.json", json.dumps({
                    "meta": {}, "records": [extra], "specimen_set": "punctuation"}))
                archive.writestr(extra["image_path"], b"punctuation")

            def fetch(_base, path):
                return b'{"keys":["example.zip"],"cursor":null}' if path.startswith("manifest/") else buffer.getvalue()

            dataset.seed(root, root / "seed.json", "punctuation")
            self.assertEqual(json.loads((root / "seed.json").read_text()), [url])
            with patch.object(dataset, "fetch", fetch):
                dataset.merge(root, "https://example.invalid", "punct-run", "punctuation")
                dataset.merge(root, "https://example.invalid", "punct-run", "punctuation")
            with sqlite3.connect(root / "progress.sqlite") as db:
                rows = db.execute("SELECT specimen_set, image_path FROM specimens ORDER BY specimen_set").fetchall()
                self.assertEqual(len(rows), 2)
                self.assertEqual(rows[0], ("latin", record["image_path"]))
                self.assertEqual((root / rows[1][1]).read_bytes(), b"punctuation")
            dataset.seed(root, root / "seed.json", "punctuation")
            self.assertEqual(json.loads((root / "seed.json").read_text()), [])
            with (root / "specimens.csv").open() as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 2)

    def test_supplement_with_mismatched_axes_is_not_joined(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            store = Store(root / "progress.sqlite")
            url = "https://fonts.adobe.com/fonts/example"
            store.add_urls([url])
            record = {"slug": "example", "css_family": "abc-n4", "style": "Regular",
                      "image_path": "images/example/abc-n4.png", "text": "ABC",
                      "missing": "", "size_px": 48, "scale": 2, "axes": '{"wght":400}'}
            store.save_family(url, {}, [record])
            store.db.close()
            extra = dict(record, axes='{"wght":700}')
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr("family.json", json.dumps({"records": [extra], "specimen_set": "symbols"}))
                archive.writestr(extra["image_path"], b"wrong")
            def fetch(_base, path):
                return b'{"keys":["example.zip"],"cursor":null}' if path.startswith("manifest/") else buffer.getvalue()
            with patch.object(dataset, "fetch", fetch):
                dataset.merge(root, "https://example.invalid", "symbols-run", "symbols")
            with sqlite3.connect(root / "progress.sqlite") as db:
                self.assertEqual(db.execute("SELECT specimen_set FROM specimens").fetchall(), [("latin",)])

    def test_merge_preserves_existing_families_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            store = Store(root / "progress.sqlite")
            store.add_urls(["https://fonts.adobe.com/fonts/existing",
                            "https://fonts.adobe.com/fonts/new"])
            store.mark("https://fonts.adobe.com/fonts/existing", "done")
            store.db.close()
            record = {"slug": "new", "css_family": "abcd-n4", "style": "Regular",
                      "image_path": "images/new/abcd-n4.png", "text": "ABC",
                      "missing": "", "size_px": 48, "scale": 2, "axes": None}
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr("family.json", json.dumps({"meta": {"family_name": "New"},
                                                           "records": [record]}))
                archive.writestr(record["image_path"], b"image bytes")
            def fetch(_base, path):
                if path.startswith("manifest/"):
                    return b'{"keys":["new.zip"],"cursor":null}'
                return buffer.getvalue()
            with patch.object(dataset, "fetch", fetch):
                dataset.merge(root, "https://example.invalid", "test")
                dataset.merge(root, "https://example.invalid", "test")
            with sqlite3.connect(root / "progress.sqlite") as db:
                self.assertEqual(db.execute("SELECT status FROM families ORDER BY slug").fetchall(),
                                 [("done",), ("done",)])
                self.assertEqual(db.execute("SELECT count(*) FROM styles").fetchone(), (1,))
                path, = db.execute("SELECT image_path FROM styles").fetchone()
            self.assertEqual((root / path).read_bytes(), b"image bytes")
            with (root / "labels.csv").open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), 1)


if __name__ == "__main__":
    unittest.main()
