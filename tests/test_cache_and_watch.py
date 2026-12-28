"""Tests for opt-in stage-1 segmentation caching, ``plate watch``, and browser JPEG pre-decode glue."""
from __future__ import annotations

import io
import json
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from plate import cache, cli, pipeline, web
from plate.config import Config, load


def _make_sample_png(path: Path) -> Path:
    im = Image.new("RGBA", (96, 96), (245, 247, 250, 255))
    dr = ImageDraw.Draw(im)
    dr.rectangle((14, 18, 82, 78), fill=(28, 63, 148, 255))
    dr.ellipse((30, 28, 68, 66), fill=(235, 92, 64, 255))
    im.save(path, format="PNG")
    return path


def _make_sample_jpeg(path: Path, quality: int = 82) -> Path:
    im = Image.new("RGB", (120, 90), (252, 252, 252))
    dr = ImageDraw.Draw(im)
    dr.rectangle((16, 16, 104, 74), fill=(20, 44, 120))
    dr.polygon([(60, 24), (82, 64), (38, 64)], fill=(224, 62, 54))
    im.save(path, format="JPEG", quality=quality)
    return path


def test_segmentation_cache_miss_then_hit_is_bit_identical(tmp_path: Path):
    img_path = _make_sample_png(tmp_path / "icon.png")
    cdir = tmp_path / ".plate-cache"

    uncached = pipeline.run(img_path, Config())
    assert "cache_hit" not in uncached.stats

    cfg = Config(cache_dir=str(cdir))
    first = pipeline.run(img_path, cfg)
    assert first.stats["cache_hit"] is False
    assert first.svg == uncached.svg
    npz_files = list(cdir.glob("*.npz"))
    assert len(npz_files) == 1

    # Second run must hit the cache without calling segment() and emit identical SVG.
    with patch("plate.pipeline.segment", side_effect=AssertionError("segment() must not run on cache hit")):
        second = pipeline.run(img_path, cfg)
    assert second.stats["cache_hit"] is True
    assert second.svg == uncached.svg


def test_downstream_levers_reuse_cache_while_segment_levers_invalidate(tmp_path: Path):
    img_path = _make_sample_png(tmp_path / "icon.png")
    cdir = tmp_path / ".plate-cache"

    base = Config(cache_dir=str(cdir), simplify=0.6)
    r0 = pipeline.run(img_path, base)
    assert r0.stats["cache_hit"] is False

    # Changing a downstream trace/order lever reuses stage-1 segmentation.
    with patch("plate.pipeline.segment", side_effect=AssertionError("downstream lever should hit cache")):
        r1 = pipeline.run(img_path, base.merged(simplify=1.8, group_depth=1))
    assert r1.stats["cache_hit"] is True

    # Changing a segmentation lever produces a distinct key and misses cleanly.
    r2 = pipeline.run(img_path, base.merged(max_colors=4))
    assert r2.stats["cache_hit"] is False
    assert len(list(cdir.glob("*.npz"))) == 2


def test_corrupt_cache_entry_misses_gracefully_and_self_heals(tmp_path: Path):
    img_path = _make_sample_png(tmp_path / "icon.png")
    cdir = tmp_path / ".plate-cache"
    cdir.mkdir()
    cfg = Config(cache_dir=str(cdir))
    key = cache.segmentation_cache_key(img_path, cfg)
    bad_file = cdir / f"{key}.npz"
    bad_file.write_bytes(b"not a valid zip or numpy archive")

    healed = pipeline.run(img_path, cfg)
    assert healed.stats["cache_hit"] is False

    hit = pipeline.run(img_path, cfg)
    assert hit.stats["cache_hit"] is True
    assert hit.svg == healed.svg


def test_browser_predecoded_jpeg_png_matches_native_cli_byte_for_byte(tmp_path: Path):
    jpg_path = _make_sample_jpeg(tmp_path / "logo.jpeg", quality=78)
    cli_cfg = load("smooth", None, upscale=1.5)
    cli_res = pipeline.run(jpg_path, cli_cfg)

    # Simulate the browser worker decoding JPEG via native libjpeg-turbo into lossless PNG bytes.
    with Image.open(jpg_path) as decoded:
        buf = io.BytesIO()
        decoded.save(buf, format="PNG")
        predecoded_png = buf.getvalue()

    web_res = web.convert_bytes(
        predecoded_png,
        "logo.jpeg",
        {"preset": "smooth", "upscale": 1.5},
        source_is_jpeg=True,
    )
    assert web_res["svg"] == cli_res.svg


def test_cli_trace_cache_and_watch_incremental_passes(tmp_path: Path):
    in_dir = tmp_path / "incoming"
    out_dir = tmp_path / "svgs"
    cache_dir = in_dir / ".plate-cache"
    in_dir.mkdir()

    a_png = _make_sample_png(in_dir / "a.png")
    # Put a dummy image inside a dot-folder to ensure watch ignores hidden directories.
    hidden = in_dir / ".hidden"
    hidden.mkdir()
    _make_sample_png(hidden / "ignored.png")

    rc = cli.main(["watch", str(in_dir), "-o", str(out_dir), "--once", "--cache", str(cache_dir)])
    assert rc == 0
    assert (out_dir / "a.svg").is_file()
    assert not (out_dir / ".hidden" / "ignored.svg").exists()
    assert len(list(cache_dir.glob("*.npz"))) == 1

    # Direct watch_pass incremental test: unchanged -> 0 traced; sidecar edit -> 1 traced.
    cfg = Config(cache_dir=str(cache_dir))
    seen: dict[Path, tuple[int, int, int]] = {}
    traced1, failed1 = cli.watch_pass(in_dir, out_dir, cfg, seen)
    assert (traced1, failed1) == (1, 0)

    traced2, failed2 = cli.watch_pass(in_dir, out_dir, cfg, seen)
    assert (traced2, failed2) == (0, 0)

    # Sidecar .plate.json modification triggers a re-trace of a.png (hitting segmentation cache!).
    a_png.with_suffix(".plate.json").write_text(json.dumps({"simplify": 1.4}))
    traced3, failed3 = cli.watch_pass(in_dir, out_dir, cfg, seen)
    assert (traced3, failed3) == (1, 0)


def test_cli_trace_open_launches_viewer_without_failing(tmp_path: Path):
    src = _make_sample_png(tmp_path / "openme.png")
    dst = tmp_path / "openme.svg"
    with patch("subprocess.run") as mock_run:
        rc = cli.main(["trace", str(src), "-o", str(dst), "--open"])
    assert rc == 0
    assert dst.is_file()
    mock_run.assert_called_once()
    cmd = mock_run.call_args.args[0]
    assert str(dst) in cmd

