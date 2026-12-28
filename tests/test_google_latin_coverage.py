import base64
import json
from pathlib import Path

from scripts.build_google_latin_coverage import POINTS, encode_coverage, slug
from scripts.bench_google_latin_coverage import audit


def test_bitmap_preserves_codepoint_positions():
    selected = {ord("A"), ord("é"), ord("—"), ord("€")}
    bits = base64.b64decode(encode_coverage(selected))
    assert {cp for i, cp in enumerate(POINTS) if bits[i // 8] & (1 << (i % 8))} == selected
    assert slug("Source Sans 3") == "sourcesans3"


def test_audit_distinguishes_missing_and_unknown():
    index = {"families": {"Example": encode_coverage({ord("é")})}}
    assert audit(index, "e\u0301") == {"covered": 1, "missing": 0, "unknown": 0, "out_of_scope": []}
    assert audit(index, "A")["missing"] == 1
    assert audit(index, "東京")["unknown"] == 1


def test_checked_in_index_matches_catalog():
    root = Path(__file__).resolve().parents[1] / "web" / "fonts"
    index = json.loads((root / "google-coverage.json").read_text())
    catalog = {row["family"] for row in json.loads((root / "google-catalog.json").read_text())}
    assert index["version"] == 1
    assert set(index["families"]) <= catalog
    assert audit(index, "Café — €50")["covered"] > 0
