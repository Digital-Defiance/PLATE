import numpy as np
import pytest

from scripts.train_fontid_lowres_pilot import augment, split_unseen


def test_augmentation_is_deterministic_and_keeps_grayscale():
    image = np.full((60, 180), 255, np.uint8)
    image[15:45, 20:120] = 0
    for condition in ("clean", "small", "tiny", "jpeg", "blur", "rotate", "mixed"):
        a = augment(image, condition, np.random.default_rng(42))
        b = augment(image, condition, np.random.default_rng(42))
        assert a.ndim == 2 and a.dtype == np.uint8
        assert np.array_equal(a, b)
    for seed in range(30):
        assert augment(image, "mixed", np.random.default_rng(seed)).ndim == 2
    with pytest.raises(ValueError):
        augment(image, "unknown", np.random.default_rng(42))


def test_original_holdout_split_is_disjoint_and_stable():
    families = [(str(i), str(i)) for i in range(9)]
    val, test = split_unseen(families, 42)
    assert set(val).isdisjoint(test)
    assert set(val + test) == set(families)
    assert split_unseen(families[::-1], 42) == (val, test)


def test_paired_summary_rejects_mismatched_queries():
    from scripts.summarize_fontid_lowres_pilot import paired_delta
    a = [{"family": "a", "word": "one", "condition": "small", "rank": 2}]
    b = [{**a[0], "rank": 1}]
    assert paired_delta(a, b, draws=20)["delta_top1"] == 1
    with pytest.raises(ValueError):
        paired_delta(a, [])
