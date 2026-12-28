import pytest

from scripts.score_style_gate import auc, calibrate, confusion, evaluate


def test_gate_calibration_uses_development_only():
    rows = [{'partition': 'development', 'label': 'uniform', 'gain': .01, 'change': 'weight'},
            {'partition': 'development', 'label': 'mixed', 'gain': .04, 'change': 'weight'},
            {'partition': 'holdout', 'label': 'uniform', 'gain': .05, 'change': 'weight'},
            {'partition': 'holdout', 'label': 'mixed', 'gain': .02, 'change': 'weight'}]
    result = evaluate(rows)
    assert result['threshold'] == .04
    assert result['holdout']['fp'] == result['holdout']['fn'] == 1
    assert result['development']['balanced_accuracy'] == 1


def test_auc_ties_and_missing_classes():
    rows = [{'label': 'uniform', 'gain': .1}, {'label': 'mixed', 'gain': .1}]
    assert auc(rows) == .5
    assert auc(rows[:1]) is None
    assert confusion(rows, .1)['fp'] == 1
    with pytest.raises(ValueError, match='both labels'):
        calibrate(rows[:1])
