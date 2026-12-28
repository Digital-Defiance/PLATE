import csv
import json
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import pytest

from scripts.font_shape_finder import (
    CHARS, H, W, build_index, describe, distances, draft_svg, export_drafts, rank, read_atlas,
)


def make_atlas(root, key, source="font-file", good=True):
    atlas = root / "atlas"
    atlas.mkdir(exist_ok=True)
    glyphs = {c: np.zeros((128, 12), np.uint8) for c in CHARS}
    for i, c in enumerate(CHARS):
        glyphs[c][35:84, 2:9] = 255
        glyphs[c][40 + i % 20:45 + i % 20, 4:7] = 0
    strip = np.concatenate(list(glyphs.values()), axis=1)
    cv2.imwrite(str(atlas / (key + ".g.png")), 255 - strip)
    doc = {"key": key, "style_name": key, "glyph_ok": good,
           "band": {"h": 128, "baseline": 84, "cap": 50},
           "glyphs": [{"c": c, "x0": i * 12, "x1": (i + 1) * 12}
                      for i, c in enumerate(CHARS)]}
    (atlas / (key + ".json")).write_text(json.dumps(doc))
    return {"key": key, "family_name": key, "style_name": key, "source": source,
            "glyph_ok": str(int(good))}


def test_matching_preserves_width_and_ignores_missing_characters(tmp_path):
    make_atlas(tmp_path, "test")
    doc, glyphs = read_atlas(tmp_path / "atlas", "test")
    shape, width = describe(doc, glyphs)
    assert shape.shape == (62, H, W)
    assert np.all(width > 0)
    scores, counts = distances((shape, width), (shape[None], width[None]))
    assert scores[0] == pytest.approx(0)
    assert counts[0] == 62
    scores, _ = distances((shape, width), (shape[None], (width * 2)[None]))
    assert scores[0] > 0
    scores, _ = distances((shape, width * 0), (shape[None], width[None]))
    assert np.isinf(scores[0])


def test_index_and_local_drafts_filter_quality(tmp_path):
    rows = [make_atlas(tmp_path, "good"), make_atlas(tmp_path, "scraped", "adobe-screenshot"),
            make_atlas(tmp_path, "bad", good=False)]
    with (tmp_path / "index.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    assert build_index(tmp_path, tmp_path / "index")["styles"] == 1
    assert export_drafts(tmp_path, tmp_path / "drafts") == {"exported": 2, "skipped": 1}
    ET.fromstring((tmp_path / "drafts/good.svg").read_text())
    with pytest.raises(ValueError):
        read_atlas(tmp_path / "atlas", "../escape")


def test_draft_keeps_counters_and_rank_deduplicates_families(tmp_path):
    make_atlas(tmp_path, "test")
    doc, glyphs = read_atlas(tmp_path / "atlas", "test")
    assert 'fill-rule="evenodd"' in draft_svg(doc, glyphs)
    s, w = describe(doc, glyphs)
    meta = [{"key": str(i), "family_name": f, "style_name": str(i)}
            for i, f in enumerate(["A", "a", "B"])]
    result = rank((s, w), np.stack([s]*3), np.stack([w]*3), meta, 3)
    assert [r["family_name"] for r in result] == ["A", "B"]


def test_text_ranking_requires_coverage_and_rejects_unsupported_characters(tmp_path):
    make_atlas(tmp_path, "test")
    doc, glyphs = read_atlas(tmp_path / "atlas", "test")
    s, w = describe(doc, glyphs)
    missing = w.copy()
    missing[CHARS.index("A")] = 0
    meta = [{"key": "missing", "family_name": "Missing"},
            {"key": "full", "family_name": "Full"}]
    result = rank((s, w), np.stack([s, s]), np.stack([missing, w]), meta, 2, "A A")
    assert [r["key"] for r in result] == ["full"]
    assert result[0]["common_characters"] == 1
    with pytest.raises(ValueError):
        rank((s, w), np.stack([s]), np.stack([w]), meta[:1], 1, "A!")
