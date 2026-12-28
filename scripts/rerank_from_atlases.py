"""Rerank FontID candidates by compositing recognized text from raster glyph atlases.

Works directly from segmented atlas PNG + JSON files (``A-Z``, ``a-z``, ``0-9``)
without needing proprietary ``.ttf`` / ``.otf`` font files or generating draft fonts.

Outputs stay local; Adobe-derived indexes and atlases remain private until cleared.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import json
from pathlib import Path
import re
import time
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from scripts.bench_fontid_robustness import normalize as normalize_name
from scripts.bench_fontid_text_rerank import ink_bounds

DEFAULT_CANONICAL = (192, 32)
DEFAULT_CHAR_CANONICAL = (32, 32)
DEFAULT_TRACKING = (-0.06, -0.02, 0.0, 0.04, 0.08, 0.14, 0.22, 0.32, 0.44)
DEFAULT_ASPECT_PENALTY = 0.15


def norm_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


@dataclass(frozen=True)
class AtlasRef:
    atlas_dir: Path
    key: str
    slug: str
    family_name: str
    style_name: str
    foundry: str


class AtlasFont:
    """Lazy wrapper around one ``<key>.json`` + ``<key>.g.png`` glyph atlas."""

    def __init__(self, ref: AtlasRef):
        self.ref = ref
        self._meta: Optional[dict] = None
        self._strip: Optional[np.ndarray] = None
        self._glyphs: Optional[Dict[str, Tuple[np.ndarray, int, int, float]]] = None

    @property
    def base_path(self) -> Path:
        return self.ref.atlas_dir / "atlas" / self.ref.key

    def _ensure_loaded(self) -> None:
        if self._meta is not None:
            return
        meta_path = Path(str(self.base_path) + ".json")
        img_path = Path(str(self.base_path) + ".g.png")
        meta = json.loads(meta_path.read_text())
        with Image.open(img_path) as im:
            strip = np.asarray(im.convert("L"))
        band = meta["band"]
        h = int(band["h"])
        glyphs: Dict[str, Tuple[np.ndarray, int, int, float]] = {}
        for entry in meta.get("glyphs", []):
            ch = entry.get("c", "")
            if len(ch) != 1:
                continue
            x0 = max(0, int(entry["x0"]))
            x1 = min(strip.shape[1], int(entry["x1"]))
            if x1 <= x0:
                continue
            sl = strip[:h, x0:x1]
            # Trim horizontal empty margins only so vertical baseline stays exact.
            ink_cols = np.where((sl < 220).any(axis=0))[0]
            if len(ink_cols) == 0:
                continue
            c0 = int(ink_cols[0])
            c1 = int(ink_cols[-1]) + 1
            crop = sl[:, c0:c1]
            gap = float(entry["gap"]) if entry.get("gap") is not None else float(meta.get("track") or 0.0)
            glyphs[ch] = (crop, c0, sl.shape[1] - c1, gap)
        self._meta = meta
        self._strip = strip
        self._glyphs = glyphs

    @property
    def band(self) -> dict:
        self._ensure_loaded()
        assert self._meta is not None
        return self._meta["band"]

    @property
    def track(self) -> float:
        self._ensure_loaded()
        assert self._meta is not None
        val = self._meta.get("track")
        return float(val) if val is not None else float(self.band.get("cap", 50)) * 0.12

    @property
    def space(self) -> float:
        self._ensure_loaded()
        assert self._meta is not None
        val = self._meta.get("space")
        return float(val) if val is not None else float(self.band.get("cap", 50)) * 0.55

    @property
    def glyphs(self) -> Dict[str, Tuple[np.ndarray, int, int, float]]:
        self._ensure_loaded()
        assert self._glyphs is not None
        return self._glyphs

    def has_char(self, ch: str) -> bool:
        return ch in self.glyphs

    def coverage(self, text: str) -> float:
        needed = [c for c in text if c.isalnum()]
        if not needed:
            return 0.0
        present = sum(1 for c in needed if c in self.glyphs)
        return present / len(needed)


def load_atlas_index(atlas_dirs: Sequence[Path]) -> Dict[str, AtlasRef]:
    """Build lookups keyed by ``slug|style_name``, normalized style, and key."""
    by_exact: Dict[Tuple[str, str], AtlasRef] = {}
    by_norm_style: Dict[str, AtlasRef] = {}
    by_norm_pair: Dict[Tuple[str, str], AtlasRef] = {}
    by_key: Dict[str, AtlasRef] = {}
    for d in atlas_dirs:
        csv_path = d / "index.csv"
        if not csv_path.exists():
            continue
        with csv_path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if str(row.get("glyph_ok", "1")) != "1":
                    continue
                ref = AtlasRef(
                    atlas_dir=d,
                    key=row["key"],
                    slug=row.get("slug", ""),
                    family_name=row.get("family_name", ""),
                    style_name=row.get("style_name", ""),
                    foundry=row.get("foundry", ""),
                )
                by_key.setdefault(ref.key, ref)
                by_exact.setdefault((ref.slug, ref.style_name), ref)
                by_norm_pair.setdefault((norm_key(ref.family_name), norm_key(ref.style_name)), ref)
                by_norm_style.setdefault(norm_key(ref.style_name), ref)
    return {
        "exact": by_exact,
        "pair": by_norm_pair,
        "style": by_norm_style,
        "key": by_key,
    }


def resolve_atlas(atlas_lookup: dict, style_entry: dict) -> Optional[AtlasRef]:
    """Map an ``index.json`` style dict to an ``AtlasRef`` if available."""
    slug = style_entry.get("slug", "")
    fam = style_entry.get("family_name", "")
    sty = style_entry.get("style_name", "")
    ref = atlas_lookup["exact"].get((slug, sty))
    if ref is not None:
        return ref
    ref = atlas_lookup["pair"].get((norm_key(fam), norm_key(sty)))
    if ref is not None:
        return ref
    return atlas_lookup["style"].get(norm_key(sty))


def _resolve_char(atlas: AtlasFont, ch: str) -> Optional[Tuple[np.ndarray, int, int, float]]:
    if ch in atlas.glyphs:
        return atlas.glyphs[ch]
    # Small fallback for case-only gaps (e.g., all-caps display faces).
    if ch.islower() and ch.upper() in atlas.glyphs:
        return atlas.glyphs[ch.upper()]
    if ch.isupper() and ch.lower() in atlas.glyphs:
        return atlas.glyphs[ch.lower()]
    return None


def composite_word(
    atlas: AtlasFont,
    text: str,
    tracking: float = 0.0,
    space_scale: float = 1.0,
    use_measured_gap: bool = False,
) -> Optional[Tuple[np.ndarray, List[Tuple[str, int, int]]]]:
    """Composite ``text`` from ``atlas`` on a shared baseline.

    Returns ``(gray_uint8, glyph_boxes)`` where each box is ``(char, x0, x1)``
    on the returned canvas, or ``None`` if no glyphs are available.
    """
    band = atlas.band
    h = int(band["h"])
    cap = max(8.0, float(band.get("cap") or 50.0))
    base_gap = max(0.0, atlas.track)
    extra_gap = tracking * cap
    space_adv = max(4.0, atlas.space * space_scale + extra_gap)
    punct_adv = max(2.0, cap * 0.22)

    pieces: List[Tuple[str, Optional[np.ndarray], float]] = []
    alnum_found = 0
    for idx, ch in enumerate(text):
        if ch.isspace():
            pieces.append((ch, None, space_adv))
            continue
        glyph = _resolve_char(atlas, ch)
        if glyph is None:
            # Keep proportional spacer for punctuation missing from A-Z/a-z/0-9 atlases.
            if ch in ".,;:'\"!?-":
                pieces.append((ch, None, punct_adv + max(0.0, extra_gap * 0.25)))
            continue
        crop, _lpad, _rpad, g_gap = glyph
        alnum_found += 1
        step = (0.5 * (g_gap + base_gap) if use_measured_gap else base_gap) + extra_gap
        pieces.append((ch, crop, step))

    if alnum_found == 0:
        return None

    # Drop trailing gap after the last rendered piece.
    pad = max(4, round(cap * 0.15))
    cursor = float(pad)
    placements: List[Tuple[str, np.ndarray, int]] = []
    for idx, (ch, crop, step) in enumerate(pieces):
        if crop is None:
            cursor += step
            continue
        x0 = max(0, int(round(cursor)))
        placements.append((ch, crop, x0))
        is_last_glyph = all(p[1] is None for p in pieces[idx + 1:])
        next_is_space = idx + 1 < len(pieces) and pieces[idx + 1][0].isspace()
        if is_last_glyph:
            cursor += crop.shape[1]
        elif next_is_space:
            cursor += crop.shape[1]
        else:
            cursor = max(float(x0 + 1), cursor + crop.shape[1] + max(-crop.shape[1] * 0.25, step))

    width = int(np.ceil(cursor)) + pad
    if width < 4:
        return None
    canvas = np.full((h, width), 255, dtype=np.uint8)
    boxes: List[Tuple[str, int, int]] = []
    for ch, crop, x0 in placements:
        x1 = min(width, x0 + crop.shape[1])
        seg = crop[:, :x1 - x0]
        # Darken-blend so slight negative tracking never overwrites ink with white.
        canvas[:, x0:x1] = np.minimum(canvas[:, x0:x1], seg)
        boxes.append((ch, x0, x1))
    return canvas, boxes


def normalize_word(gray: np.ndarray, size: Tuple[int, int] = DEFAULT_CANONICAL) -> Optional[Tuple[np.ndarray, np.ndarray, float]]:
    """Return ``(ncc_img, soft_img, aspect_ratio)`` for an ink-cropped word."""
    crop = ink_bounds(gray)
    if crop is None:
        return None
    h, w = crop.shape
    ink = (255.0 - crop.astype(np.float32)) / 255.0
    interp = cv2.INTER_AREA if w >= size[0] else cv2.INTER_LINEAR
    resized = cv2.resize(ink, size, interpolation=interp)

    centered = resized - float(resized.mean())
    norm = float(np.linalg.norm(centered))
    if norm < 1e-8:
        return None
    ncc_img = centered / norm

    soft = cv2.GaussianBlur(resized, (0, 0), sigmaX=1.2, sigmaY=1.0)
    soft_c = soft - float(soft.mean())
    soft_n = float(np.linalg.norm(soft_c))
    soft_img = soft_c / soft_n if soft_n > 1e-8 else ncc_img
    return ncc_img, soft_img, float(w) / float(max(1, h))


def _max_shift_corr(a: np.ndarray, b: np.ndarray, dys: Sequence[int] = (-1, 0, 1), dxs: Sequence[int] = (-2, 0, 2)) -> float:
    best = -float("inf")
    for dy in dys:
        for dx in dxs:
            shifted = np.roll(b, (dy, dx), axis=(0, 1))
            val = float(np.sum(a * shifted))
            if val > best:
                best = val
    return best


def score_word_pair(
    query: Tuple[np.ndarray, np.ndarray, float],
    candidate: Tuple[np.ndarray, np.ndarray, float],
    aspect_penalty: float = DEFAULT_ASPECT_PENALTY,
    soft_weight: float = 0.25,
) -> Dict[str, float]:
    qa, qsoft, qar = query
    ca, csoft, car = candidate
    ncc = _max_shift_corr(qa, ca)
    soft = _max_shift_corr(qsoft, csoft, dys=(-1, 0, 1), dxs=(-2, -1, 0, 1, 2))
    aspect_err = abs(float(np.log(max(qar, 1e-6) / max(car, 1e-6))))
    combined = (1.0 - soft_weight) * ncc + soft_weight * soft - aspect_penalty * aspect_err
    return {
        "ncc": ncc,
        "soft": soft,
        "aspect_err": aspect_err,
        "score": combined,
    }


def segment_word_columns(gray: np.ndarray, expected_chars: int) -> Optional[List[Tuple[int, int]]]:
    """Return horizontal ``(x0, x1)`` glyph spans if cleanly separable and count matches."""
    crop = ink_bounds(gray)
    if crop is None or expected_chars <= 0:
        return None
    col_ink = (crop < 200).sum(axis=0) > 0
    edges = np.diff(np.r_[0, col_ink.astype(np.int8), 0])
    starts = np.where(edges == 1)[0]
    ends = np.where(edges == -1)[0]
    spans = [(int(s), int(e)) for s, e in zip(starts, ends) if e - s >= 2]
    if len(spans) != expected_chars:
        return None
    return spans


def _normalize_glyph(crop: np.ndarray, size: Tuple[int, int] = DEFAULT_CHAR_CANONICAL) -> Optional[Tuple[np.ndarray, float]]:
    if crop.ndim != 2 or min(crop.shape) < 2:
        return None
    ys, xs = np.where(crop < 210)
    if len(xs) == 0:
        return None
    tight = crop[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = tight.shape
    ink = (255.0 - tight.astype(np.float32)) / 255.0
    interp = cv2.INTER_AREA if max(h, w) >= max(size) else cv2.INTER_LINEAR
    resized = cv2.resize(ink, size, interpolation=interp)
    soft = cv2.GaussianBlur(resized, (0, 0), sigmaX=0.8, sigmaY=0.8)
    c = soft - float(soft.mean())
    n = float(np.linalg.norm(c))
    if n < 1e-8:
        return None
    return c / n, float(w) / float(max(1, h))


def score_per_glyph(
    query_crop: np.ndarray,
    spans: List[Tuple[int, int]],
    text_chars: List[str],
    atlas: AtlasFont,
) -> Optional[Dict[str, float]]:
    """Compare each segmented character directly against its atlas glyph.

    Immune to tracking/kerning/space-width differences when letters don't touch.
    """
    if len(spans) != len(text_chars) or not spans:
        return None
    corrs: List[float] = []
    ar_errs: List[float] = []
    for (x0, x1), ch in zip(spans, text_chars):
        glyph = _resolve_char(atlas, ch)
        if glyph is None:
            continue
        q = _normalize_glyph(query_crop[:, x0:x1])
        c = _normalize_glyph(glyph[0])
        if q is None or c is None:
            continue
        qa, qar = q
        ca, car = c
        corr = _max_shift_corr(qa, ca, dys=(-1, 0, 1), dxs=(-1, 0, 1))
        ar_err = abs(float(np.log(max(qar, 1e-6) / max(car, 1e-6))))
        corrs.append(corr)
        ar_errs.append(ar_err)
    if len(corrs) < max(2, len(text_chars) // 2):
        return None
    mean_corr = float(np.mean(corrs))
    mean_ar = float(np.mean(ar_errs))
    return {
        "char_corr": mean_corr,
        "char_ar_err": mean_ar,
        "char_score": mean_corr - 0.18 * mean_ar,
        "char_count": len(corrs),
    }


def _canonical_size(text: str) -> Tuple[int, int]:
    """Scale canonical width for long lines so narrow letters don't crush to <5px."""
    n = max(1, len(text.strip()))
    w = min(512, max(DEFAULT_CANONICAL[0], n * 14))
    return (w, DEFAULT_CANONICAL[1])


