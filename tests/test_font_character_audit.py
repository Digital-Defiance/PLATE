import json

from scripts.audit_font_character_coverage import audit_adobe, characters
from scripts.build_google_latin_coverage import encode_unicode_ranges


def test_adobe_audit_distinguishes_requested_from_glyph_coverage(tmp_path):
    labels = tmp_path / "labels.jsonl"
    labels.write_text("\n".join(json.dumps(row) for row in [
        {"sample_text": "Ελληνικά", "missing_chars": "ά"},
        {"sample_text": "ABC", "missing_chars": ""},
    ]))
    report = audit_adobe(labels)
    assert report["styles"] == 2
    assert report["groups"]["greek"] == {
        "requested_in_full": 1, "css_exclusions_in_requested_group": 1, "actual_glyph_coverage": "unknown"}
    assert report["groups"]["latin_accents"]["requested_in_full"] == 0


def test_unicode_range_encoding_includes_supplementary_characters():
    import base64

    encoded = base64.b64decode(encode_unicode_ranges({65, 66, 0x1F600}))
    assert encoded[:2] == bytes([65, 1])
    assert len(encoded) > 4
    assert characters("e\u0301") == {ord("é")}
