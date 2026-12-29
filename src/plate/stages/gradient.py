"""Gradient detection: merge thin flat bands that form one smooth ramp.

detect() runs between segment() and order.build(). segment() posterizes a smooth colour ramp
(a shaded sphere, a gradient background) into many thin flat bands, one Shape per
palette step. This stage finds maximal sets of adjacent thin bands that together are
one smooth linear/radial ramp, replaces each confident set with a single Shape, and
attaches a GradientFill descriptor. Conservative: when unsure, leave bands as-is.

After ordering, merge_occluded() can reconcile fragments whose independently
completed primitives agree, then refit their original pixels as one gradient.

The returned Segmentation has a re-indexed (id == index) shapes list and a rebuilt rid
map; palette rides through unchanged.
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy import ndimage as ndi

from ..config import Config
from ..geometry import fit_linear_gradient, fit_radial_gradient, raster_prim
from ..masks import Mask, bbox_neighbours, touches
from ..scene import Loaded, Segmentation, Shape
from . import segment as _segment

GRAD_FIT_SAMPLES = 20000

# Smooth-single-ramp pre-pass (R4). A photographic/vector gradient whose colours never
# repeat defeats the count-floor palette: segment() collapses the whole ramp to the one
# flat colour of its surrounding background and emits a single region, so detect()'s band
# path sees zero candidates. These constants describe the measured signature of such a
# smooth ramp fused into a flat region (orb: luma span ~245, interior Lab-gradient median
# ~6.6, 29617 unique colours / ~no repeated mass), which no flat-art or posterized-ramp
# region matches (flat art and twin_gradients/gradient_badge/discrete_palette all carry a
# large repeated-colour mass, so they keep flowing the unchanged band path).
RAMP_MIN_LUMA_SPAN = 120.0     # a real ramp sweeps most of the brightness range
RAMP_MAX_LAB_GRAD = 8.0        # low local Lab gradient => smooth, not noisy/textured
RAMP_MIN_UNIQUE_FRAC = 0.03    # high unique-colour mass (ramp, not a few flat swatches)
RAMP_MAX_REPEAT_FRAC = 0.05    # ~no single colour dominates (defeats the palette floor)
RAMP_MIN_AREA_FRAC = 0.02      # only a sizeable region is worth a gradient model
_LUMA = np.array([0.299, 0.587, 0.114], np.float32)
_CONN4 = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])


def _band_mean_rgb(s: Shape, img: Loaded, H: int, W: int) -> np.ndarray:
    full = s.vis.to_full((H, W))
    ys, xs = np.nonzero(full)
    return img.rgb[ys, xs].astype(np.float32).mean(axis=0)


def _lab_of(rgb: np.ndarray) -> np.ndarray:
    return _segment._lab(rgb.reshape(1, 1, 3).astype(np.uint8)).reshape(3)


def _single_object(members: list[Shape], H: int, W: int) -> bool:
    """True when the hole-filled union of member vis masks is one 4-connected region."""
    acc = np.zeros((H, W), bool)
    for b in members:
        acc |= b.vis.to_full((H, W))
    filled = Mask.from_full(acc).filled().to_full((H, W))
    from scipy import ndimage as ndi
    _, n = ndi.label(filled, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]]))
    return n == 1


def _monotone_ok(members: list[Shape], u_mean: dict[int, float], means: dict[int, np.ndarray],
                 thresh: float) -> bool:
    """Per-channel cumulative backward step (in 0..255 units) must not exceed `thresh`."""
    ordered = sorted(members, key=lambda b: u_mean[b.id])
    seq = np.array([means[b.id] for b in ordered])          # (m, 3) in 0..255
    if len(seq) < 2:
        return True
    for c in range(3):
        col = seq[:, c]
        sign = 1.0 if (col[-1] - col[0]) >= 0 else -1.0
        back = 0.0
        for i in range(1, len(col)):
            back += max(0.0, -sign * (col[i] - col[i - 1]))
        if back > thresh:
            return False
    return True


def _find_components(seg: Segmentation, img: Loaded, cfg: Config) -> list[dict]:
    H, W = img.alpha.shape
    grad_min_px = round(cfg.grad_min_frac * H * W)
    grad_band_max_px = round(cfg.grad_band_max_frac * H * W)
    shapes = seg.shapes

    # per-band mean colour (rgb + Lab) cache
    means: dict[int, np.ndarray] = {}
    labs: dict[int, np.ndarray] = {}
    for s in shapes:
        if s.vis.empty():
            continue
        m = _band_mean_rgb(s, img, H, W)
        means[s.id] = m
        labs[s.id] = _lab_of(np.round(m).astype(np.uint8))

    thin = {s.id for s in shapes if (not s.vis.empty()) and s.vis.area <= grad_band_max_px}

    # adjacency graph over thin bands only (touches within gap=2)
    thin_shapes = [s for s in shapes if s.id in thin]
    adj: dict[int, set[int]] = {s.id: set() for s in thin_shapes}
    candidates = bbox_neighbours([s.vis for s in thin_shapes], gap=2)
    for i in range(len(thin_shapes)):
        a = thin_shapes[i]
        for j in candidates[i]:
            if j <= i:
                continue
            b = thin_shapes[j]
            if touches(a.vis, b.vis, (H, W), gap=2):
                adj[a.id].add(b.id)
                adj[b.id].add(a.id)

    claimed: set[int] = set()
    by_id = {s.id: s for s in shapes}
    components: list[dict] = []

    for seed in thin_shapes:
        if seed.id in claimed:
            continue
        # grow connected component through adjacency, admitting thin bands within grad_step_de
        comp_ids = [seed.id]
        stack = [seed.id]
        in_comp = {seed.id}
        while stack:
            cur = stack.pop()
            for nb in adj[cur]:
                if nb in in_comp or nb in claimed:
                    continue
                de = float(np.linalg.norm(labs[cur] - labs[nb]))
                if de <= cfg.grad_step_de:
                    in_comp.add(nb)
                    comp_ids.append(nb)
                    stack.append(nb)
        members = [by_id[i] for i in comp_ids]

        # cheap pre-fit gates
        if len(members) < cfg.grad_min_bands:
            continue
        total_px = sum(b.vis.area for b in members)
        if total_px < grad_min_px:
            continue
        if any(b.vis.area > grad_band_max_px for b in members):
            continue
        if not _single_object(members, H, W):
            continue

        # build the pooled visible-pixel sample for the fit
        acc = np.zeros((H, W), bool)
        for b in members:
            acc |= b.vis.to_full((H, W))
        ys, xs = np.nonzero(acc)
        P = np.c_[xs, ys].astype(float)
        C = img.rgb[ys, xs].astype(float)
        n = len(P)
        rng = np.random.default_rng(0)
        idx = rng.choice(n, GRAD_FIT_SAMPLES, replace=False) if n > GRAD_FIT_SAMPLES else np.arange(n)
        Pf, Cf = P[idx], C[idx]

        gl, rl = fit_linear_gradient(Pf, Cf)
        gr, rr = fit_radial_gradient(Pf, Cf)
        if rl <= rr:                           # ties -> linear (simpler model)
            grad, residual = gl, rl
        else:
            grad, residual = gr, rr

        # fit-space gates
        if residual > cfg.grad_max_residual:
            continue
        # monotonicity along the fitted axis
        u_mean = _axis_u_per_band(members, grad, img, H, W)
        if not _monotone_ok(members, u_mean, means, cfg.grad_max_residual * 255.0):
            continue

        # accept: representative solid colour = stop curve at u=0.5
        color = _stopcurve_color(grad, 0.5)
        for b in members:
            claimed.add(b.id)
        components.append({"members": members, "grad": grad, "color": color})

    return components


def _axis_u_per_band(members: list[Shape], grad, img: Loaded, H: int, W: int) -> dict[int, float]:
    """Mean axis parameter (t for linear, rho for radial) of each band's pixels."""
    def coordinates(mask):
        # Work within the cropped mask. Expanding each band to the entire image
        # makes this step proportional to canvas size times the number of bands.
        y0, x0, y1, x1 = mask.bbox
        top, left, bottom, right = max(0, y0), max(0, x0), min(H, y1), min(W, x1)
        if bottom <= top or right <= left:
            return np.array([], dtype=int), np.array([], dtype=int)
        ys, xs = np.nonzero(mask.a[top-y0:bottom-y0, left-x0:right-x0])
        return ys + top, xs + left

    out: dict[int, float] = {}
    if grad.kind == "linear":
        sx, sy = grad.start
        ex, ey = grad.end
        dx, dy = ex - sx, ey - sy
        den = dx * dx + dy * dy
        for b in members:
            ys, xs = coordinates(b.vis)
            if den < 1e-9:
                out[b.id] = 0.0
            else:
                t = ((xs - sx) * dx + (ys - sy) * dy) / den
                out[b.id] = float(np.mean(t))
    else:
        cx, cy = grad.center
        r = grad.radius or 1.0
        for b in members:
            ys, xs = coordinates(b.vis)
            rho = np.hypot(xs - cx, ys - cy) / r
            out[b.id] = float(np.mean(rho))
    return out


