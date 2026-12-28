"""Rasterize HarfBuzz glyph positions with the local FreeType library."""
import ctypes as C
import ctypes.util
import math
import os
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from scripts.fit_variable_space import axes as font_axes


class _Generic(C.Structure):
    _fields_ = [("data", C.c_void_p), ("finalizer", C.c_void_p)]


class _Box(C.Structure):
    _fields_ = [(n, C.c_long) for n in ("x_min", "y_min", "x_max", "y_max")]


class _Vector(C.Structure):
    _fields_ = [("x", C.c_long), ("y", C.c_long)]


class _Bitmap(C.Structure):
    _fields_ = [("rows", C.c_uint), ("width", C.c_uint), ("pitch", C.c_int),
                ("buffer", C.POINTER(C.c_ubyte)), ("num_grays", C.c_ushort),
                ("pixel_mode", C.c_ubyte), ("palette_mode", C.c_ubyte), ("palette", C.c_void_p)]


class _Metrics(C.Structure):
    _fields_ = [(n, C.c_long) for n in ("width", "height", "hori_bearing_x", "hori_bearing_y",
                                       "hori_advance", "vert_bearing_x", "vert_bearing_y", "vert_advance")]


class _Slot(C.Structure):
    _fields_ = [("library", C.c_void_p), ("face", C.c_void_p), ("next", C.c_void_p),
                ("glyph_index", C.c_uint), ("generic", _Generic), ("metrics", _Metrics),
                ("linear_hori", C.c_long), ("linear_vert", C.c_long), ("advance", _Vector),
                ("format", C.c_uint32), ("bitmap", _Bitmap), ("bitmap_left", C.c_int),
                ("bitmap_top", C.c_int)]


class _Face(C.Structure):
    _fields_ = [(n, C.c_long) for n in ("num_faces", "face_index", "face_flags", "style_flags", "num_glyphs")] + [
        ("family_name", C.c_char_p), ("style_name", C.c_char_p), ("num_fixed_sizes", C.c_int),
        ("available_sizes", C.c_void_p), ("num_charmaps", C.c_int), ("charmaps", C.c_void_p),
        ("generic", _Generic), ("bbox", _Box), ("units_per_em", C.c_ushort),
        *[(n, C.c_short) for n in ("ascender", "descender", "height", "max_advance_width",
                                  "max_advance_height", "underline_position", "underline_thickness")],
        ("glyph", C.POINTER(_Slot))]


@lru_cache(maxsize=1)
def freetype():
    names = [os.environ.get("PLATE_FREETYPE"), ctypes.util.find_library("freetype"),
             "libfreetype.so.6", "libfreetype.dylib", "/opt/homebrew/lib/libfreetype.dylib",
             "/usr/local/lib/libfreetype.dylib", "freetype.dll"]
    for name in filter(None, names):
        try:
            lib = C.CDLL(name)
            break
        except OSError:
            continue
    else:
        raise RuntimeError("FreeType unavailable. Set PLATE_FREETYPE to its shared library path.")
    ptr = C.c_void_p
    signatures = {
        "FT_Init_FreeType": [C.POINTER(ptr)],
        "FT_New_Face": [ptr, C.c_char_p, C.c_long, C.POINTER(C.POINTER(_Face))],
        "FT_Done_Face": [C.POINTER(_Face)],
        "FT_Set_Pixel_Sizes": [C.POINTER(_Face), C.c_uint, C.c_uint],
        "FT_Load_Glyph": [C.POINTER(_Face), C.c_uint, C.c_int32],
        "FT_Set_Var_Design_Coordinates": [C.POINTER(_Face), C.c_uint, C.POINTER(C.c_long)],
    }
    for symbol, args in signatures.items():
        function = getattr(lib, symbol)
        function.restype, function.argtypes = C.c_int, args
    library = ptr()
    if lib.FT_Init_FreeType(C.byref(library)):
        raise RuntimeError("Cannot initialize FreeType")
    return lib, library


class Rasterizer:
    def __init__(self, path: Path, face_index=0, size=200):
        self.lib, library = freetype()
        self.face = C.POINTER(_Face)()
        self.size = size
        self.axes = font_axes(path) if face_index == 0 else []
        if self.lib.FT_New_Face(library, os.fsencode(path), face_index, C.byref(self.face)):
            raise ValueError("Cannot open FreeType face")
        if self.lib.FT_Set_Pixel_Sizes(self.face, 0, size):
            self.close()
            raise ValueError("Cannot set FreeType size")

    def close(self):
        if self.face:
            self.lib.FT_Done_Face(self.face)
            self.face = C.POINTER(_Face)()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def render(self, shaper, text, values, tracking_em=0.):
        if not self.face:
            raise ValueError("FreeType face is closed")
        if self.axes:
            coords = [round(values.get(tag, default)*65536) for tag, _, default, _ in self.axes]
            array = (C.c_long * len(coords))(*coords)
            if self.lib.FT_Set_Var_Design_Coordinates(self.face, len(coords), array):
                raise ValueError("Cannot set FreeType variations")
        elif values:
            raise ValueError("Variation axes unavailable for this face")
        glyphs = shaper.shape(text, values)
        if any(g.glyph_id == 0 for g in glyphs):
            raise ValueError("Text shaped to a missing glyph")
        pieces, pen_x, pen_y = [], 0., 0.
        for glyph in glyphs:
            # Render unhinted outlines at high resolution before normalization.
            if self.lib.FT_Load_Glyph(self.face, glyph.glyph_id, 2 | 4 | 8):
                raise ValueError("Cannot rasterize glyph")
            slot = self.face.contents.glyph.contents
            bitmap = slot.bitmap
            if bitmap.width and bitmap.rows:
                if bitmap.pixel_mode != 2:
                    raise ValueError("Expected grayscale FreeType bitmap")
                address = C.cast(bitmap.buffer, C.c_void_p).value
                pixels = np.stack([np.frombuffer(C.string_at(address + row*bitmap.pitch, abs(bitmap.pitch)),
                                                np.uint8)[:bitmap.width] for row in range(bitmap.rows)])
                x = round((pen_x + glyph.x_offset)*self.size) + slot.bitmap_left
                y = -round((pen_y + glyph.y_offset)*self.size) - slot.bitmap_top
                pieces.append((x, y, pixels))
            pen_x += glyph.x_advance + tracking_em
            pen_y += glyph.y_advance
        if not pieces:
            raise ValueError("Text rendered no ink")
        left, top = min(x for x, _, _ in pieces), min(y for _, y, _ in pieces)
        right = max(x+p.shape[1] for x, _, p in pieces)
        bottom = max(y+p.shape[0] for _, y, p in pieces)
        image = np.zeros((bottom-top, right-left), np.uint8)
        for x, y, pixels in pieces:
            region = image[y-top:y-top+pixels.shape[0], x-left:x-left+pixels.shape[1]]
            np.maximum(region, pixels, out=region)
        scale = 50 / (shaper.cap_height(values)*self.size)
        matrix = np.array([[scale, 0, 0], [0, scale, 84 + top*scale]], np.float32)
        image = cv2.warpAffine(image, matrix, (max(1, math.ceil(image.shape[1]*scale)+2), 128),
                               flags=cv2.INTER_AREA)
        xs = np.flatnonzero((image >= 80).any(axis=0))
        if not len(xs):
            raise ValueError("Text rendered no visible ink")
        return image[:, xs[0]:xs[-1]+1]
