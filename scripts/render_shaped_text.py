"""Render a single directional text run with HarfBuzz and FreeType."""
from pathlib import Path

import numpy as np


def render_shaped(path: Path, text: str, size: int = 72) -> np.ndarray:
    import freetype
    import uharfbuzz as hb

    face = freetype.Face(str(path))
    face.set_pixel_sizes(0, size)
    font = hb.Font(hb.Face(path.read_bytes()))
    font.scale = (size * 64, size * 64)
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    pen_x = pen_y = 0
    glyphs = []
    for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions):
        if info.codepoint == 0:
            raise ValueError("Text shaped to a missing glyph")
        face.load_glyph(info.codepoint, freetype.FT_LOAD_RENDER | freetype.FT_LOAD_TARGET_NORMAL)
        slot, bitmap = face.glyph, face.glyph.bitmap
        if bitmap.width and bitmap.rows:
            pitch = abs(bitmap.pitch)
            pixels = np.frombuffer(bytes(bitmap.buffer), np.uint8).reshape(bitmap.rows, pitch)
            if bitmap.pitch < 0:
                pixels = pixels[::-1]
            pixels = pixels[:, :bitmap.width].copy()
            x = round((pen_x + pos.x_offset) / 64) + slot.bitmap_left
            y = -round((pen_y + pos.y_offset) / 64) - slot.bitmap_top
            glyphs.append((x, y, pixels))
        pen_x += pos.x_advance
        pen_y += pos.y_advance
    if not glyphs:
        raise ValueError("Text rendered no ink")
    left = min(x for x, _, _ in glyphs)
    top = min(y for _, y, _ in glyphs)
    right = max(x + pixels.shape[1] for x, _, pixels in glyphs)
    bottom = max(y + pixels.shape[0] for _, y, pixels in glyphs)
    image = np.full((bottom - top + 24, right - left + 24), 255, np.uint8)
    for x, y, pixels in glyphs:
        x, y = x - left + 12, y - top + 12
        area = image[y:y + pixels.shape[0], x:x + pixels.shape[1]]
        np.minimum(area, 255 - pixels, out=area)
    return image


if __name__ == "__main__":
    import io
    import sys

    output = io.BytesIO()
    np.save(output, render_shaped(Path(sys.argv[1]), sys.argv[2]), allow_pickle=False)
    sys.stdout.buffer.write(output.getvalue())
