from PIL import Image, ImageDraw
import pytest

pytest.importorskip("pyarrow")
from scripts.build_substitution_finder import preview_pair


def test_preview_pair_preserves_shared_alignment(tmp_path):
    for name, box in [("source", (10, 10, 19, 29)), ("candidate", (15, 10, 24, 29))]:
        image = Image.new("L", (40, 40), 255)
        ImageDraw.Draw(image).rectangle(box, fill=0)
        image.save(tmp_path / (name + ".png"))
    case = {"source_png": "source.png"}
    fit = {"png": "candidate.png", "origin_x": 5, "origin_y": 0}
    result = preview_pair(tmp_path, case, fit, {"origin_x": 0, "origin_y": 0}, False)
    assert result.size == (640, 80)
    assert result.crop((0, 0, 320, 80)).tobytes() == result.crop((320, 0, 640, 80)).tobytes()
