"""Approximate intrinsic stroke descriptors from a dark-on-light text run."""
import cv2
import numpy as np


def describe(image):
    gray = np.asarray(image, dtype=np.uint8)
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_RGB2GRAY)
    if gray.ndim != 2:
        raise ValueError('Expected grayscale or RGB image')
    ys, xs = np.where(gray < 180)
    if not len(xs):
        return None
    ink = gray[ys.min():ys.max()+1, xs.min():xs.max()+1]
    if min(ink.shape) < 3:
        return None
    height, width = ink.shape
    ink = cv2.resize(ink, (max(3, round(width * 96 / height)), 96), interpolation=cv2.INTER_AREA)
    mask = (ink < 180).astype(np.uint8)
    distance = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    ridge = (distance > 0) & (distance >= cv2.dilate(distance, np.ones((3, 3), np.uint8)))
    widths = 2 * distance[ridge]
    if len(widths) < 10:
        return None
    smooth = cv2.GaussianBlur(mask.astype(np.float32), (5, 5), 1.)
    gx = cv2.Sobel(smooth, cv2.CV_32F, 1, 0, ksize=3) / 8
    gy = cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3) / 8
    tensor = [cv2.GaussianBlur(v, (15, 15), 2.5) for v in (gx*gx, gy*gy, gx*gy)]
    xx, yy, xy = tensor
    energy = xx + yy
    coherence = np.sqrt((xx-yy)**2 + 4*xy**2) / np.maximum(energy, 1e-8)
    angle = .5 * np.arctan2(2*xy, xx-yy)
    oriented = ridge & (coherence > .5) & (energy > .0001)
    vertical = 2 * distance[oriented & (np.abs(angle) < np.pi/6)]
    horizontal = 2 * distance[oriented & (np.abs(angle) > np.pi/3)]
    contrast_valid = len(vertical) >= 10 and len(horizontal) >= 10
    contrast = float(np.log(np.median(vertical) / np.median(horizontal))) if contrast_valid else 0.
    # Vertical edge tangent tilt, with opposite gradient signs mapped together.
    edge = (np.abs(gx) > .04) & (np.abs(gy) < .58 * np.abs(gx))
    tilts = np.arctan2(-gy[edge] * np.sign(gx[edge]), np.abs(gx[edge]))
    slant = float(np.median(tilts)) if len(tilts) >= 10 else 0.
    return {'log_stroke': float(np.log(np.median(widths) / 96)), 'contrast': contrast,
            'slant': slant, 'density': float(mask.mean()), 'contrast_valid': bool(contrast_valid)}


def difference(left, right):
    if left is None or right is None:
        return None
    return [abs(left['log_stroke'] - right['log_stroke']),
            abs(left['contrast'] - right['contrast']) if left['contrast_valid'] and right['contrast_valid'] else 0.,
            abs(left['slant'] - right['slant']), abs(left['density'] - right['density'])]
