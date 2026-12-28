import numpy as np

from scripts.bench_boundary_experiment import metrics, predictions
from scripts.experiment_wordmark_boundaries import propose


def test_texture_change_and_uniform_control():
    image = np.full((80, 240), 255, np.uint8)
    image[5:75:6, :120] = 0
    image[5:75, 120:] = 0
    result = propose(image)
    assert result['texture'] is not None
    assert abs(result['texture']['x'] - 120) <= 2
    assert propose(np.zeros_like(image))['texture'] is None


def test_weight_change_at_wide_gap():
    image = np.full((80, 260), 255, np.uint8)
    for x in (5, 30, 55, 80):
        image[5:75, x:x+5] = 0
    for x in (130, 160, 190, 220):
        image[5:75, x:x+15] = 0
    result = propose(image)
    assert result['weight'] is not None
    assert 95 < result['weight']['x'] < 130


def test_combination_preserves_v1_and_scores_mislocations():
    p = predictions({'v1': 20, 'texture': {'x': 50}, 'weight': {'x': 60}})
    assert p['combined'] == 20
    rows = [{'expected': 50, 'tolerance': 3, 'predictions': p},
            {'expected': None, 'tolerance': 3, 'predictions': p}]
    result = metrics(rows, 'combined')
    assert result['wrong_location'] == result['false_splits'] == 1
