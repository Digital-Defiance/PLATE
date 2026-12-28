import io
import json

import pytest
from PIL import Image

from scripts.build_commons_wordmark_pilot import build, digest, normalize_thumbnail


def test_normalization_composites_and_crops():
    image = Image.new("RGBA", (10, 10))
    image.putpixel((4, 5), (0, 0, 0, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    result = normalize_thumbnail(buffer.getvalue())
    assert result.size == (1, 1)
    assert result.getpixel((0, 0)) == 0


def test_local_rebuild_checks_pixel_hash(tmp_path):
    source = tmp_path / "source"
    (source / "png").mkdir(parents=True)
    image = Image.new("L", (3, 2), 42)
    image.save(source / "png/001.png")
    row = {"id": "001", "image": "png/001.png", "width": 3, "height": 2, "pixel_sha256": digest(image.tobytes())}
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"cases": [row]}))
    build(manifest, tmp_path / "output", source_dir=source)
    assert (tmp_path / "output/png/001.png").exists()
    row["pixel_sha256"] = "wrong"
    manifest.write_text(json.dumps({"cases": [row]}))
    with pytest.raises(ValueError, match="Normalized image mismatch"):
        build(manifest, tmp_path / "bad", source_dir=source)
