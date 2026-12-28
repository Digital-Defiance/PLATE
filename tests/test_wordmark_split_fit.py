import pytest
from PIL import Image

from scripts.prepare_wordmark_split_fit import snap_boundary


def test_snap_boundary_uses_nearby_empty_gap():
    image = Image.new('L', (100, 20), 0)
    image.paste(255, (48, 0, 55, 20))
    assert snap_boundary(image, 50) == 51


def test_snap_boundary_rejects_distant_or_missing_gap():
    with pytest.raises(ValueError, match='No empty'):
        snap_boundary(Image.new('L', (100, 20), 0), 50)
    image = Image.new('L', (100, 20), 0)
    image.paste(255, (10, 0, 15, 20))
    with pytest.raises(ValueError, match='No nearby'):
        snap_boundary(image, 70)
