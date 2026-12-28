import json

import numpy as np
import pytest

from scripts import compact_glyph_space as compact
from scripts.compact_glyph_space import build, decode, distances, encode
from scripts.font_shape_finder import CHARS


def test_quantized_masks_preserve_extremes_and_block_means():
    masks = np.zeros((2, len(CHARS), 24, 12), np.uint8)
    masks[0, :, :3, :2] = 255
    packed = encode(masks, 8, 6)
    assert packed.shape == (2, len(CHARS), 24)
    unpacked = decode(packed)
    assert np.all(unpacked[0, :, 0] == 15)
    assert np.all(unpacked[1] == 0)
    with pytest.raises(ValueError):
        encode(masks, 0, 6)
    with pytest.raises(ValueError):
        encode(masks, 7, 6)


def test_distances_require_coverage_and_prefer_same_shape():
    masks = np.zeros((2, len(CHARS), 24, 12), np.uint8)
    masks[0, :, 3:15, 2:9] = 255
    masks[1, :, 9:23, 1:4] = 255
    packed = encode(masks)
    widths = np.ones((2, len(CHARS)), np.float32)
    widths = np.concatenate((widths, np.zeros_like(widths[:1])))
    packed = np.concatenate((packed, packed[:1]))
    score = distances(packed[0], widths[0], packed, widths)
    assert score[0] == 0
    assert score[1] > score[0]
    assert np.isinf(score[2])


def test_compact_index_records_schema(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    masks = np.zeros((1, len(CHARS), 24, 12), np.uint8)
    np.savez(source / "shapes.npz", shapes=masks, widths=np.ones((1, len(CHARS)), np.float32))
    (source / "styles.json").write_text(json.dumps([{"key": "one"}]))
    target = tmp_path / "compact"
    assert build(source, target) == 1
    assert json.loads((target / "schema.json").read_text())["bits"] == 4
    with pytest.raises(ValueError):
        build(source, target)


def test_text_reranking_returns_distinct_families(monkeypatch):
    ink = np.zeros((128, 12), np.uint8)
    ink[34:84, 2:10] = 255
    doc = {"band": {"cap": 50, "baseline": 84}, "track": 4, "space": 20}
    monkeypatch.setattr(compact, "resolve_key", lambda atlas, name: name)
    monkeypatch.setattr(compact, "read_atlas", lambda atlas, key: (doc, {"A": ink}))
    monkeypatch.setattr(compact, "search", lambda *args: [
        {"key": "a", "family_name": "First", "distance": .1},
        {"key": "b", "family_name": "First", "distance": .2},
        {"key": "c", "family_name": "Second", "distance": .3},
    ])
    result = compact.rerank(None, "source", None, None, "AA", shortlist=3, top=2)
    assert [r["family_name"] for r in result] == ["First", "Second"]
    assert result[0]["text_iou"] == pytest.approx(1)
    with pytest.raises(ValueError):
        compact.rerank(None, "source", None, None, "AB")
