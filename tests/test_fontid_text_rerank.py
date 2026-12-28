import numpy as np

from scripts.bench_fontid_text_rerank import canonical, rerank, similarity, summarize


def test_template_similarity_and_missing_ink():
    a = np.full((20, 30), 255, np.uint8)
    a[3:17, 4:9] = 0
    a[12:17, 4:25] = 0
    b = np.full_like(a, 255)
    b[3:17, 20:25] = 0
    x, y = canonical(a), canonical(b)
    assert similarity(x, x) > similarity(x, y)
    assert canonical(np.full_like(a, 255)) is None
    assert rerank([1, 0], x, [x, y])[0] == 0


def test_summary_uses_family_pairs():
    row = dict(baseline_top1=False, baseline_top5=True, shortlist=True, rerank_top1=True, rerank_top5=True)
    result = summarize([dict(row, family="a"), dict(row, family="b")], draws=20)
    assert result["delta_top1"] == 1
    assert result["delta_95"] == [1, 1]


def test_uncovered_family_slots_stay_fixed():
    from scripts.bench_fontid_text_rerank_full import reorder_covered
    a = np.full((20, 30), 255, np.uint8)
    a[3:17, 4:9] = 0
    a[12:17, 4:25] = 0
    b = np.full_like(a, 255)
    b[3:17, 20:25] = 0
    b[3:8, 8:25] = 0
    assert reorder_covered([2, 7, 1], canonical(a), {2: canonical(b), 1: canonical(a)}) == [1, 7, 2]
