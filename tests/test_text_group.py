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


def test_group_outlined_text_bundles_tilted_and_arc_glyphs():
    import math
    # Tilted straight line (~-18 deg)
    tilted = [_glyph_node(i, 20 + i * 22, 100 - i * 7, w=12, h=20) for i in range(4)]
    tree_t, created_t = group_outlined_text([n for n, _ in tilted], [s for _, s in tilted], (240, 240))
    assert created_t == 1 and len(tree_t) == 1 and len(tree_t[0].children) == 4

    # Curved circular seal arc (6 glyphs around radius 110)
    arc = []
    for i, deg in enumerate([-130, -116, -102, -88, -74, -60]):
        rad = math.radians(deg)
        cx = int(160 + 110 * math.cos(rad))
        cy = int(170 + 110 * math.sin(rad))
        arc.append(_glyph_node(i, cx - 6, cy - 10, w=12, h=20))
    tree_a, created_a = group_outlined_text([n for n, _ in arc], [s for _, s in arc], (320, 320))
    assert created_a == 1 and len(tree_a) == 1 and len(tree_a[0].children) == 6


def test_web_build_config_supports_group_text():
    from plate.web import build_config
    assert build_config({"groupText": True}).group_text is True
    assert build_config({"group_text": True}).group_text is True
    assert build_config({}).group_text is False
