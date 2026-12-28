import pytest
from PIL import Image

from scripts.evaluate_reviewed_boundaries import evaluate, review_html, summarize


def test_summary_excludes_ambiguous_cases():
    rows = [{'label': 'split', 'detected': 52, 'boundary': 50, 'tolerance': 3},
            {'label': 'split', 'detected': 20, 'boundary': 50, 'tolerance': 3},
            {'label': 'split', 'detected': None, 'boundary': 50, 'tolerance': 3},
            {'label': 'uniform', 'detected': 20}, {'label': 'ambiguous', 'detected': 20}]
    result = summarize(rows)
    assert result['correct'] == result['wrong_location'] == result['missed'] == 1
    assert result['false_splits'] == result['ambiguous'] == 1
    assert result['uniform'] == 1


def test_rejects_invalid_image_ids():
    with pytest.raises(ValueError, match='identifier'):
        evaluate({'cases': [{'group': 'curated', 'id': '../', 'label': 'uniform'}]}, None)


def test_review_html_escapes_text_and_marks_boundaries(tmp_path):
    path = tmp_path / 'commons-wordmark-curated-v1/png/001.png'
    path.parent.mkdir(parents=True)
    Image.new('L', (100, 20), 255).save(path)
    rows = [{'group': 'curated', 'id': '001', 'text': '<script>', 'label': 'split',
             'boundary': 50, 'detected': None, 'note': 'A & B'}]
    page = review_html(rows, tmp_path, tmp_path / 'review.html')
    assert '&lt;script&gt;' in page and 'A &amp; B' in page
    assert 'left:50.000%' in page
