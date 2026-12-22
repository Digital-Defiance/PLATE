import importlib.util
from pathlib import Path


def load_module():
    path = Path(__file__).resolve().parents[1] / "scripts/extend_fontid_index.py"
    spec = importlib.util.spec_from_file_location("extend_fontid_index", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_select_rows_preserves_distinct_styles_and_skips_overlaps():
    module = load_module()
    old = [{"slug": "sample-font", "family_name": "Sample Font", "style_name": "Sample Font Regular"}]
    rows = [
        {"slug": "sample-font", "family_name": "Sample Font", "style_name": "Sample Font Regular", "glyph_ok": "1"},
        {"slug": "sample-font", "family_name": "Sample Font", "style_name": "Sample Font Bold", "glyph_ok": "1"},
        {"slug": "sample-font", "family_name": "Sample Font", "style_name": "Sample Font Bold", "glyph_ok": "1"},
        {"slug": "other", "family_name": "Other", "style_name": "Other Regular", "glyph_ok": "0"},
    ]
    selected, skipped = module.select_rows(old, rows)
    assert selected == [rows[1]]
    assert skipped == 3
