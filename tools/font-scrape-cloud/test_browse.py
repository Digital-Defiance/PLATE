import json
import io
import unittest
import zipfile
import tempfile
from pathlib import Path

from browse import archive_page, page_key, page_url
from export_browse import font_metadata
from sync_browse import sync


class BrowseTests(unittest.TestCase):
    def test_page_numbers_are_bounded(self):
        self.assertEqual(page_key(2), "page-00002.zip")
        self.assertIn("page=2", page_url(2))
        for value in (0, -1, 1001, "2", True):
            with self.assertRaises(ValueError):
                page_url(value)

    def test_checkpoint_preserves_metadata_and_skips(self):
        payload = archive_page(2, [({"slug": "example", "text": "Sample"}, b"png")],
                               [{"slug": "missing", "error": "timeout"}])
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            page = json.loads(archive.read("page.json"))
            self.assertEqual(page["records"][0]["image_path"], "example.png")
            self.assertEqual(archive.read("example.png"), b"png")
            self.assertEqual(page["skipped"][0]["slug"], "missing")

    def test_export_selects_the_displayed_style_from_card_metadata(self):
        styles = [
            {"webId": "abcd", "webFontWeight": 400, "webFontStyle": "normal",
             "typographicFamily": "Example", "name": "Example Regular", "foundry": "Foundry"},
            {"webId": "abcd", "webFontWeight": 700, "webFontStyle": "italic",
             "typographicFamily": "Example", "name": "Example Bold Italic", "foundry": "Foundry"},
        ]
        record = {"slug": "example", "webid": "abcd", "weight": "700", "style": "italic",
                  "family_label": json.dumps(styles) + " Example Foundry"}
        self.assertEqual(font_metadata(record)["style_name"], "Example Bold Italic")

    def test_sync_imports_each_checkpoint_once(self):
        record = {"slug": "example", "text": "Sample", "style": "normal",
                  "weight": "400", "webid": "abcd", "family_label": "Example"}
        payload = archive_page(1, [(record, b"png")], [])
        fetched = []

        def fetch_object(base, path):
            fetched.append(path)
            if path.startswith("manifest/"):
                return b'{"keys":["page-00001.zip"],"cursor":null}'
            return payload

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            self.assertEqual(sync("unused", "run", output, fetch_object), (1, 1))
            fetched.clear()
            self.assertEqual(sync("unused", "run", output, fetch_object), (0, 1))
            self.assertEqual(fetched, ["manifest/run"])
            self.assertEqual((output / "images/example/preview.png").read_bytes(), b"png")


if __name__ == "__main__":
    unittest.main()