def _split_touching_spans(
    crop: np.ndarray,
    spans: List[Tuple[int, int]],
    target_count: int,
) -> Optional[List[Tuple[int, int]]]:
    """Split over-wide touching kerning pairs (e.g. LA, VO, TI, rn) at deep ink valleys."""
    need = target_count - len(spans)
    if need <= 0 or not spans or need > max(3, target_count // 2):
        return None
    col_mass = np.maximum(0.0, 220.0 - crop.astype(np.float32)).sum(axis=0)
    work = list(spans)
    for _ in range(need):
        widths = [e - s for s, e in work]
        med_w = max(3.0, float(np.median(widths)))
        best_score = -1.0
        best_idx = -1
        best_x = -1
        for idx, (x0, x1) in enumerate(work):
            w = x1 - x0
            if w < 6:
                continue
            margin = max(2, int(round(0.18 * w)))
            if x0 + margin >= x1 - margin:
                continue
            for x in range(x0 + margin, x1 - margin):
                lp = float(col_mass[x0:x].max())
                rp = float(col_mass[x + 1:x1].max())
                denom = min(lp, rp)
                if denom <= 1e-4:
                    continue
                ratio = float(col_mass[x]) / denom
                if ratio > 0.65:
                    continue
                score = (w / med_w) * (1.0 - ratio)
                if score > best_score:
                    best_score = score
                    best_idx = idx
                    best_x = x
        if best_idx < 0:
            return None
        s0, e0 = work[best_idx]
        right_start = best_x + 1 if col_mass[best_x] <= 1e-4 and best_x + 1 < e0 else best_x
        work = work[:best_idx] + [(s0, best_x), (right_start, e0)] + work[best_idx + 1:]
    return work if len(work) == target_count else None


def _extract_alnum_spans(
    crop: np.ndarray,
    text: str,
) -> Tuple[Optional[List[Tuple[int, int]]], List[str]]:
    """Return horizontal spans aligned to ``isalnum()`` characters, ignoring dots/periods.

    Falls back to stricter ink thresholds when low-res anti-aliasing / JPEG bleed
    bridges 1px gaps, and finally splits up to a few touching kerning pairs at deep
    vertical-ink valleys.
    """
    alnum_chars = [c for c in text if c.isalnum()]
    if not alnum_chars:
        return None, []
    attempts = ((200, 2), (170, 2), (145, 1), (120, 1), (95, 1))
    valley_seed: Optional[List[Tuple[int, int]]] = None
    for thresh, min_w in attempts:
        col_ink = (crop < thresh).sum(axis=0) > 0
        edges = np.diff(np.r_[0, col_ink.astype(np.int8), 0])
        starts = np.where(edges == 1)[0]
        ends = np.where(edges == -1)[0]
        raw = [(int(s), int(e)) for s, e in zip(starts, ends) if e - s >= min_w]
        if len(raw) == len(alnum_chars):
            return raw, alnum_chars
        # If punctuation is present in text, drop very short blobs (periods/commas/dots).
        heights = []
        for x0, x1 in raw:
            ys = np.where(crop[:, x0:x1] < thresh)[0]
            heights.append(int(ys.max() - ys.min() + 1) if len(ys) else 0)
        if not heights:
            continue
        med_h = float(np.median(heights))
        filtered = [sp for sp, hh in zip(raw, heights) if hh >= 0.45 * med_h]
        if len(filtered) == len(alnum_chars):
            return filtered, alnum_chars
        if thresh in (200, 170) and 0 < len(filtered) < len(alnum_chars):
            if valley_seed is None or len(filtered) > len(valley_seed):
                valley_seed = filtered
    if valley_seed is not None:
        split = _split_touching_spans(crop, valley_seed, len(alnum_chars))
        if split is not None:
            return split, alnum_chars
    return None, []


def fit_atlas_to_query(
    query_gray: np.ndarray,
    text: str,
    atlas: AtlasFont,
    tracking_grid: Sequence[float] = DEFAULT_TRACKING,
    aspect_penalty: float = DEFAULT_ASPECT_PENALTY,
    soft_weight: float = 0.25,
    char_weight: float = 0.35,
    query_norm: Optional[Tuple[np.ndarray, np.ndarray, float]] = None,
    query_crop: Optional[np.ndarray] = None,
    query_spans: Optional[List[Tuple[int, int]]] = None,
    refine_tracking: bool = True,
) -> Optional[dict]:
    """Fit ``atlas`` to ``query_gray`` for ``text`` over a coarse-to-fine tracking grid."""
    cov = atlas.coverage(text)
    if cov < 0.6:
        return None
    canon_size = _canonical_size(text)
    if query_norm is None:
        query_norm = normalize_word(query_gray, size=canon_size)
    if query_norm is None:
        return None

    def eval_tracking(tr: float, sp: float = 1.0) -> Optional[dict]:
        comp = composite_word(atlas, text, tracking=tr, space_scale=sp)
        if comp is None:
            return None
        cand_gray, _boxes = comp
        cand_norm = normalize_word(cand_gray, size=canon_size)
        if cand_norm is None:
            return None
        s = score_word_pair(query_norm, cand_norm, aspect_penalty=aspect_penalty, soft_weight=soft_weight)
        return {
            "word_score": s["score"],
            "ncc": s["ncc"],
            "soft": s["soft"],
            "aspect_err": s["aspect_err"],
            "tracking": float(tr),
            "space_scale": float(sp),
            "coverage": float(cov),
            "canvas": cand_gray,
        }

    best = None
    for tr in tracking_grid:
        cand = eval_tracking(tr)
        if cand is not None and (best is None or cand["word_score"] > best["word_score"]):
            best = cand
    if best is None:
        return None

    if refine_tracking:
        base_tr = best["tracking"]
        for delta in (-0.05, -0.03, -0.015, 0.015, 0.03, 0.05):
            cand = eval_tracking(round(base_tr + delta, 4))
            if cand is not None and cand["word_score"] > best["word_score"]:
                best = cand
        # Multi-word lines often use non-default word spacing; sweep space_scale once around best tracking.
        if " " in text.strip():
            best_tr = best["tracking"]
            for sp in (0.65, 0.82, 1.25, 1.55, 1.9):
                cand = eval_tracking(best_tr, sp=sp)
                if cand is not None and cand["word_score"] > best["word_score"]:
                    best = cand

    if query_crop is None:
        query_crop = ink_bounds(query_gray)
    char_info = None
    if query_crop is not None:
        if query_spans is not None:
            text_chars = [c for c in text if not c.isspace()]
            if len(query_spans) == len(text_chars) and all(c.isalnum() for c in text_chars):
                char_info = score_per_glyph(query_crop, query_spans, text_chars, atlas)
            else:
                alnum_spans, alnum_chars = _extract_alnum_spans(query_crop, text)
                if alnum_spans is not None:
                    char_info = score_per_glyph(query_crop, alnum_spans, alnum_chars, atlas)
        else:
            alnum_spans, alnum_chars = _extract_alnum_spans(query_crop, text)
            if alnum_spans is not None:
                char_info = score_per_glyph(query_crop, alnum_spans, alnum_chars, atlas)

    if char_info is not None:
        best["char_score"] = char_info["char_score"]
        best["char_corr"] = char_info["char_corr"]
        best["char_ar_err"] = char_info["char_ar_err"]
        best["char_count"] = char_info["char_count"]
        best["score"] = (1.0 - char_weight) * best["word_score"] + char_weight * char_info["char_score"]
    else:
        best["char_score"] = None
        best["char_corr"] = None
        best["char_ar_err"] = None
        best["char_count"] = 0
        best["score"] = best["word_score"]
    return best


def render_overlay(query_gray: np.ndarray, candidate_gray: np.ndarray, width: int = 420, height: int = 72) -> Image.Image:
    """Overlay source ink (red/magenta) and atlas-composited candidate ink (blue/cyan)."""
    q = ink_bounds(query_gray)
    c = ink_bounds(candidate_gray)
    if q is None or c is None:
        return Image.new("RGB", (width, height), "white")

    def fit_box(img: np.ndarray) -> np.ndarray:
        ih, iw = img.shape
        scale = min((width - 8) / max(1, iw), (height - 8) / max(1, ih))
        nw = max(2, int(round(iw * scale)))
        nh = max(2, int(round(ih * scale)))
        res = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        canvas = np.full((height, width), 255, dtype=np.uint8)
        y0 = (height - nh) // 2
        x0 = (width - nw) // 2
        canvas[y0:y0 + nh, x0:x0 + nw] = res
        return canvas

    qf = (255.0 - fit_box(q).astype(np.float32)) / 255.0
    cf = (255.0 - fit_box(c).astype(np.float32)) / 255.0
    # Source = warm coral/red, candidate = cyan/blue, overlap = dark slate.
    rgb = np.ones((height, width, 3), dtype=np.float32)
    rgb[:, :, 0] -= cf * 0.90 + qf * 0.10
    rgb[:, :, 1] -= cf * 0.35 + qf * 0.78
    rgb[:, :, 2] -= cf * 0.05 + qf * 0.85
    return Image.fromarray(np.clip(rgb * 255.0, 0, 255).astype(np.uint8), mode="RGB")


def render_comparison_sheet(panels: Sequence[Tuple[str, np.ndarray, List[dict]]], out_path: Path) -> None:
    """Save a visual comparison sheet with source crop, top fits, and pixel overlays."""
    row_h = 128
    top_pad = 24
    cols = 4  # up to 4 top fits per row
    col_w = 320
    sheet_w = 24 + cols * col_w
    sheet_h = 28 + len(panels) * (row_h + 76)
    sheet = Image.new("RGB", (sheet_w, max(120, sheet_h)), "white")
    draw = ImageDraw.Draw(sheet)

    y = 10
    for label, source_gray, entries in panels:
        draw.text((12, y), f"{label}  (source=red, atlas fit=blue, overlap=dark)", fill=(20, 20, 20))
        y += 18
        src_crop = ink_bounds(source_gray)
        if src_crop is not None:
            sim = Image.fromarray(src_crop).convert("RGB")
            sim.thumbnail((520, 44))
            sheet.paste(sim, (12, y))
        y += 50
        for j, entry in enumerate(entries[:cols]):
            x = 12 + j * col_w
            src_tag = entry.get("source", "")
            char_str = f" c={entry['char_score']:.2f}" if entry.get("char_score") is not None else ""
            fam = entry.get("family_name", "")
            sty = entry["style_name"]
            disp_name = sty if (not fam or norm_key(sty).startswith(norm_key(fam))) else f"{fam} / {sty}"
            title = f"#{j+1} {disp_name[:34]} [{src_tag[:5]}]"
            sp_str = f" sp={entry['space_scale']:.2f}" if entry.get("space_scale", 1.0) != 1.0 else ""
            stats = f"emb#{entry.get('embedding_rank','?')} fit={entry['score']:.3f}{char_str} tr={entry['tracking']:+.2f}{sp_str}"
            draw.text((x, y), title, fill=(10, 10, 10))
            draw.text((x, y + 13), stats, fill=(80, 80, 80))
            ov = render_overlay(source_gray, entry["canvas"], width=col_w - 14, height=72)
            sheet.paste(ov, (x, y + 29))
        y += row_h + 8
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def embed_query(session, gray: np.ndarray) -> np.ndarray:
    from scripts.train_fontid_lowres_pilot import windows

    batch = windows(gray).astype(np.float32) / 127.5 - 1.0
    v = session.run(["embedding"], {"image": batch})[0].mean(0)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def select_fused_shortlist(
    order: np.ndarray,
    styles: Sequence[dict],
    atlas_lookup: dict,
    shortlist: int,
    per_family: int = 2,
    desc_cache: Optional[dict] = None,
    query_crop: Optional[np.ndarray] = None,
    query_spans: Optional[Sequence[Tuple[int, int]]] = None,
    query_chars: Optional[Sequence[str]] = None,
    embed_pool: int = 800,
    keep_embed: int = 30,
    global_desc: int = 0,
) -> Tuple[List[int], Dict[int, float]]:
    """Build a Stage-2 shortlist fusing FontID ranking with fast descriptor matching.

    Returns ``(style_indices, desc_dist_by_idx)``. Always keeps top ``keep_embed``
    FontID candidates to protect non-separable / touching-letter crops.
    """
    from scripts.build_atlas_descriptors import score_descriptors

    def pick_from_seq(seq: Sequence[int], limit: int, out: List[int], fam_counts: Dict[str, int], seen: set) -> None:
        for idx_i in seq:
            if len(out) >= limit:
                break
            if idx_i in seen:
                continue
            fam_k = normalize_name(styles[idx_i]["family_name"])
            if fam_counts.get(fam_k, 0) >= per_family:
                continue
            out.append(idx_i)
            seen.add(idx_i)
            fam_counts[fam_k] = fam_counts.get(fam_k, 0) + 1

    # Pure FontID path when no descriptor cache or separable glyphs are available.
    if (
        desc_cache is None
        or query_crop is None
        or query_spans is None
        or not query_chars
    ):
        out: List[int] = []
        pick_from_seq([int(i) for i in order[:max(shortlist * 8, 200)]], shortlist, out, {}, set())
        return out, {}

    # Map index styles in FontID top embed_pool to descriptor cache rows.
    pool_limit = min(len(order), max(embed_pool, shortlist))
    pool_idxs: List[int] = []
    pool_drows: List[int] = []
    for idx in order[:pool_limit]:
        idx_i = int(idx)
        ref = resolve_atlas(atlas_lookup, styles[idx_i])
        if ref is None:
            continue
        dr = desc_cache["by_key"].get(ref.key)
        if dr is not None:
            pool_idxs.append(idx_i)
            pool_drows.append(dr)

    desc_dists: Dict[int, float] = {}
    pool_ranked_by_desc: List[int] = []
    if pool_drows:
        dists = score_descriptors(desc_cache, query_crop, query_spans, query_chars, np.array(pool_drows, dtype=np.int32))
        if dists is not None:
            for idx_i, dval in zip(pool_idxs, dists):
                if np.isfinite(dval):
                    desc_dists[idx_i] = float(dval)
            pool_ranked_by_desc = [
                pool_idxs[i]
                for i in np.argsort(dists, kind="stable")
                if np.isfinite(dists[i])
            ]

    out: List[int] = []
    fam_counts: Dict[str, int] = {}
    seen = set()
    # 1. Anchor top FontID slots.
    pick_from_seq([int(i) for i in order[:max(keep_embed * 8, 200)]], min(keep_embed, shortlist), out, fam_counts, seen)
    # 2. Fill most remaining slots using descriptor ranking inside FontID's wider pool.
    target_pool = shortlist - min(global_desc, max(0, shortlist - len(out)))
    if pool_ranked_by_desc:
        pick_from_seq(pool_ranked_by_desc, target_pool, out, fam_counts, seen)
    # 3. Optional global descriptor rescue across all 35k styles (helps 12px / severe misses).
    if global_desc > 0 and len(out) < shortlist:
        all_dists = score_descriptors(desc_cache, query_crop, query_spans, query_chars, None)
        if all_dists is not None:
            key_to_idx: Dict[str, int] = {}
            for idx_i, s in enumerate(styles):
                ref = resolve_atlas(atlas_lookup, s)
                if ref is not None and ref.key not in key_to_idx:
                    key_to_idx[ref.key] = idx_i
            top_rows = np.argsort(all_dists, kind="stable")[:max(global_desc * 6, 80)]
            rescued = []
            for dr in top_rows:
                if not np.isfinite(all_dists[dr]):
                    break
                si = key_to_idx.get(desc_cache["keys"][int(dr)])
                if si is not None:
                    desc_dists[si] = float(all_dists[dr])
                    rescued.append(si)
            pick_from_seq(rescued, shortlist, out, fam_counts, seen)
    # 4. Backfill any open slots from FontID order.
    if len(out) < shortlist:
        pick_from_seq([int(i) for i in order[:max(shortlist * 8, 400)]], shortlist, out, fam_counts, seen)
    return out, desc_dists


def run_real_cases(args) -> dict:
    import onnxruntime as ort
    from scripts.bench_fontid_real_wordmarks import read_crop, source_cases
    from scripts.build_atlas_descriptors import load_descriptor_cache

    t0 = time.perf_counter()
    info = json.loads((args.index / "index.json").read_text())
    styles = info["styles"]
    vectors = np.fromfile(args.index / "index.f16.bin", np.float16).reshape(len(styles), info["dim"]).astype(np.float32)
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)

    atlas_lookup = load_atlas_index(args.atlas_dir)
    mapped_indices = [resolve_atlas(atlas_lookup, s) is not None for s in styles]
    desc_cache = load_descriptor_cache(args.descriptors) if args.descriptors and args.descriptors.exists() else None
    print(f"Loaded {len(styles)} styles ({sum(mapped_indices)} with raster atlas"
          + (f", {len(desc_cache['keys'])} descriptors)" if desc_cache else ")"))

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    session = ort.InferenceSession(str(args.index / "embedder.onnx"), opts, providers=["CPUExecutionProvider"])

    atlas_cache: Dict[Tuple[str, str], AtlasFont] = {}

    def get_atlas(ref: AtlasRef) -> AtlasFont:
        k = (str(ref.atlas_dir), ref.key)
        if k not in atlas_cache:
            atlas_cache[k] = AtlasFont(ref)
        return atlas_cache[k]

    cases = list(source_cases(args.wavestead))
    if args.image and args.text:
        cases = [(args.image.stem, args.image, tuple(args.box) if args.box else None, args.text, False)]

    results = []
    panels = []
    for label, path, box, text, curved in cases:
        if box is None and not curved:
            with Image.open(path) as im:
                box = (0, 0, im.width, im.height)
        gray = read_crop(path, box, curved=curved, remove_teal=(label == "wavestead"))
        q_crop = ink_bounds(gray)
        q_norm = normalize_word(gray, size=_canonical_size(text))
        q_spans, q_chars = _extract_alnum_spans(q_crop, text) if q_crop is not None else (None, [])

        q_emb = embed_query(session, gray)
        emb_scores = np.einsum("nd,d->n", vectors, q_emb)
        order = np.argsort(-emb_scores, kind="stable")

        short_idxs, desc_dists = select_fused_shortlist(
            order,
            styles,
            atlas_lookup,
            shortlist=args.shortlist,
            per_family=args.per_family,
            desc_cache=desc_cache,
            query_crop=q_crop,
            query_spans=q_spans,
            query_chars=q_chars,
            embed_pool=args.embed_pool,
            keep_embed=args.keep_embed,
            global_desc=args.global_desc,
        )

        rank_lookup = {int(order[pos]): pos + 1 for pos in range(min(len(order), max(args.embed_pool * 2, 2000)))}
        fitted_entries = []
        covered = 0
        for idx_i in short_idxs:
            s = styles[idx_i]
            ref = resolve_atlas(atlas_lookup, s)
            if ref is None:
                continue
            fit = fit_atlas_to_query(
                gray,
                text,
                get_atlas(ref),
                query_norm=q_norm,
                query_crop=q_crop,
                query_spans=q_spans,
            )
            if fit is None:
                continue
            covered += 1
            true_emb_rank = rank_lookup.get(idx_i)
            if true_emb_rank is None:
                pos = np.flatnonzero(order == idx_i)
                true_emb_rank = int(pos[0]) + 1 if len(pos) else -1
            fitted_entries.append({
                "index": idx_i,
                "style_name": s["style_name"],
                "family_name": s["family_name"],
                "foundry": s.get("foundry", ref.foundry),
                "source": s.get("source", "google"),
                "embedding_rank": true_emb_rank,
                "embedding_score": float(emb_scores[idx_i]),
                "desc_dist": desc_dists.get(idx_i),
                **fit,
            })

        fitted_entries.sort(key=lambda e: (-e["score"], e["embedding_rank"]))
        # Keep unique families in top summary while preserving exact winning style.
        top_out = []
        for e in fitted_entries[:args.top]:
            top_out.append({k: v for k, v in e.items() if k != "canvas"})
        base_top = [
            {
                "style_name": styles[i]["style_name"],
                "family_name": styles[i]["family_name"],
                "source": styles[i].get("source", "google"),
                "embedding_score": float(emb_scores[i]),
            }
            for i in short_idxs[:args.top]
        ]
        results.append({
            "case": label,
            "text": text,
            "shortlist": len(short_idxs),
            "covered_with_atlas": covered,
            "separable_glyphs": len(q_spans) if q_spans is not None else 0,
            "baseline_top": base_top,
            "atlas_reranked_top": top_out,
        })
        panels.append((f"{label}: {text!r} ({covered}/{len(short_idxs)} atlas)", gray, fitted_entries[:4]))

    args.out.mkdir(parents=True, exist_ok=True)
    render_comparison_sheet(panels, args.out / "overlay-comparison.png")
    report = {
        "scope": "Private local atlas-composited word verifier. No .ttf/.otf font files used for Adobe candidates. "
                 "Original logo font identities are unverified; overlays are visual fit checks.",
        "index_styles": len(styles),
        "styles_with_atlas": int(sum(mapped_indices)),
        "shortlist": args.shortlist,
        "per_family": args.per_family,
        "seconds": round(time.perf_counter() - t0, 2),
        "cases": results,
    }
    (args.out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--atlas-dir", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--wavestead", type=Path)
    parser.add_argument("--image", type=Path, help="Optional single custom crop image")
    parser.add_argument("--text", type=str, help="Text transcription for --image")
    parser.add_argument("--box", type=int, nargs=4, metavar=("L", "T", "R", "B"))
    parser.add_argument("--shortlist", type=int, default=40)
    parser.add_argument("--per-family", type=int, default=2)
    parser.add_argument("--top", type=int, default=8)
    parser.add_argument("--descriptors", type=Path, help="Optional descriptors.npz for Stage-1.5 fusion")
    parser.add_argument("--embed-pool", type=int, default=800, help="FontID pool reranked by descriptors")
    parser.add_argument("--keep-embed", type=int, default=25, help="Top FontID slots always preserved")
    parser.add_argument("--global-desc", type=int, default=0, help="Optional global descriptor rescue slots")
    return parser.parse_args(argv)


if __name__ == "__main__":
    report = run_real_cases(parse_args())
    print(json.dumps(report, indent=2))
