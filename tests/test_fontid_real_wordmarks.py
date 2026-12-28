import numpy as np
from PIL import Image

from scripts.bench_fontid_real_wordmarks import read_crop, rerank_slots


def test_read_crop_normalizes_dark_background(tmp_path):
    image = np.full((20, 40, 3), 20, np.uint8)
    image[5:15, 10:30] = 240
    path = tmp_path / "crop.png"
    Image.fromarray(image).save(path)
    result = read_crop(path, (0, 0, 40, 20))
    assert result[0, 0] > result[10, 20]


def test_unavailable_candidates_keep_their_positions():
    assert rerank_slots(["a", "missing", "b"], {"a": .1, "b": .9}) == ["b", "missing", "a"]


def test_candidate_face_resolves_only_existing_files(tmp_path):
    from scripts.build_real_wordmark_review import candidate_face

    assert candidate_face({"family": "Unknown", "face": None}, {}, None) is None
    assert candidate_face({"family": "VAG Rounded (supplied reference)"}, {}, tmp_path / "missing.otf") is None
