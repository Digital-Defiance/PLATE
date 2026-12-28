"""Focused tests for single-command match_logo report generation and CLI defaults."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from scripts import match_logo as ml


def test_parse_args_sets_default_atlas_dir(tmp_path: Path):
    img = tmp_path / "logo.png"
    args = ml.parse_args(["--image", str(img), "--text", "DEMO", "--out", str(tmp_path / "out")])
    assert args.atlas_dir == [Path("out/fontid-full-styles-1/atlases")]
    assert args.shortlist == 60 and args.embed_pool == 800


def test_write_single_report_embeds_overlays_and_css(tmp_path: Path):
    ov = tmp_path / "adobe.png"
    Image.new("RGB", (60, 20), "white").save(ov)
    case = {
        "case": "demo",
        "text": "HELLO",
        "top_adobe_matches": [
            {
                "family_name": "Inter Variable",
                "style_name": "Regular",
                "score": 0.95,
                "embedding_rank": 1,
                "tracking": 0.1,
                "space_scale": 1.0,
            }
        ],
        "google_substitutes_from_top1": {
            "balanced": [{"style_name": "Inter Regular", "distance": 0.08}],
            "layout": [{"style_name": "Inter Regular", "distance": 0.08}],
            "style": [{"style_name": "Inter Regular", "distance": 0.08}],
        },
    }
    var_matches = [{"family": "anek latin", "score": 0.92, "ncc": 0.92, "soft": 0.95, "axes": {"wght": 700.0}}]
    out = ml.write_single_report(tmp_path / "report.html", case, ov, None, var_matches)
    body = out.read_text(encoding="utf-8")
    assert "Inter Variable" in body
    assert "anek latin" in body
    assert 'font-variation-settings: &quot;wght&quot; 700.0;' in body
    assert "data:image/png;base64," in body
