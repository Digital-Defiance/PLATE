"""Tests for opt-in ``--group-text`` / ``Config.group_text`` semantic grouping of outlined lettering."""
from __future__ import annotations

from pathlib import Path

from plate import cli, pipeline
from plate.config import Config
from plate.masks import Mask
from plate.scene import Node, Shape
from plate.stages.text_group import group_outlined_text


def _glyph_node(sid: int, x0: int, y0: int, w: int = 12, h: int = 24, color=(20, 30, 50)) -> tuple[Node, Shape]:
    import numpy as np
    m = Mask(np.ones((h, w), dtype=bool), y0, x0)
    s = Shape(id=sid, color=color, vis=m, full=m)
    n = Node(f"Dark shape {sid}", "path", color=color, d="M0 0L1 1Z", anchors=4, shape_id=sid)
    return n, s


def test_group_outlined_text_bundles_collinear_glyphs_preserving_order():
    g0, s0 = _glyph_node(0, 20, 40)
    g1, s1 = _glyph_node(1, 38, 40)
    g2, s2 = _glyph_node(2, 56, 40)
    other, so = _glyph_node(3, 180, 180, w=30, h=30, color=(220, 60, 40))

    tree, created = group_outlined_text([other, g0, g1, g2], [s0, s1, s2, so], (240, 240))
    assert created == 1
    assert len(tree) == 2
    assert tree[0] is other
    assert tree[1].kind == "group" and tree[1].name == "Text group"
    assert [c.shape_id for c in tree[1].children] == [0, 1, 2]


def test_t5_text_on_shape_default_unchanged_and_opt_in_groups_letters(controls_dir: Path):
    png = controls_dir / "t5_text_on_shape.png"
    default_res = pipeline.run(png, Config())
    assert "Text group" not in default_res.svg

    grouped_res = pipeline.run(png, Config(group_text=True))
    assert grouped_res.stats["text_groups"] >= 1
    assert 'data-name="Text group"' in grouped_res.svg


def test_cli_group_text_flag(controls_dir: Path, tmp_path: Path):
    png = controls_dir / "t5_text_on_shape.png"
    out = tmp_path / "grouped.svg"
    rc = cli.main(["trace", str(png), "-o", str(out), "--group-text"])
    assert rc == 0
    assert 'data-name="Text group"' in out.read_text()
