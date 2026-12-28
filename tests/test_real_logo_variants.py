import json

import numpy as np
import pytest
from PIL import Image

from scripts.make_real_logo_variants import CONDITIONS, degrade
from scripts.score_real_logo_workflow import run


@pytest.mark.parametrize("condition", CONDITIONS)
def test_variants_preserve_coordinates_and_are_deterministic(condition):
    pixels = np.random.default_rng(3).integers(0, 256, (31, 47, 3), dtype=np.uint8)
    image = Image.fromarray(pixels)
    first, second = degrade(image, condition), degrade(image, condition)
    assert first.size == image.size
    assert np.array_equal(np.asarray(first), np.asarray(second))
    if condition != "clean":
        assert not np.array_equal(np.asarray(first), pixels)


def test_variant_scoring_uses_clean_source_even_without_selected_outlines(tmp_path):
    box = [220, 825, 805, 900]
    name = "lantern-line"
    row = {"case": name, "reference": "VOTING LIBRARY", "box": box,
           "image": "samples/fixtures/lantern_voting/source.jpeg", "inputVariant": "quarter"}
    (tmp_path / "results.json").write_text(json.dumps({"cases": [row]}))
    for kind in ("source", "text"):
        Image.new("RGB", (585, 75), "white").save(tmp_path / f"{name}-{kind}.png")
    result = run(tmp_path)["cases"][0]
    assert result["text_vs_reference"]["reference_pixels"] > 0
    assert result["text_vs_reference"]["candidate_pixels"] == 0
    assert (tmp_path / f"{name}-reference.png").exists()
