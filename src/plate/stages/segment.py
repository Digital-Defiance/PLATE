"""Stage 1: classical colour-region segmentation tuned for flat artwork.

Idea: anti-aliased edge pixels are the enemy (they create fake in-between colours and
rings). So we (1) find *flat* pixels away from edges, (2) build the palette only from
those, (3) give every edge pixel the label of its nearest flat pixel, (4) clean specks,
(5) split labels into connected regions.
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

from ..config import Config
from ..masks import Mask
from ..scene import Loaded, Segmentation, Shape


def _lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2LAB)


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


# Upper bound on an automatic palette of exactly-repeated flat colours (swatch charts,
# mosaics, pixel art). Bounds the O(K^2) per-pair edge assignment cost.
FLAT_PALETTE_CEILING = 96


def _build_palette(px: np.ndarray, cfg: Config) -> np.ndarray:
    if cfg.palette:
        return np.array([_hex_to_rgb(c) for c in cfg.palette], np.uint8)
    packed = (px[:, 0].astype(np.uint32) << 16) | (px[:, 1].astype(np.uint32) << 8) | px[:, 2]
    uniq, counts = np.unique(packed, return_counts=True)
    order = np.argsort(-counts)
    uniq, counts = uniq[order], counts[order]
    keep = counts >= max(2, int(0.0004 * len(px)))
    if not keep.any():
        keep[0] = True
    uniq, counts = uniq[keep][:3000], counts[keep][:3000]
    cols = np.stack([(uniq >> 16) & 255, (uniq >> 8) & 255, uniq & 255], 1).astype(np.uint8)
    labs = _lab(cols.reshape(-1, 1, 3)).reshape(-1, 3)
    pal, pal_lab = [], []
    for c, l in zip(cols, labs):          # heaviest colour first = representative
        if pal and np.min(np.linalg.norm(np.array(pal_lab) - l, axis=1)) < cfg.color_merge:
            continue
        pal.append(c)
        pal_lab.append(l)
    if len(pal) <= cfg.max_colors:
        return _recover_scattered(np.array(pal, np.uint8), px, cfg)
    # Many genuinely FLAT colours (a swatch chart, mosaic, pixel art) are not a photo:
    # k-means would merge distinct swatches into averaged blobs. The kept colours
    # already explain >=99% of flat pixels exactly (photo noise/ramps never do), so
    # honour them up to a hard ceiling that bounds the per-pair edge assignment cost.
    # Only automatic palettes reach here; max_colors stays a cap on noisy input.
    if len(pal) <= FLAT_PALETTE_CEILING and counts.sum() >= 0.99 * len(px):
        return np.array(pal, np.uint8)
    # photo-like: too many distinct colours -> k-means in Lab
    sample = px if len(px) <= 200_000 else px[np.random.default_rng(0).choice(len(px), 200_000, replace=False)]
    data = _lab(sample.reshape(-1, 1, 3)).reshape(-1, 3).astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    cv2.setRNGSeed(0)
    _, labels, centers = cv2.kmeans(data, cfg.max_colors, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    centers = _preserve_chromatic_accents(data, labels.ravel(), centers, cfg.max_colors)
    rgb = cv2.cvtColor(centers.reshape(-1, 1, 3).astype(np.float32), cv2.COLOR_LAB2RGB).reshape(-1, 3)
    return np.clip(np.round(rgb * 255), 0, 255).astype(np.uint8)


def _preserve_chromatic_accents(
    data: np.ndarray,
    labels: np.ndarray,
    centers: np.ndarray,
    max_colors: int,
    *,
    max_swaps: int = 2,
    min_chroma: float = 35.0,
    min_dist: float = 24.0,
) -> np.ndarray:
    """Protect small vivid chromatic accents from being starved by large neutral k-means clusters.

    Only runs on the photo-like k-means branch (never flat-palette art). Up to ``max_swaps``
    times, if a compact high-chroma sample (``C* >= min_chroma``) lies farther than ``min_dist``
    (Lab dE) from every center, replace the most redundant low-chroma center with that vivid
    accent's median Lab colour while keeping ``len(centers) == max_colors``.
    """
    if max_colors < 4 or len(data) < 200 or len(centers) < 4:
        return centers
    out = centers.astype(np.float32, copy=True)
    # In OpenCV float32 Lab: L in [0, 100], a and b in [-127, 127].
    chroma = np.hypot(data[:, 1], data[:, 2])
    vivid = chroma >= min_chroma
    if vivid.sum() < max(32, int(0.002 * len(data))):
        return out
    need = max(32, int(0.002 * len(data)))

    for _ in range(max_swaps):
        dists, _ = cKDTree(out).query(data)
        far = vivid & (dists > min_dist)
        if far.sum() < need:
            break
        rest = data[far]
        bins = np.floor(rest / 12.0).astype(np.int32)
        _, inverse, counts = np.unique(bins, axis=0, return_inverse=True, return_counts=True)
        inverse = inverse.ravel()
        best_center = None
        for k in np.argsort(-counts)[:6]:
            seed = np.median(rest[inverse == k], axis=0)
            near = np.linalg.norm(rest - seed, axis=1) <= 18.0
            if near.sum() >= need:
                best_center = np.median(rest[near], axis=0).astype(np.float32)
                break
        if best_center is None:
            break

        # Find the most redundant pair of existing centers (smallest pairwise Lab distance),
        # and prefer evicting the smaller/lower-chroma member of that pair.
        k_n = len(out)
        pair_dists = []
        for i in range(k_n):
            for j in range(i + 1, k_n):
                pair_dists.append((float(np.linalg.norm(out[i] - out[j])), i, j))
        pair_dists.sort()
        min_pair_de, ia, ib = pair_dists[0]
        ca = float(np.hypot(out[ia, 1], out[ia, 2]))
        cb = float(np.hypot(out[ib, 1], out[ib, 2]))
        # Only displace a truly redundant/low-chroma pair; never evict a distinct saturated swatch.
        if min(ca, cb) > 22.0 and min_pair_de > 18.0:
            break
        na = int((labels == ia).sum())
        nb = int((labels == ib).sum())
        # Never evict the single largest background cluster.
        if na == max(na, nb) and na > 0.35 * len(data):
            victim = ib
        elif nb > 0.35 * len(data):
            victim = ia
        else:
            victim = ia if (ca, na) <= (cb, nb) else ib
        out[victim] = best_center
    return out


def _recover_scattered(pal: np.ndarray, px: np.ndarray, cfg: Config) -> np.ndarray:
    """Add solid colours that JPEG noise scattered below the repeat threshold.

    The automatic palette admits a colour only when one exact RGB value repeats in
    at least 0.04% of flat pixels. JPEG noise spreads a small solid area (a red flame
    beside a large white background) over hundreds of near-identical values, none of
    which repeats that often, so the colour vanished and the area took a neighbour's
    colour. Recover such colours from the flat pixels the palette leaves unexplained
    (more than twice ``color_merge`` from every palette colour): a cluster with the
    mass of one admitted colour that is compact, most of it within ``color_merge`` of
    its centre. A smooth ramp spreads evenly instead and is left to the gradient stage.
    """
    if len(pal) >= cfg.max_colors or not len(px):
        return pal
    need = max(2, int(0.0004 * len(px)))
    lab = _lab(px.reshape(-1, 1, 3)).reshape(-1, 3)
    pal = [c for c in pal]
    while len(pal) < cfg.max_colors:
        plab = _lab(np.array(pal, np.uint8).reshape(-1, 1, 3)).reshape(-1, 3)
        dist, _ = cKDTree(plab).query(lab)
        unexplained = dist > 2 * cfg.color_merge
        if unexplained.sum() < need:
            break
        rest, rest_rgb = lab[unexplained], px[unexplained]
        bins = np.floor(rest / cfg.color_merge).astype(np.int32)
        _, inverse, counts = np.unique(bins, axis=0, return_inverse=True, return_counts=True)
        inverse = inverse.ravel()
        added = False
        for k in np.argsort(-counts)[:8]:
            centre = np.median(rest[inverse == k], axis=0)
            spread = np.linalg.norm(rest - centre, axis=1)
            near = spread <= 2 * cfg.color_merge
            if near.sum() < need:
                continue
            if (spread <= cfg.color_merge).sum() < 0.7 * near.sum():
                continue  # spread out like a ramp, not one noisy colour
            pal.append(np.rint(np.median(rest_rgb[near], axis=0)).astype(np.uint8))
            added = True
            break
        if not added:
            break
    return np.array(pal, np.uint8)


def _fill_unknown(labels: np.ndarray, unknown: np.ndarray) -> np.ndarray:
    if not unknown.any():
        return labels
    _, (iy, ix) = ndi.distance_transform_edt(unknown, return_indices=True)
    return labels[iy, ix]


def _edge_labels(pix: np.ndarray, pal: np.ndarray, nearby: np.ndarray,
                 *, jpeg_nearby: np.ndarray | None = None):
    """Best local solid-colour or two-colour coverage explanation per pixel.

    JPEG chroma edges may have no flat seeds in the normal two-pixel radius.
    Admit the wider neighbourhood only for chromatic, luma-separated pairs;
    retain RGB residuals for pair selection, using luma only for coverage.
    Achromatic and near-equal-luma pairs keep their original calculation.
    """
    count, colors = nearby.shape
    best_res = np.full(count, np.inf, np.float32)
    best_lbl = np.full(count, -2, np.int32)
    luma_weights = np.array([0.299, 0.587, 0.114], np.float32)
    for i in range(colors):
        for j in range(i, colors):
            A, B = pal[i], pal[j]
            d = B - A
            luma_delta = float(d @ luma_weights) if jpeg_nearby is not None else 0.0
            # Require useful brightness contrast and a substantial chroma change.
            # In particular, do not disturb clean cream/dark or grayscale edges.
            chromatic = (jpeg_nearby is not None and i != j and abs(luma_delta) >= 32.0
                         and np.ptp(d) >= 0.25 * np.linalg.norm(d))
            candidates = jpeg_nearby if chromatic else nearby
            valid = candidates[:, i] & candidates[:, j]
            if not valid.any():
                continue
            if i == j:
                res = np.linalg.norm(pix - A, axis=1)
                lbl = np.full(count, i, np.int32)
            else:
                coverage = np.clip(((pix - A) @ d) / float(d @ d), 0.0, 1.0)
                res = np.linalg.norm(pix - (A + coverage[:, None] * d), axis=1) + 1.5
                if chromatic:
                    coverage = ((pix - A) @ luma_weights) / luma_delta
                lbl = np.where(coverage < 0.5, i, j).astype(np.int32)
            better = valid & (res < best_res)
            best_res[better], best_lbl[better] = res[better], lbl[better]
    return best_lbl, best_res


def _faint_objects(alpha: np.ndarray) -> np.ndarray:
    """Pixels of flat translucent objects whose opacity is below 50% (a 25% overlay,
    a faint watermark). The usual alpha >= 128 test would drop them entirely. Accept a
    faint region only if it has a real interior (2px erosion) whose alpha sits at one
    steady level: antialias rims around opaque art have no interior, and soft shadows
    ramp continuously, so both keep their old treatment. The object's outline is taken
    at half of its own opacity, the same half-coverage rule as opaque shapes."""
    out = np.zeros(alpha.shape, bool)
    faint = (alpha >= 16) & (alpha < 128)
    if not faint.any():
        return out
    count, comp, stats, _ = cv2.connectedComponentsWithStats(faint.astype(np.uint8), connectivity=8)
    for k in range(1, count):
        x, y, w, h, area = stats[k]
        if area < 80:
            continue
        member = comp[y:y + h, x:x + w] == k
        inner = ndi.binary_erosion(member, iterations=2)
        if inner.sum() < 50:
            continue
        values = alpha[y:y + h, x:x + w][inner].astype(np.int16)
        level = int(np.median(values))
        if np.percentile(np.abs(values - level), 90) > 8:
            continue
        out[y:y + h, x:x + w] |= member & (alpha[y:y + h, x:x + w] >= level / 2)
    return out


def segment(img: Loaded, cfg: Config) -> Segmentation:
    rgb, alpha = img.rgb, img.alpha
    H, W = alpha.shape
    opaque = (alpha >= 128) | _faint_objects(alpha)
    if not opaque.any():
        # Nothing visible (a fully transparent image): no palette, no shapes.
        return Segmentation(rid=np.full((H, W), -1, np.int32), shapes=[],
                            palette=np.zeros((0, 3), np.uint8))
    lab = _lab(rgb)

    gx = cv2.Sobel(lab, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(lab, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.sqrt((gx * gx + gy * gy).sum(axis=2))
    edge = cv2.dilate((grad > cfg.edge_threshold).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    flat = ~edge & opaque
    if flat.sum() < 0.02 * max(opaque.sum(), 1):   # noisy / photographic: use everything
        flat = opaque.copy()

    palette = _build_palette(rgb[flat], cfg)
    # A narrow feature may have stable colour cores before edge dilation, but
    # contribute no pixels to `flat`. Admit repeated colours from those cores
    # within the remaining palette budget; explicit palettes remain authoritative.
    # A flat palette honoured above max_colors keeps that larger budget here, or thin
    # gaps between swatches (whose pixels are all edge) would lose their colour.
    budget = cfg.max_colors if len(palette) <= cfg.max_colors else FLAT_PALETTE_CEILING
    if not cfg.palette and len(palette) < budget:
        core = (grad <= cfg.edge_threshold) & edge & opaque
        colors, counts = np.unique(rgb[core], axis=0, return_counts=True)
        labs = _lab(colors.reshape(-1, 1, 3)).reshape(-1, 3) if len(colors) else []
        for i in np.argsort(-counts):
            if counts[i] < max(6, cfg.filter_speckle) or len(palette) >= budget:
                break
            existing = _lab(palette.reshape(-1, 1, 3)).reshape(-1, 3)
            if np.linalg.norm(existing-labs[i], axis=1).min() >= cfg.color_merge:
                # Prefer a repeated solid colour over one quantized sample of a
                # smooth ramp: it must dominate its nearby RGB neighbourhood.
                near = np.linalg.norm(colors.astype(float)-colors[i], axis=1) <= 12
                if counts[i] >= 0.25*counts[near].sum():
                    palette = np.vstack([palette, colors[i]])
    # An isolated small alpha component can have no flat seeds at all: edge
    # dilation consumes it, while Lanczos RGB ringing leaves too few identical
    # pre-dilation colours for the repeated-colour fallback above. Its own alpha
    # silhouette supplies independent evidence. Use a stable opaque interior,
    # away from the ringing rim; respect the speckle threshold and palette budget.
    if not cfg.palette and len(palette) < budget and not opaque.all():
        count, components, stats, _ = cv2.connectedComponentsWithStats(opaque.astype(np.uint8), connectivity=8)
        for k in range(1, count):
            x, y, w, h, area = stats[k]
            if area < max(6, cfg.filter_speckle) or len(palette) >= budget:
                continue
            member = components[y:y+h, x:x+w] == k
            if (member & flat[y:y+h, x:x+w]).any():
                continue
            inner = ndi.binary_erosion(member, iterations=2)
            if inner.sum() < 2:
                inner = ndi.binary_erosion(member)
            confident = inner & (alpha[y:y+h, x:x+w] >= 245)
            if confident.sum() < 2:
                continue
            colors = rgb[y:y+h, x:x+w][confident].astype(float)
            color = np.rint(np.median(colors, axis=0)).astype(np.uint8)
            if np.percentile(np.linalg.norm(colors-color, axis=1), 90) > 6:
                continue  # a variable ramp/noisy island is not one new flat colour
            existing = _lab(palette.reshape(-1, 1, 3)).reshape(-1, 3)
            lab_color = _lab(color.reshape(1, 1, 3)).reshape(3)
            if np.linalg.norm(existing-lab_color, axis=1).min() >= cfg.color_merge:
                palette = np.vstack([palette, color])
    plab = _lab(palette.reshape(-1, 1, 3)).reshape(-1, 3)
    _, idx = cKDTree(plab).query(lab[flat])

    src = np.full((H, W), -2, np.int32)       # -2 unknown (edge), -1 transparent
    src[flat] = idx
    src[~opaque] = -1

    # Edge pixels are anti-aliased blends of (usually) two nearby palette colours. For each
    # one find the pair (A, B) whose connecting segment passes closest to the pixel, then
    # estimate coverage alpha and give the pixel to whichever colour covers more of it.
    ey, ex = np.nonzero(src == -2)
    if ey.size:
        K = len(palette)
        ok = np.zeros((ey.size, K), bool)
        jpeg_ok = np.zeros_like(ok) if cfg.jpeg_edges and img.is_jpeg else None
        # Edge dilation and JPEG chroma blur push flat seeds beyond two working
        # pixels, especially after upscaling. Bound the search in source units.
        jpeg_radius = max(4, int(np.ceil(4 * img.scale)))
        for k in range(K):
            m = src == k
            if m.any():
                ok[:, k] = ndi.binary_dilation(m, structure=np.ones((5, 5), bool))[ey, ex]
                if jpeg_ok is not None:
                    jpeg_ok[:, k] = ndi.maximum_filter(
                        m, size=2 * jpeg_radius + 1, mode="constant")[ey, ex]
        pix = rgb[ey, ex].astype(np.float32)
        pal = palette.astype(np.float32)
        best_lbl, best_res = _edge_labels(pix, pal, ok, jpeg_nearby=jpeg_ok)
        # Alpha independently identifies foreground along transparent contours.
        # Keep their repair separate from opaque colour/gradient boundaries.
        alpha_edge = ndi.maximum_filter(~opaque, size=7, mode="constant")[ey, ex]

        # Edge dilation can consume a whole narrow mark, leaving no local flat
        # seed for a colour that is already in the palette. Restore only nearly
        # unmixed pixels (<=12 RGB distance, allowing resampling overshoot) with
        # a clear gain over local fits.
        candidates = np.flatnonzero(best_res > 6.0)
        if candidates.size:
            distance, nearest = cKDTree(pal).query(pix[candidates])
            close = distance <= 12.0
            candidates, distance, nearest = candidates[close], distance[close], nearest[close]
            if candidates.size:
                # A third palette colour can equal an antialiased blend of two
                # neighbours. Include the edge halo in this veto, even when its
                # flat seeds sit beyond the normal assignment radius.
                wide = np.zeros((candidates.size, K), bool)
                for k in range(K):
                    wide[:, k] = ndi.maximum_filter(src == k, size=9, mode="constant")[
                        ey[candidates], ex[candidates]]
                local_lbl, local_res = _edge_labels(pix[candidates], pal, wide)
                # An unresolved opaque pixel may sit just beyond the normal
                # seed radius while the wider halo already explains its colour.
                # Preserve that explanation before nearest-label filling can
                # borrow transparency and break a thin loop. Reuse the same
                # solid/pair competition; do not invent a third blend colour or
                # replace any assignment the normal neighbourhood supported.
                explained = (best_lbl[candidates] < 0) & (local_res <= 12.0) & alpha_edge[candidates]
                rescued = candidates[explained]
                best_lbl[rescued], best_res[rescued] = local_lbl[explained], local_res[explained]
                ok[rescued] |= wide[explained]
                strong = local_res > distance + 6.0
                seeds, colors = candidates[strong], nearest[strong]
                affected = np.zeros(ey.size, bool)
                for k in np.unique(colors):
                    chosen = seeds[colors == k]
                    # Also rescue distant branches of partially seeded curves.
                    # Ordinary contours stay within the six-pixel resampling
                    # halo of their flat seeds; do not alter those junctions.
                    similar = (np.linalg.norm(rgb.astype(np.float32) - pal[k], axis=2)
                               <= 12.0) & opaque
                    count, components, boxes, _ = cv2.connectedComponentsWithStats(
                        similar.astype(np.uint8), connectivity=8)
                    supported = np.zeros(count, bool)
                    supported[components[src == k]] = True
                    distant = ndi.distance_transform_edt(src != k)[ey[chosen], ex[chosen]] > 7
                    labels = components[ey[chosen], ex[chosen]]
                    for label in np.unique(labels[distant & supported[labels]]):
                        x, y, w, h = boxes[label, :4]
                        member = components[y:y + h, x:x + w] == label
                        pixels = rgb[y:y + h, x:x + w]
                        sample = pixels[member]
                        sample = sample[::max(1, len(sample)//4096)]
                        _, frequencies = np.unique(sample, axis=0, return_counts=True)
                        # A flat branch has a repeated solid core. Smooth ramp
                        # bands contain many RGB values and must keep the old
                        # assignments so gradient fitting remains coherent.
                        if frequencies.max() < 0.3*len(sample):
                            # A thin antialiased stroke (small text, a curved
                            # rule) is mostly fringe, which dilutes the mode of
                            # the whole component. Judge its interior instead:
                            # a solid mark keeps one repeated core colour there,
                            # whereas a ramp band varies inside as well.
                            inner = pixels[ndi.binary_erosion(member)]
                            if len(inner):
                                inner = inner[::max(1, len(inner)//4096)]
                                _, core_freq = np.unique(inner, axis=0, return_counts=True)
                            if not len(inner) or core_freq.max() < 0.5*len(inner):
                                distant[labels == label] = False
                    # A colour-matching unresolved core needs a seed even inside
                    # the normal resampling halo; otherwise that halo can erase
                    # a whole thin alpha-supported loop. Already-assigned edges
                    # still require the existing disconnected/distant proof.
                    chosen = chosen[~supported[components[ey[chosen], ex[chosen]]] | distant
                                    | ((best_lbl[chosen] < 0) & alpha_edge[chosen])]
                    if not chosen.size:
                        continue
                    anchors = np.zeros((H, W), bool)
                    anchors[ey[chosen], ex[chosen]] = True
                    near = ndi.maximum_filter(anchors, size=9, mode="constant")[ey, ex]
                    ok[:, k] |= near
                    affected |= near
                if affected.any():
                    for k in range(K):
                        # Include the surrounding background through the edge
                        # halo too, so recovered antialiased fringes do not all
                        # get assigned to the new foreground colour.
                        ok[affected, k] |= ndi.maximum_filter(
                            src == k, size=13, mode="constant")[ey[affected], ex[affected]]
                    # Re-estimate coverage only near restored cores; other edges
                    # keep their original assignments. Speckle cleanup still runs.
                    best_lbl[affected], best_res[affected] = _edge_labels(
                        pix[affected], pal, ok[affected],
                        jpeg_nearby=(jpeg_ok[affected] | ok[affected])
                        if jpeg_ok is not None else None)
        got = best_lbl >= 0
        src[ey[got], ex[got]] = best_lbl[got]
    labels = _fill_unknown(src, src == -2)

    # remove specks (tiny connected components), refill from neighbours
    min_area = max(int(cfg.filter_speckle), 1)
    cleaned = labels.copy()
    for lbl in np.unique(labels):
        n, cc, stats, _ = cv2.connectedComponentsWithStats((labels == lbl).astype(np.uint8), connectivity=4)
        small = np.flatnonzero(stats[1:, cv2.CC_STAT_AREA] < min_area) + 1
        if small.size:
            cleaned[np.isin(cc, small)] = -2
    # transparent specks are kept as-is (never refilled)
    cleaned[(labels == -1)] = -1
    if not (cleaned >= 0).any():
        # Every opaque region was a "speck" (e.g. a 2x2 icon): there is nothing left to
        # refill from, and removing them would emit an empty SVG. Keep the originals.
        cleaned = labels
    labels = _fill_unknown(cleaned, cleaned == -2)

    # regions
    rid = np.full((H, W), -1, np.int32)
    shapes: list[Shape] = []
    for lbl in np.unique(labels):
        if lbl < 0:
            continue
        n, cc, stats, _ = cv2.connectedComponentsWithStats((labels == lbl).astype(np.uint8), connectivity=4)
        for k in range(1, n):
            x, y, w, h, area = stats[k]
            sub = cc[y:y + h, x:x + w] == k
            sid = len(shapes)
            m = Mask(sub, y, x)
            rid[y:y + h, x:x + w][sub] = sid
            shapes.append(Shape(id=sid, color=tuple(int(c) for c in palette[lbl]), vis=m, full=m))
    return Segmentation(rid=rid, shapes=shapes, palette=palette)