def _stopcurve_color(grad, t: float) -> tuple[int, int, int]:
    offs = np.array([s.offset for s in grad.stops], float)
    cols = np.array([s.rgb for s in grad.stops], float)
    if len(offs) == 1:
        rgb = cols[0]
    else:
        rgb = np.array([np.interp(t, offs, cols[:, c]) for c in range(3)])
    return tuple(int(round(v)) for v in rgb)


def _reindex(shapes: list[Shape], seg: Segmentation) -> Segmentation:
    """Rebuild disjoint visible ownership after merging objects."""
    new_rid = np.full(seg.rid.shape, -1, np.int32)
    for i, s in enumerate(shapes):
        s.id = i
        full = s.vis.to_full(seg.rid.shape)
        assert np.all(new_rid[full] == -1), "gradient: overlapping survivor regions"
        new_rid[full] = i
    return Segmentation(rid=new_rid, shapes=shapes, palette=seg.palette)


def _predict(grad, points: np.ndarray) -> np.ndarray:
    """Evaluate a working-coordinate gradient, including its endpoint clamping."""
    if grad.kind == "linear":
        axis = np.subtract(grad.end, grad.start)
        u = (points - grad.start) @ axis / max(float(axis @ axis), 1e-12)
    else:
        u = np.linalg.norm(points - grad.center, axis=1) / max(grad.radius, 1e-12)
    offsets = [stop.offset for stop in grad.stops]
    colors = np.array([stop.rgb for stop in grad.stops])
    return np.column_stack([np.interp(u, offsets, colors[:, c]) for c in range(3)])


