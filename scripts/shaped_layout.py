"""Measure OpenType-shaped runs with the local HarfBuzz library."""
import ctypes as C
import ctypes.util
import math
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


class _Info(C.Structure):
    _fields_ = [(name, C.c_uint32) for name in ("codepoint", "mask", "cluster", "var1", "var2")]


class _Position(C.Structure):
    _fields_ = [(name, C.c_int32) for name in ("x_advance", "y_advance", "x_offset", "y_offset", "var")]


class _Variation(C.Structure):
    _fields_ = [("tag", C.c_uint32), ("value", C.c_float)]


class _Extents(C.Structure):
    _fields_ = [(name, C.c_int32) for name in ("x_bearing", "y_bearing", "width", "height")]


@lru_cache(maxsize=1)
def harfbuzz():
    """Load the optional system library. Set PLATE_HARFBUZZ to override discovery."""
    names = [os.environ.get("PLATE_HARFBUZZ"), ctypes.util.find_library("harfbuzz"),
             "libharfbuzz.so.0", "libharfbuzz.dylib", "/opt/homebrew/lib/libharfbuzz.dylib",
             "/usr/local/lib/libharfbuzz.dylib", "harfbuzz.dll"]
    for name in filter(None, names):
        try:
            lib = C.CDLL(name)
            break
        except OSError:
            continue
    else:
        raise RuntimeError("HarfBuzz unavailable. Set PLATE_HARFBUZZ to its shared library path.")
    ptr, uint = C.c_void_p, C.c_uint
    signatures = {
        "hb_blob_create": (ptr, [C.c_char_p, uint, C.c_int, ptr, ptr]),
        "hb_blob_destroy": (None, [ptr]),
        "hb_face_create": (ptr, [ptr, uint]),
        "hb_face_destroy": (None, [ptr]),
        "hb_face_get_upem": (uint, [ptr]),
        "hb_font_create": (ptr, [ptr]),
        "hb_font_destroy": (None, [ptr]),
        "hb_ot_font_set_funcs": (None, [ptr]),
        "hb_font_set_scale": (None, [ptr, C.c_int, C.c_int]),
        "hb_font_set_variations": (None, [ptr, C.POINTER(_Variation), uint]),
        "hb_font_get_nominal_glyph": (C.c_int, [ptr, uint, C.POINTER(uint)]),
        "hb_font_get_glyph_extents": (C.c_int, [ptr, uint, C.POINTER(_Extents)]),
        "hb_buffer_create": (ptr, []),
        "hb_buffer_destroy": (None, [ptr]),
        "hb_buffer_add_utf8": (None, [ptr, C.c_char_p, C.c_int, uint, C.c_int]),
        "hb_buffer_guess_segment_properties": (None, [ptr]),
        "hb_shape": (None, [ptr, ptr, ptr, uint]),
        "hb_buffer_get_glyph_infos": (C.POINTER(_Info), [ptr, C.POINTER(uint)]),
        "hb_buffer_get_glyph_positions": (C.POINTER(_Position), [ptr, C.POINTER(uint)]),
    }
    for symbol, (result, args) in signatures.items():
        function = getattr(lib, symbol)
        function.restype, function.argtypes = result, args
    return lib


@dataclass(frozen=True)
class Glyph:
    glyph_id: int
    cluster: int
    x_advance: float
    y_advance: float
    x_offset: float
    y_offset: float


class Shaper:
    """A font instance. Use as a context manager to release native resources."""

    def __init__(self, path: Path, face_index=0):
        if face_index < 0:
            raise ValueError("Negative face index")
        self.lib = harfbuzz()
        data = Path(path).read_bytes()
        blob = self.lib.hb_blob_create(data, len(data), 0, None, None)
        face = self.lib.hb_face_create(blob, face_index)
        self.lib.hb_blob_destroy(blob)
        self.upem = self.lib.hb_face_get_upem(face)
        self.font = self.lib.hb_font_create(face)
        self.lib.hb_face_destroy(face)
        if not self.upem:
            self.close()
            raise ValueError("Invalid font units per em")
        self.lib.hb_ot_font_set_funcs(self.font)
        self.lib.hb_font_set_scale(self.font, self.upem, self.upem)

    def close(self):
        if self.font:
            self.lib.hb_font_destroy(self.font)
            self.font = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def set_axes(self, axes):
        if not self.font:
            raise ValueError("Font is closed")
        entries = []
        for tag, value in (axes or {}).items():
            if len(tag) != 4 or not tag.isascii() or not math.isfinite(value):
                raise ValueError("Invalid variation axis")
            entries.append(_Variation(int.from_bytes(tag.encode("ascii"), "big"), value))
        array = (_Variation * len(entries))(*entries) if entries else None
        self.lib.hb_font_set_variations(self.font, array, len(entries))

    def shape(self, text, axes=None):
        """Return glyph positions in em units. Clusters are UTF-8 byte offsets."""
        self.set_axes(axes)
        data = text.encode("utf-8")
        buf = self.lib.hb_buffer_create()
        try:
            self.lib.hb_buffer_add_utf8(buf, data, len(data), 0, len(data))
            self.lib.hb_buffer_guess_segment_properties(buf)
            self.lib.hb_shape(self.font, buf, None, 0)
            count = C.c_uint()
            infos = self.lib.hb_buffer_get_glyph_infos(buf, C.byref(count))
            positions = self.lib.hb_buffer_get_glyph_positions(buf, C.byref(count))
            return [Glyph(infos[i].codepoint, infos[i].cluster,
                          positions[i].x_advance/self.upem, positions[i].y_advance/self.upem,
                          positions[i].x_offset/self.upem, positions[i].y_offset/self.upem)
                    for i in range(count.value)]
        finally:
            self.lib.hb_buffer_destroy(buf)

    def width(self, text, axes=None):
        glyphs = self.shape(text, axes)
        if any(g.glyph_id == 0 for g in glyphs):
            raise ValueError("Text shaped to a missing glyph")
        return sum(g.x_advance for g in glyphs)

    def cap_height(self, axes=None):
        """Return the ink height of H in em units for cap-normalized comparison."""
        self.set_axes(axes)
        glyph, ext = C.c_uint(), _Extents()
        if (not self.lib.hb_font_get_nominal_glyph(self.font, ord("H"), C.byref(glyph))
                or not self.lib.hb_font_get_glyph_extents(self.font, glyph, C.byref(ext))
                or ext.height == 0):
            raise ValueError("No usable H cap height")
        return abs(ext.height)/self.upem
