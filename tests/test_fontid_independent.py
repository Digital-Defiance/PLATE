import numpy as np
import pytest

from scripts.evaluate_fontid_independent import evaluate_records, rank_query, training_names


def test_family_ranking_uses_best_style_and_removes_all_source_styles():
    index = np.array([[1, 0], [.99, .01], [.8, .2], [.3, .7]], dtype=np.float32)
    ids = np.array([0, 0, 1, 2])
    families = np.array(["alpha", "beta", "gamma"])
    rank, margin, unknown_margin = rank_query(index, ids, families, np.array([1, 0]), "alpha")
    assert rank == 1
    assert margin == pytest.approx(.2)
    assert unknown_margin == pytest.approx(.5)
    with pytest.raises(ValueError):
        rank_query(index, ids, families, np.array([1, 0]), "missing")


def test_known_and_unknown_share_family_split_and_query():
    index = np.eye(3, dtype=np.float32)
    records = [{"family": "alpha", "word": "Maple", "condition": "clean"}]
    rows = evaluate_records(records, [index[0]], index, np.arange(3), np.array(["alpha", "beta", "gamma"]), 42)
    assert rows[0]["correct"] and not rows[1]["correct"]
    assert rows[0]["split"] == rows[1]["split"]
    assert [r["catalog_present"] for r in rows] == [True, False]


def test_training_inventory_requires_every_key(tmp_path):
    path = tmp_path / "index.csv"
    path.write_text("key,family_name,slug\nk,Alpha Sans,alpha-sans\n")
    assert training_names({"class_keys": [["k"]]}, path) == {"alphasans"}
    with pytest.raises(ValueError):
        training_names({"class_keys": [["missing"]]}, path)
