"""Focused tests for public-safe browser export of the Google/OFL variable-font index."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from scripts.export_web_variable_index import export_web_index
from scripts.typographic_space import distances


def test_export_strips_paths_and_preserves_distance_ranking(tmp_path: Path):
    src = tmp_path / "src"
    src.mkdir()
    features = [f"f{i}" for i in range(126)]
    rng = np.random.default_rng(7)
    vecs = rng.uniform(0.1, 1.2, size=(5, 126)).astype(np.float32)
    vecs[2, 10] = np.nan  # verify NaN survives float16 round-trip
    scale = rng.uniform(0.05, 0.5, size=(126,)).astype(np.float32)
    fonts = [
        {"path": f"/secret/local/path/Font{i}.ttf", "family": f"Test Font {i}", "axes": [["wght", 100.0, 400.0, 900.0]]}
        for i in range(5)
    ]
    (src / "features.json").write_text(json.dumps(features))
    (src / "fonts.json").write_text(json.dumps(fonts))
    np.savez(src / "vectors.npz", vectors=vecs, scale=scale)

    catalog = tmp_path / "google-catalog.json"
    catalog.write_text(json.dumps([{"family": "Test Font 1", "category": "Serif"}]))

    out = tmp_path / "out"
    summary = export_web_index(src, out, catalog)
    assert summary["count"] == 5 and summary["dim"] == 126

    meta_text = (out / "variable-index.json").read_text()
    assert "/secret/local/path" not in meta_text
    meta = json.loads(meta_text)
    assert meta["fonts"][1]["category"] == "Serif"
    assert meta["fonts"][0]["axes"] == [{"tag": "wght", "min": 100.0, "default": 400.0, "max": 900.0}]

    # Verify float16 round-trip preserves exact nearest-neighbor order.
    loaded = np.fromfile(out / meta["vectors_file"], dtype=np.float16).reshape(meta["count"], meta["dim"]).astype(np.float32)
    assert np.isnan(loaded[2, 10])
    q = vecs[3].copy()
    d_orig, _, _ = distances(q, vecs, scale, 0.5)
    d_f16, _, _ = distances(q, loaded, np.array(meta["scale"], dtype=np.float32), 0.5)
    assert np.array_equal(np.argsort(d_orig), np.argsort(d_f16))
