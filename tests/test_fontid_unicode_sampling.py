import subprocess
import sys

import numpy as np
import pytest

from scripts.fontid_unicode_sampling import install
from scripts.train_fontid_unicode import stage


def test_sampler_respects_available_characters_and_rate():
    ns = {"UPPER": "AB", "LOWER": "ab", "DIGITS": "01",
          "random_text": lambda _rng, _available: "ABab01"}
    install(ns, 1)
    result = ns["random_text"](np.random.default_rng(1), set("ABab01é!"))
    assert len(result) == 6
    assert set(result) <= set("ABab01é!")
    assert set(result) & set("é!")
    assert ns["random_text"](np.random.default_rng(1), set("ABab01")) == "ABab01"
    with pytest.raises(ValueError):
        install(ns, 2)


def test_stage_patches_only_the_copy(tmp_path):
    source = tmp_path / "source"
    (source / "fontid").mkdir(parents=True)
    (source / "fontid" / "__init__.py").write_text("")
    original = 'UPPER="A"\nLOWER="a"\nDIGITS="1"\ndef random_text(rng, available): return "Aa1"\n'
    (source / "fontid" / "synth.py").write_text(original)
    (source / "train.py").write_text("from fontid.synth import random_text\nprint(random_text(None, set()))\n")
    target = tmp_path / "stage"
    target.mkdir()
    stage(source, target, 0)
    result = subprocess.run([sys.executable, str(target / "train.py")], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "Aa1"
    assert (source / "fontid" / "synth.py").read_text() == original
