"""The treble and double rings: where they are in the picture, and that everything uses the same borders.   python tests/test_rings.py"""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
from dartcounter.board import DRAWN, RingMap, board_point, overlay_data, score_from_board
from dartcounter.game import spot_for

SCALE, MID = 4.0, (800, 800)        # pixels per mm, and the bull in the picture
RED, GREEN = (60, 60, 200), (60, 160, 60)
BLACK, WHITE = (45, 45, 45), (215, 215, 215)
REAL = (98.5, 107.5, 161.5, 170.5)  # the wires in the drawn picture


def picture(*beside):
    """A drawn board. `beside`: (from angle, to angle, from mm, to mm, colour) = something printed on it there."""
    im = np.full((1600, 1600, 3), 45, np.uint8)
    def disc(r, colour, a=0, b=360):
        cv2.ellipse(im, MID, (int(r * SCALE), int(r * SCALE)), 0, a - 90, b - 90, colour, -1, cv2.LINE_AA)
    for r, colours in ((170, (RED, GREEN)), (162, (BLACK, WHITE)), (107, (RED, GREEN)), (99, (BLACK, WHITE))):
        for k in range(20):
            disc(r, colours[k % 2], 18 * k - 9, 18 * k + 9)
    for r in REAL:
        cv2.circle(im, MID, int(r * SCALE), (190, 190, 190), int(SCALE), cv2.LINE_AA)
    disc(16, GREEN); disc(6, RED)
    for a, b, r0, r1, colour in beside:
        edge = [[board_point(t, r) for t in np.linspace(a, b, 30)] for r in (r0, r1)]
        cv2.fillPoly(im, [np.int32(np.array(edge[0] + edge[1][::-1]) * SCALE + MID)], colour, cv2.LINE_AA)
    return im


def calibration(dx=0.0, dy=0.0):
    """Picture -> board, with the middle of the board clicked (dx, dy) mm beside the bull."""
    return np.array([[1 / SCALE, 0, -MID[0] / SCALE + dx], [0, 1 / SCALE, -MID[1] / SCALE + dy], [0, 0, 1]], dtype=np.float64)


def test_rings_are_found_in_the_picture_although_the_calibration_is_a_little_off():
    im = picture()
    for dx, dy in ((0, 0), (1.5, 0), (-1, 1.2)):
        rings = RingMap(calibration(dx, dy), im)
        assert rings.ok
        for a in range(0, 360, 10):
            for k, real in enumerate(REAL):
                x, y = board_point(a, real)
                x, y = x + dx, y + dy                            # (this point of the wire, as this calibration sees it)
                assert abs(rings.rings_at(x, y)[k] - math.hypot(x, y)) < 0.35, (dx, dy, a, k, rings.rings_at(x, y))


def test_print_and_shadow_beside_a_ring_do_not_move_its_border():
    """(24 Dec: the line of the double bulged over red print and the numbers beside it, up to 4 mm)"""
    rings = RingMap(calibration(), picture((20, 45, 169, 173, RED), (200, 215, 169, 172, GREEN), (300, 325, 104, 108, (40, 40, 40))))
    for a in range(0, 360, 5):
        for found, real in zip(rings.rings_at(*board_point(a, 1)), REAL):
            assert abs(found - real) < 0.5, (a, found, real)


def test_without_a_picture_of_the_rings_the_standard_sizes_count():
    grey = np.full((1600, 1600, 3), 90, np.uint8)
    for rings in (RingMap(calibration(), grey), RingMap(calibration(), None)):
        assert not rings.ok and score_from_board(*board_point(0, 103), rings.rings_at(0, -1)) == ("T20", 60)
        assert score_from_board(*board_point(0, 161), rings.rings_at(0, -1)) == ("D20", 40)       # (8 mm between the wires)
        assert score_from_board(*board_point(0, 160), rings.rings_at(0, -1)) == ("20", 20)


def test_the_guide_lines_are_the_borders_that_count():
    im, H = picture(), calibration(1.5, -1)
    lines = {r["name"]: r["pts"] for r in overlay_data(H, im)["rings"]}
    rings = RingMap(H, im)
    for k, name in enumerate(("triple_inner", "triple_outer", "double_inner", "double_outer")):
        for px, py in lines[name]:
            x, y = px / SCALE + H[0, 2], py / SCALE + H[1, 2]
            assert abs(math.hypot(x, y) - rings.rings_at(x, y)[k]) < 0.15, (name, x, y)
            assert abs(math.hypot(px - MID[0], py - MID[1]) / SCALE - REAL[k]) < 0.45, (name, px, py)      # on the real ring


def test_the_dot_on_the_screen_lies_in_the_ring_that_was_scored():
    rings = RingMap(calibration(1.5, 0), picture())
    for a in range(3, 360, 9):
        for r in np.arange(20, 185, 0.7):
            x, y = board_point(a, r)
            label = score_from_board(x, y, rings.rings_at(x, y))[0]
            dot = rings.to_standard(x, y)
            assert score_from_board(*dot, DRAWN)[0] == label, (a, r, label, dot)
            if label != "Miss":
                assert math.dist(spot_for(label, dot), dot) < 1e-6, (a, r, label)       # (not moved to the middle of the field)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
