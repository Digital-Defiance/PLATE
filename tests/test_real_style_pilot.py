import hashlib

import pytest
from PIL import Image

from scripts.score_real_style_pilot import evaluate, mask_crop


def test_neutral_mask_excludes_coloured_art():
    image = Image.new('RGB', (3, 1), 'white')
    image.putpixel((0, 0), (0, 0, 0))
    image.putpixel((1, 0), (255, 100, 0))
    mask = mask_crop(image, {'mask': 'neutral', 'box': [0, 0, 3, 1]})
    assert list(mask.getdata()) == [0, 255, 255]


def test_source_hash_is_checked_before_scoring(tmp_path):
    (tmp_path / 'sources').mkdir()
    (tmp_path / 'sources/001.svg').write_bytes(b'changed')
    entry = {'id': '001', 'sha256': hashlib.sha256(b'original').hexdigest()}
    with pytest.raises(ValueError, match='SVG hash mismatch'):
        evaluate({'sources': [entry]}, tmp_path, {})