def merge_occluded(seg: Segmentation, img: Loaded, cfg: Config) -> Segmentation:
    """Join one pair only when occlusion, full geometry and a shared ramp agree.

    Run after ordering/completion. Two fragments independently completed to the
    same primitive are evidence for one hidden object. A fresh completion of their
    union must still pass the relative T-junction and hidden-area tests; a colour
    fit cannot invent a bridge. Rebuild order after a merge before trying another.
    """
    from .complete import try_complete

    if not cfg.complete_hidden or not cfg.gradients:
        return seg
    H, W = seg.rid.shape
    candidates = [s for s in seg.shapes if s.grad is not None and s.completed and s.prim is not None]
    models = {s.id: raster_prim(s.prim, (H, W)) for s in candidates}

    def agrees(a, b):
        return (a & b).sum() >= .97 * (a | b).sum()

    for i, a in enumerate(candidates):
        for b in candidates[i + 1:]:
            if a.parent != b.parent or a.prim.kind != b.prim.kind or a.grad.kind != b.grad.kind:
                continue
            if not agrees(models[a.id], models[b.id]):
                continue
            vis = Mask.from_full(a.vis.to_full((H, W)) | b.vis.to_full((H, W)))
            sil = vis.filled()
            sil = Mask(sil.a & (seg.rid[sil.y0:sil.bbox[2], sil.x0:sil.bbox[3]] >= 0), sil.y0, sil.x0)
            joint = Shape(a.id, a.color, vis, sil, sil=sil)
            covers = [s for s in seg.shapes if s.id not in (a.id, b.id) and s.parent == a.parent
                      and touches(sil, s.sil, (H, W), 2)]
            completion = try_complete(joint, covers, H, W, cfg)
            if completion is None or completion.prim is None:
                continue
            model = raster_prim(completion.prim, (H, W))
            if not all(agrees(model, models[s.id]) for s in (a, b)):
                continue

            # Check each fragment as well as the pooled fit so a small inconsistent
            # one cannot disappear into the residual of its larger neighbour.
            samples = []
            for s in (a, b):
                ys, xs = np.nonzero(s.vis.to_full((H, W)))
                idx = np.random.default_rng(0).choice(len(xs), min(len(xs), GRAD_FIT_SAMPLES // 2), replace=False)
                samples.append((np.c_[xs[idx], ys[idx]], img.rgb[ys[idx], xs[idx]].astype(float)))
            points = np.vstack([p for p, _ in samples])
            colors = np.vstack([c for _, c in samples])
            fitter = fit_linear_gradient if a.grad.kind == "linear" else fit_radial_gradient
            grad, residual = fitter(points, colors)
            if residual > cfg.grad_max_residual:
                continue
            valid = True
            for s, (p, c) in zip((a, b), samples):
                separate = float(np.sqrt(np.mean((_predict(s.grad, p) - c) ** 2)) / 255)
                shared = float(np.sqrt(np.mean((_predict(grad, p) - c) ** 2)) / 255)
                if shared > min(cfg.grad_max_residual, separate + .01):
                    valid = False
            if not valid:
                continue
            joint.color = _stopcurve_color(grad, .5)
            joint.grad = grad
            # All tree/completion fields belong to the old segmentation. The next
            # order.build must derive them afresh from the new visible ownership.
            shapes = [joint if s.id == a.id else s for s in seg.shapes if s.id != b.id]
            return seg.rebuilt(shapes)
    grown = _grow_radial_bands(seg, img, cfg)
    return _absorb_radial_gradient_children(grown, img, cfg)


def _absorb_radial_gradient_children(seg: Segmentation, img: Loaded, cfg: Config) -> Segmentation:
    """Absorb small flat-quantized fragments that lie inside an already-verified radial
    gradient shape and match its exact RGB ramp on an eroded interior.

    Disconnected slivers created when an occluder cuts across a radial gradient (e.g.
    an orbit ring or monogram crossing a shaded planet) are often too small or narrow
    for ``_grow_radial_bands``' repetition-count gate, so quantization leaves them as
    separate child shapes. Here we absorb a fragment only when:
    - it is strictly small (<= 5% of parent area) and lies inside the parent's region,
    - its deepest eroded interior (3px, else 2px) with >= 20 px matches the radial
      field with ``resid <= min(2.0, 0.86 * var)``, ``var >= 0.35``, and ``max_abs <= 4.0``.
    Flat craters (``var == 0``) and uncorrelated noisy craters (``resid / var ~ 1.0``)
    are strictly rejected.
    """
    H, W = seg.rid.shape
    parents = [
        s for s in seg.shapes
        if s.grad is not None and s.grad.kind == "radial" and s.grad.center is not None
        and s.grad.radius and len(s.grad.stops) >= 2
    ]
    if not parents:
        return seg

    limit_resid = min(2.0, cfg.grad_max_residual * 255.0)
    absorbed: dict[int, int] = {}  # child_id -> parent_id
    parent_sil: dict[int, np.ndarray | None] = {}

    for p in parents:
        g = p.grad
        cx, cy = g.center
        rad = float(g.radius)
        c0 = np.asarray(g.stops[0].rgb, dtype=float)
        c1 = np.asarray(g.stops[-1].rgb, dtype=float)
        max_child_area = round(0.05 * p.vis.area)
        if max_child_area < 20:
            continue

        for c in seg.shapes:
            if c.id == p.id or c.id in absorbed or c.grad is not None or c.is_background:
                continue
            if c.vis.empty() or c.vis.area > max_child_area:
                continue
            if c.parent is not None:
                if c.parent != p.id:
                    continue
            elif p.verified_prim is not None:
                sil = parent_sil.get(p.id)
                if sil is None and p.id not in parent_sil:
                    sil = raster_prim(p.verified_prim, (H, W))
                    parent_sil[p.id] = sil
                cy_all, cx_all = np.nonzero(c.vis.a)
                if not np.all(sil[cy_all + c.vis.y0, cx_all + c.vis.x0]):
                    continue
            else:
                continue

            matched = False
            padded = np.pad(c.vis.a, 1)
            for iters in (3, 2):
                er = ndi.binary_erosion(padded, iterations=iters)[1:-1, 1:-1]
                ey, ex = np.nonzero(er)
                if len(ey) < 20:
                    continue
                epy = ey + c.vis.y0
                epx = ex + c.vis.x0
                t = np.clip(np.hypot(epx - cx, epy - cy) / rad, 0.0, 1.0)
                pred = c0[None, :] * (1.0 - t[:, None]) + c1[None, :] * t[:, None]
                actual = img.rgb[epy, epx].astype(float)
                resid = float(np.sqrt(np.mean((pred - actual) ** 2)))
                var = float(np.sqrt(np.mean((actual - actual.mean(axis=0)) ** 2)))
                max_abs = float(np.abs(pred - actual).max())
                if var >= 0.35 and resid <= min(limit_resid, 0.86 * var) and max_abs <= 4.0:
                    matched = True
                break
            if matched:
                absorbed[c.id] = p.id

    if not absorbed:
        return seg

    by_id = {s.id: s for s in seg.shapes}
    merged_masks: dict[int, np.ndarray] = {}
    for cid, pid in absorbed.items():
        if pid not in merged_masks:
            merged_masks[pid] = by_id[pid].vis.to_full((H, W)).copy()
        merged_masks[pid] |= by_id[cid].vis.to_full((H, W))

    shapes: list[Shape] = []
    for s in seg.shapes:
        if s.id in absorbed:
            continue
        if s.id in merged_masks:
            vis = Mask.from_full(merged_masks[s.id])
            shapes.append(Shape(
                s.id, s.color, vis, vis,
                grad=s.grad, verified_prim=s.verified_prim,
            ))
        else:
            shapes.append(s)
    return seg.rebuilt(shapes)


def _grow_radial_bands(seg: Segmentation, img: Loaded, cfg: Config) -> Segmentation:
    """Recover disconnected bands of an affine radial ramp around an existing seed.

    Colour agreement alone cannot merge objects: a common circular silhouette,
    observed occlusion and coverage of every inferred interior pixel must agree.
    Constant-colour foreground details never supply gradient-band evidence.
    """
    from scipy import ndimage as ndi
    from ..geometry import GradientStop, GradientFill, contours_xy, fit_circle
    from .complete import occludes

    H, W = seg.rid.shape
    limit = min(5., cfg.grad_max_residual*255)
    samples = {}
    excluded = {s.id for s in seg.shapes if s.parent is None and s.sil.area >= .6*H*W}
    for s in seg.shapes:
        if s.id in excluded:
            continue
        interior = ndi.binary_erosion(np.pad(s.vis.a, 1), iterations=2)[1:-1, 1:-1]
        y, x = np.nonzero(interior)
        if len(y) < 12:
            continue
        take = np.linspace(0, len(y)-1, min(2048, len(y))).astype(int)
        p = np.c_[x[take]+s.vis.x0, y[take]+s.vis.y0]
        c = img.rgb[p[:, 1], p[:, 0]].astype(float)
        _, counts = np.unique(c, axis=0, return_counts=True)
        if counts.max() >= .3*len(c) or np.sqrt(np.mean((c-c.mean(axis=0))**2)) < .7:
            continue
        samples[s.id] = p, c

    def affine(points, colors):
        fitted, _ = fit_radial_gradient(points, colors)
        if fitted.center is None:
            return None
        radius = np.linalg.norm(points-fitted.center, axis=1)
        if np.ptp(radius) < 8:
            return None
        design = np.c_[np.ones(len(radius)), radius]
        coef = np.linalg.lstsq(design, colors, rcond=None)[0]
        if np.sqrt(np.mean((design @ coef-colors)**2)) > limit:
            return None
        return np.asarray(fitted.center), coef

    for seed in seg.shapes:
        if seed.grad is None or seed.grad.kind != 'radial' or seed.id not in samples:
            continue
        model = affine(*samples[seed.id])
        if model is None:
            continue
        center, coef = model
        ids = {seed.id}
        for s in seg.shapes:
            if s.grad is not None or s.id not in samples:
                continue
            p, c = samples[s.id]
            predicted = np.c_[np.ones(len(p)), np.linalg.norm(p-center, axis=1)] @ coef
            # The radial field must explain spatial colour variation better
            # than a flat fill. Small noise in a matching foreground crater
            # must not turn it into a gradient band merely because RGB is close.
            variation = np.sqrt(np.mean((c-c.mean(axis=0))**2))
            if np.sqrt(np.mean((predicted-c)**2)) <= min(limit, .8*variation):
                ids.add(s.id)
        if len(ids) < 3:
            continue
        p = np.vstack([samples[sid][0] for sid in sorted(ids)])
        c = np.vstack([samples[sid][1] for sid in sorted(ids)])
        shared = affine(p, c)
        if shared is None:
            continue
        center, coef = shared
        if any(np.sqrt(np.mean((np.c_[np.ones(len(pp)), np.linalg.norm(pp-center, axis=1)] @ coef-cc)**2))
               > min(limit, .8*np.sqrt(np.mean((cc-cc.mean(axis=0))**2)))
               for pp, cc in (samples[sid] for sid in ids)):
            continue
        observed = np.isin(seg.rid, list(ids))
        foreign = (seg.rid >= 0) & ~np.isin(seg.rid, list(ids | excluded))
        near = ndi.binary_dilation(foreign, iterations=2)
        free = []
        for contour in contours_xy(observed):
            xy = np.rint(contour).astype(int)
            free.append(contour[~near[xy[:, 1], xy[:, 0]]])
        boundary = np.vstack(free)
        if len(boundary) < 40:
            continue
        primitive, residual, coverage = fit_circle(boundary)
        if residual > .5 or coverage < 1.5*np.pi or primitive.rx >= 2*max(H, W):
            continue
        silhouette = raster_prim(primitive, (H, W))
        extra = silhouette & ~observed
        if (np.count_nonzero(observed & ~silhouette) > .01*observed.sum()
                or np.count_nonzero(extra & foreign) < .95*max(1, extra.sum())
                or np.any(extra & ~foreign & ndi.binary_erosion(silhouette, iterations=2))):
            continue
        vis = Mask.from_full(observed)
        if not any(s.id not in ids | excluded and touches(vis, s.vis, (H, W), 2)
                   and occludes(vis, s.vis, (H, W)) for s in seg.shapes):
            continue
        radius = float(np.linalg.norm(np.array([primitive.cx, primitive.cy])-center)+primitive.rx+1)
        endpoints = np.array([coef[0], coef[0]+radius*coef[1]])
        if endpoints.min() < 0 or endpoints.max() > 255:
            continue
        grad = GradientFill('radial', [GradientStop(0., tuple(np.round(endpoints[0]).astype(int))),
                                      GradientStop(1., tuple(np.round(endpoints[1]).astype(int)))],
                            center=tuple(center), radius=radius)
        joint = Shape(seed.id, _stopcurve_color(grad, .5), vis, vis, grad=grad, verified_prim=primitive)
        shapes = [joint if s.id == seed.id else s for s in seg.shapes if s.id == seed.id or s.id not in ids]
        return seg.rebuilt(shapes)
    return seg


def _ramp_signature(full: np.ndarray, rgb: np.ndarray, gmag: np.ndarray) -> bool:
    """True when a region's visible pixels look like one smooth colour ramp rather than
    flat art or a posterized band: a wide luma span, a low interior Lab-gradient median
    (smooth, not noisy), a high unique-colour mass and almost no single repeated colour."""
    ys, xs = np.nonzero(full)
    C = rgb[ys, xs]
    luma = C @ _LUMA
    if float(luma.max() - luma.min()) < RAMP_MIN_LUMA_SPAN:
        return False
    packed = (C[:, 0].astype(np.uint32) << 16) | (C[:, 1].astype(np.uint32) << 8) | C[:, 2].astype(np.uint32)
    _, counts = np.unique(packed, return_counts=True)
    if len(counts) / len(C) < RAMP_MIN_UNIQUE_FRAC:
        return False
    if counts.max() / len(C) > RAMP_MAX_REPEAT_FRAC:
        return False
    interior = ndi.binary_erosion(full, iterations=2)
    sample = interior if interior.any() else full
    return float(np.median(gmag[sample])) <= RAMP_MAX_LAB_GRAD


def detect_ramp_region(seg: Segmentation, img: Loaded, cfg: Config) -> Segmentation:
    """Pre-pass (R4): recover a smooth single ramp the palette collapsed into one flat
    region. A ramp whose colours never repeat (a shaded orb on a flat ground) yields no
    palette entry of its own, so segment() emits it as one region carrying the ground's
    flat colour. Here we detect that region by its smooth-ramp signature, carve the ramp
    blob out of its flat surround, fit the EXISTING radial/linear gradient on the blob's
    raw pixels, and -- only when the fit is within `grad_max_residual` -- replace the one
    region with a gradient Shape (the blob) plus the flat remainder.

    Additive by construction: flat art, discrete palettes and already-posterized ramps all
    carry a large repeated-colour mass, so they fail `_ramp_signature` and flow unchanged
    into detect()'s band path. The gradient gates (`grad_max_residual`) are unchanged.
    Returns a re-indexed Segmentation; palette passes through unchanged."""
    H, W = img.alpha.shape
    rgb = img.rgb.astype(np.float32)
    lab = _segment._lab(img.rgb)
    gx = cv2.Sobel(lab, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(lab, cv2.CV_32F, 0, 1, ksize=3)
    gmag = np.sqrt((gx * gx + gy * gy).sum(axis=2))
    min_area = RAMP_MIN_AREA_FRAC * H * W

    shapes = list(seg.shapes)
    changed = False
    for s in list(seg.shapes):
        if s.grad is not None:
            continue
        full = s.vis.to_full((H, W))
        if int(full.sum()) < min_area or not _ramp_signature(full, rgb, gmag):
            continue
        # Separate the ramp blob from the flat remainder painted in the region's own
        # colour. The blob is the largest 4-connected run of pixels away from that colour.
        color = np.array(s.color, np.float32)
        away = full & (np.linalg.norm(rgb - color, axis=2) > 16.0)
        lbl, n = ndi.label(away, structure=_CONN4)
        if n == 0:
            continue
        sizes = ndi.sum(np.ones_like(lbl), lbl, index=range(1, n + 1))
        blob = ndi.binary_fill_holes(lbl == (1 + int(np.argmax(sizes)))) & full
        interior = ndi.binary_erosion(blob, iterations=3)
        if interior.sum() < 50:
            continue
        iy, ix = np.nonzero(interior)
        P = np.c_[ix, iy].astype(float)
        C = rgb[iy, ix]
        if len(P) > GRAD_FIT_SAMPLES:
            idx = np.random.default_rng(0).choice(len(P), GRAD_FIT_SAMPLES, replace=False)
            P, C = P[idx], C[idx]
        gl, rl = fit_linear_gradient(P, C)
        gr, rr = fit_radial_gradient(P, C)
        grad, residual = (gl, rl) if rl <= rr else (gr, rr)   # ties -> linear (simpler model)
        if residual > cfg.grad_max_residual:
            continue

        blob_mask = Mask.from_full(blob)
        survivors = [Shape(id=0, color=_stopcurve_color(grad, 0.5), vis=blob_mask,
                           full=blob_mask, grad=grad)]
        remainder = full & ~blob
        if remainder.any():
            rlbl, rn = ndi.label(remainder, structure=_CONN4)
            for k in range(1, rn + 1):
                rm = Mask.from_full(rlbl == k)
                survivors.append(Shape(id=0, color=s.color, vis=rm, full=rm))
        i = shapes.index(s)
        shapes[i:i + 1] = survivors
        changed = True

    if not changed:
        return seg
    return _reindex(shapes, seg)


def _fit_single_shape_gradients(shapes: list[Shape], img: Loaded, cfg: Config) -> None:
    """Attach a linear/radial gradient to any single non-background shape whose eroded
    interior clearly carries a smooth colour ramp rather than a flat fill.

    Complements the multi-band path: shaded regions that quantize into fewer than
    ``grad_min_bands`` shapes are otherwise left flat even when a simple ramp cuts
    interior colour error by >45% over the flat mean.
    """
    H, W = img.alpha.shape
    min_px = max(250, round(cfg.grad_min_frac * H * W))
    max_px = round(0.4 * H * W)
    for s in shapes:
        if s.grad is not None or s.vis.empty():
            continue
        if s.vis.area < min_px or s.vis.area >= max_px:
            continue
        interior = ndi.binary_erosion(np.pad(s.vis.a, 1), iterations=2)[1:-1, 1:-1]
        ys, xs = np.nonzero(interior)
        if len(ys) < 120:
            continue
        P = np.c_[xs + s.vis.x0, ys + s.vis.y0].astype(float)
        C = img.rgb[ys + s.vis.y0, xs + s.vis.x0].astype(float)
        if len(P) > GRAD_FIT_SAMPLES:
            idx = np.random.default_rng(0).choice(len(P), GRAD_FIT_SAMPLES, replace=False)
            P, C = P[idx], C[idx]
        flat_rmse = float(np.sqrt(np.mean((C - C.mean(axis=0)) ** 2)) / 255.0)
        if flat_rmse < 0.025:
            continue
        gl, rl = fit_linear_gradient(P, C)
        gr, rr = fit_radial_gradient(P, C)
        grad, resid = (gl, rl) if rl <= rr else (gr, rr)
        if len(grad.stops) < 2:
            continue
        stops_rgb = np.array([st.rgb for st in grad.stops], float)
        span = float(np.linalg.norm(stops_rgb[-1] - stops_rgb[0]))
        if span >= 20.0 and resid <= min(cfg.grad_max_residual, 0.55 * flat_rmse):
            s.grad = grad


def _consolidate_nondark_bands(shapes: list[Shape], img: Loaded, cfg: Config) -> list[Shape]:
    """Greedily merge adjacent non-dark thin shading bands (luma >= 45, Lab dE <= 28)
    when their combined pixels fit a single smooth linear or radial gradient cleanly.

    Dark outlines (e.g. navy/black strokes with luma < 45) are strictly excluded so
    band consolidation never eats into object outlines.
    """
    H, W = img.alpha.shape
    max_area = round(0.08 * H * W)
    by_id: dict[int, Shape] = {}
    labs: dict[int, np.ndarray] = {}
    eligible_ids: list[int] = []
    for s in shapes:
        if s.grad is not None or s.is_background or s.vis.empty() or s.vis.area > max_area:
            continue
        luma = 0.299 * s.color[0] + 0.587 * s.color[1] + 0.114 * s.color[2]
        if luma < 45.0:
            continue
        # Protect solid flat objects (e.g. orbit rings/ellipses) whose interior has no ramp variation.
        if s.vis.area >= 120:
            interior = ndi.binary_erosion(np.pad(s.vis.a, 1), iterations=1)[1:-1, 1:-1]
            iy, ix = np.nonzero(interior)
            if len(iy) >= 40:
                ci = img.rgb[iy + s.vis.y0, ix + s.vis.x0].astype(float)
                ind_rmse = float(np.sqrt(np.mean((ci - ci.mean(axis=0)) ** 2)) / 255.0)
                if ind_rmse < 0.010:
                    continue
        by_id[s.id] = s
        labs[s.id] = _lab_of(np.array(s.color, dtype=np.uint8))
        eligible_ids.append(s.id)

    if len(eligible_ids) < 2:
        return shapes

    elig_shapes = [by_id[sid] for sid in eligible_ids]
    nb = bbox_neighbours([s.vis for s in elig_shapes], gap=2)
    pairs: list[tuple[float, int, int]] = []
    for i, a in enumerate(elig_shapes):
        for j in nb[i]:
            if j <= i:
                continue
            b = elig_shapes[j]
            de = float(np.linalg.norm(labs[a.id] - labs[b.id]))
            if de <= 28.0 and touches(a.vis, b.vis, (H, W), gap=2):
                pairs.append((de, a.id, b.id))
    pairs.sort()

    parent = {sid: sid for sid in eligible_ids}
    members: dict[int, list[Shape]] = {sid: [by_id[sid]] for sid in eligible_ids}
    group_grad: dict[int, object | None] = {sid: by_id[sid].grad for sid in eligible_ids}
    group_color: dict[int, tuple[int, int, int]] = {sid: by_id[sid].color for sid in eligible_ids}

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    merged_any = False
    for _de, a_id, b_id in pairs:
        ra, rb = find(a_id), find(b_id)
        if ra == rb:
            continue
        combined = members[ra] + members[rb]
        total_area = sum(s.vis.area for s in combined)
        if total_area > max_area:
            continue
        acc = np.zeros((H, W), bool)
        for s in combined:
            acc |= s.vis.to_full((H, W))
        ys, xs = np.nonzero(acc)
        if len(ys) < 120:
            continue
        P = np.c_[xs, ys].astype(float)
        C = img.rgb[ys, xs].astype(float)
        if len(P) > GRAD_FIT_SAMPLES:
            idx = np.random.default_rng(0).choice(len(P), GRAD_FIT_SAMPLES, replace=False)
            P, C = P[idx], C[idx]
        flat_rmse = float(np.sqrt(np.mean((C - C.mean(axis=0)) ** 2)) / 255.0)
        gl, rl = fit_linear_gradient(P, C)
        gr, rr = fit_radial_gradient(P, C)
        grad, resid = (gl, rl) if rl <= rr else (gr, rr)
        if len(grad.stops) < 2:
            continue
        stops_rgb = np.array([st.rgb for st in grad.stops], float)
        span = float(np.linalg.norm(stops_rgb[-1] - stops_rgb[0]))
        if grad.kind == "linear" and resid <= cfg.grad_max_residual and span >= 15.0 and resid <= 0.65 * flat_rmse and _de <= 24.0:
            parent[rb] = ra
            members[ra] = combined
            group_grad[ra] = grad
            group_color[ra] = _stopcurve_color(grad, 0.5)
            del members[rb]
            merged_any = True

    if not merged_any:
        return shapes

    out = [s for s in shapes if s.id not in by_id]
    for root_id, grp in members.items():
        if len(grp) == 1:
            out.append(grp[0])
            continue
        acc = np.zeros((H, W), bool)
        for s in grp:
            acc |= s.vis.to_full((H, W))
        merged_vis = Mask.from_full(acc)
        out.append(Shape(
            id=0, color=group_color[root_id], vis=merged_vis, full=merged_vis, grad=group_grad[root_id],
        ))
    return out


def detect(seg: Segmentation, img: Loaded, cfg: Config) -> Segmentation:
    """Merge groups of thin flat bands that form one smooth ramp into a single Shape
    carrying a GradientFill. Returns a NEW Segmentation with a re-indexed shapes list
    (id == index) and a rebuilt rid map; palette passes through unchanged."""
    seg = detect_ramp_region(seg, img, cfg)
    H, W = img.alpha.shape
    components = _find_components(seg, img, cfg)

    survivors: list[Shape] = []
    claimed: set[int] = set()
    for comp in components:
        acc = np.zeros((H, W), bool)
        for b in comp["members"]:
            acc |= b.vis.to_full((H, W))
            claimed.add(b.id)
        merged_vis = Mask.from_full(acc)
        survivors.append(Shape(id=0, color=comp["color"], vis=merged_vis, full=merged_vis,
                               grad=comp["grad"]))
    for s in seg.shapes:
        if s.id not in claimed:
            survivors.append(s)

    survivors = _consolidate_nondark_bands(survivors, img, cfg)
    _fit_single_shape_gradients(survivors, img, cfg)
    return _reindex(survivors, seg)
