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
