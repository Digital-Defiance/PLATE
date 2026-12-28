import numpy as np

from scripts.bench_intrinsic_style import fit_logistic, predict
from scripts.glyph_style_evidence import describe, difference


def test_stroke_descriptor_distinguishes_weight_and_abstains_on_blank():
    thin = np.full((100, 160), 255, np.uint8)
    thick = thin.copy()
    for x in range(10, 145, 25):
        thin[10:90, x:x+4] = 0
        thick[10:90, x:x+12] = 0
    a, b = describe(thin), describe(thick)
    assert b['log_stroke'] > a['log_stroke']
    assert describe(np.full_like(thin, 255)) is None
    assert difference(a, None) is None


def test_missing_contrast_does_not_create_a_difference():
    a = {'log_stroke': 1., 'contrast': 2., 'slant': 0., 'density': .2, 'contrast_valid': True}
    b = dict(a, contrast=0., contrast_valid=False)
    assert difference(a, b) == [0., 0., 0., 0.]


def test_logistic_uses_training_scaling_and_orders_examples():
    model = fit_logistic([[0.], [.1], [1.], [1.1]], [0, 0, 1, 1])
    p = predict(model, [[0.], [1.]])
    assert p[0] < .5 < p[1]
