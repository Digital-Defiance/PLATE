import csv
import json
import struct

import numpy as np
import pytest

from scripts import fit_variable_space as variable
from scripts import search_variable_space as search
from scripts.bench_typographic_space import compose, iou, stretch
from scripts.typographic_space import (
    FEATURES,
    describe,
    distances,
    fit_scaler,
    resolve_key,
)


def sample():
    ink = np.zeros((128, 35), np.uint8)
    ink[34:84, 3:9] = 255
    ink[34:84, 25:31] = 255
    ink[55:63, 3:31] = 255
    return {"band": {"h": 128, "baseline": 84, "cap": 50}, "track": 4, "space": 20}, {
        c: ink.copy() for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    }


def test_descriptor_layout_and_missing_values():
    doc, glyphs = sample()
    a = describe(doc, glyphs)
    assert len(a) == len(FEATURES) == 126
    assert a[0] == pytest.approx(28 / 50)
    assert np.isfinite(a).all()
    b = describe(doc, {"H": glyphs["H"]})
    assert np.isnan(b[0])
    scale = np.ones(len(a))
    total, layout, style = distances(a, np.stack([a, b]), scale)
    assert total[0] == pytest.approx(0)
    assert total[1] > 0
    assert layout[0] == style[0] == 0
    with pytest.raises(ValueError):
        distances(a, a[None], scale, 1.1)


def test_scaler_and_composition():
    doc, glyphs = sample()
    vector = describe(doc, glyphs)
    _, scale = fit_scaler(np.stack([vector, vector]))
    assert np.all(scale >= .025)
    word = compose(doc, glyphs, "H H")
    assert iou(word, word) == pytest.approx(1)
    assert stretch(word, 1.2).shape[1] > word.shape[1]
    assert compose(doc, glyphs, "H!") is None


def test_read_variable_axes_and_unicode_cmap(tmp_path):
    fvar = struct.pack(">8H", 1, 0, 16, 2, 1, 20, 0, 0)
    fvar += struct.pack(">4siiiHH", b"wght", 100*65536, 400*65536, 900*65536, 0, 256)
    cmap = struct.pack(">HHHHI", 0, 1, 3, 10, 12)
    cmap += struct.pack(">HHIII", 12, 0, 28, 0, 1) + struct.pack(">III", 65, 90, 1)
    start = 12 + 32
    data = struct.pack(">4sHHHH", b"\\x00\\x01\\x00\\x00", 2, 0, 0, 0)
    data += struct.pack(">4sIII", b"fvar", 0, start, len(fvar))
    data += struct.pack(">4sIII", b"cmap", 0, start+len(fvar), len(cmap))
    path = tmp_path / "test.ttf"
    path.write_bytes(data + fvar + cmap)
    assert variable.axes(path) == [("wght", 100, 400, 900)]
    assert variable.latin_coverage(path) == set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")


def test_axis_optimizer_preserves_best_evaluation(monkeypatch):
    monkeypatch.setattr(variable, "axes", lambda _: [("wght", 100, 400, 900)])
    def vector(_, values):
        return np.array([values[0] / 1000] * len(FEATURES))
    monkeypatch.setattr(variable, "font_vector", vector)
    target = np.full(len(FEATURES), .7)
    result = variable.optimize("unused", target, np.ones(len(target)), max_evaluations=50)
    assert result["score"] < result["default_score"]
    assert result["axes"]["wght"] == pytest.approx(700, abs=20)


def test_resolve_name_rejects_ambiguous_families(tmp_path):
    atlas = tmp_path / "atlas"
    atlas.mkdir()
    with (tmp_path / "index.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["key", "family_name", "style_name", "glyph_ok"])
        writer.writeheader()
        writer.writerows([
            {"key": "a", "family_name": "Example", "style_name": "Example Regular", "glyph_ok": "1"},
            {"key": "b", "family_name": "Example", "style_name": "Example Bold", "glyph_ok": "1"},
            {"key": "c", "family_name": "Other", "style_name": "Other Light", "glyph_ok": "1"},
            {"key": "d", "family_name": "Other", "style_name": "Other Bold", "glyph_ok": "1"},
        ])
    assert resolve_key(atlas, "example") == "a"
    assert resolve_key(atlas, "Example Bold") == "b"
    with pytest.raises(ValueError):
        resolve_key(atlas, "Other")


def test_variable_search_forwards_weight_and_sorts_fitted_scores(tmp_path, monkeypatch):
    doc, glyphs = sample()
    vector = describe(doc, glyphs)
    np.savez(tmp_path / "vectors.npz", vectors=np.stack([vector, vector]), scale=np.ones(len(vector)))
    (tmp_path / "features.json").write_text(json.dumps(FEATURES))
    (tmp_path / "fonts.json").write_text(json.dumps([{"path": "a"}, {"path": "b"}]))
    def fit(path, target, scale, **kwargs):
        assert kwargs["layout_weight"] == .8
        return {"score": 1 if path == "a" else 0}
    monkeypatch.setattr(search, "optimize", fit)
    assert search.search(vector, tmp_path, top=1, shortlist=2, layout_weight=.8)[0]["path"] == "b"
