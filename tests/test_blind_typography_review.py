import pytest

pytest.importorskip("pyarrow")
from scripts.build_blind_typography_review import sample_cases
from scripts.score_blind_typography_review import tally


def test_sampling_reproducible_and_includes_high_regret():
    groups = {str(i): [{"fit_id": f"{i}a", "rank": 1}, {"fit_id": f"{i}b", "rank": 2}]
              for i in range(8)}
    scores = {f"{i}{suffix}": {"rewrite_ink_iou": 0 if suffix == "a" else i / 10}
              for i in range(8) for suffix in "ab"}
    chosen = sample_cases(groups, scores, 4, 42)
    assert chosen == sample_cases(groups, scores, 4, 42)
    assert len(set(chosen)) == 4
    assert {"6", "7"} <= set(chosen)
    with pytest.raises(ValueError):
        sample_cases(groups, scores, 9, 42)


def test_tally_rejects_wrong_packet_and_duplicate_votes():
    key = {"release_sha256": "r", "packet_id": "p", "cases": {"001": {"fits": {"A": "f"}}}}
    vote = {"release_sha256": "r", "packet_id": "p", "review_id": "001", "choice": "A"}
    fits = {"f": {"rank": 2}}
    assert tally(key, [vote], fits)["counts"] == {"selected_rank_2": 1}
    with pytest.raises(ValueError):
        tally(key, [vote, vote], fits)
    with pytest.raises(ValueError):
        tally(key, [{**vote, "packet_id": "other"}], fits)
