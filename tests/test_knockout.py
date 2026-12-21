"""Remove background knocks out the background colour inside the artwork too."""
import cv2
import numpy as np

from plate.config import Config
from plate.scene import Loaded
from plate.stages.knockout import knockout
from plate.stages.segment import segment

NAVY = (24, 46, 76)
WHITE = (255, 255, 255)


def _scene():
    img = np.full((400, 400, 3), 255, np.uint8)
    # Two open rings (arcs with gaps, like the Lantern's): the space between and
    # inside them is the background itself.
    for radius, thick in ((170, 14), (145, 10)):
        cv2.ellipse(img, (200, 200), (radius, radius), 0, 200, 340, NAVY, thick, cv2.LINE_AA)
        cv2.ellipse(img, (200, 200), (radius, radius), 0, 20, 160, NAVY, thick, cv2.LINE_AA)
    cv2.ellipse(img, (120, 200), (22, 32), 0, 0, 360, NAVY, 12, cv2.LINE_AA)  # an "O" with a counter
    card = np.array([[230, 150], [300, 140], [310, 240], [240, 250]], np.int32)
    cv2.fillPoly(img, [card], NAVY, cv2.LINE_AA)                          # navy frame
    cv2.fillPoly(img, [card + np.array([[6, 6], [-6, 6], [-6, -6], [6, -6]])], WHITE, cv2.LINE_AA)  # white card
    cv2.drawMarker(img, (270, 180), NAVY, cv2.MARKER_STAR, 26, 5)        # content on the card
    cv2.line(img, (255, 215), (285, 225), NAVY, 6, cv2.LINE_AA)
    cv2.circle(img, (165, 290), 34, NAVY, -1, cv2.LINE_AA)               # wide disc with a white dot
    cv2.circle(img, (165, 290), 6, WHITE, -1, cv2.LINE_AA)
    return img


def _knocked(img):
    cfg = Config(remove_background=True)
    loaded = Loaded(img, np.full(img.shape[:2], 255, np.uint8), img.shape[1::-1], 1.0)
    return knockout(segment(loaded, cfg), loaded, cfg).rid


def test_background_shows_through_counters_and_ring_gaps():
    rid = _knocked(_scene())
    for x, y in [(5, 5), (200, 43), (200, 357), (120, 200), (200, 120)]:
        # outside, between the rings, inside the rings, the "O" counter
        assert rid[y, x] == -1, (x, y)


def test_a_white_dot_deep_inside_a_wide_disc_stays_painted():
    assert _knocked(_scene())[290, 165] >= 0


def test_a_card_of_the_background_colour_with_art_on_it_stays_painted():
    rid = _knocked(_scene())
    assert rid[160, 250] >= 0        # white card around its star
    assert rid[236, 293] >= 0


def test_without_remove_background_nothing_is_knocked_out():
    img = _scene()
    seg = segment(Loaded(img, np.full(img.shape[:2], 255, np.uint8), img.shape[1::-1], 1.0), Config())
    assert (seg.rid >= 0).all()


def test_a_background_holding_a_smooth_ramp_is_not_a_matte():
    """Segmentation leaves the real radial-gradient orb inside the background region
    for the gradient stage to separate; knocking that region out erased the orb and
    left an empty SVG."""
    from pathlib import Path

    from plate.imageio import load_image

    path = Path(__file__).resolve().parents[1] / "samples/real/real_radial_orb.png"
    cfg = Config(remove_background=True)
    img = load_image(path, cfg)
    rid = knockout(segment(img, cfg), img, cfg).rid
    h, w = rid.shape
    assert rid[h // 2, w // 2] >= 0


def test_a_stripe_around_a_disc_stays_painted():
    """A cream stripe between a badge's outer ring and its disc encloses the disc: it
    is part of the badge, not background showing through."""
    img = np.full((300, 300, 3), 255, np.uint8)
    cv2.circle(img, (150, 150), 120, NAVY, -1, cv2.LINE_AA)
    cv2.circle(img, (150, 150), 92, WHITE, 8, cv2.LINE_AA)
    rid = _knocked(img)
    assert rid[5, 5] == -1 and rid[150, 58] >= 0
