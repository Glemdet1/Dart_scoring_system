"""Dartboard geometry (mm), scoring of a board position, and drawing the ring overlay."""
import math

import cv2
import numpy as np


# Standard dartboard, clockwise from the top. Radii in mm.
NUMBERS = [20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5]
R_BULL_IN, R_BULL_OUT = 6.35, 15.9
R_TRIPLE_IN, R_TRIPLE_OUT = 99.0, 107.0
R_DOUBLE_IN, R_DOUBLE_OUT = 162.0, 170.0


def board_point(angle_deg, r):
    """Point on the flat board (mm). Origin = bull, x right, y down, 20 at top.
    Angle is measured clockwise from the top."""
    t = math.radians(angle_deg)
    return (r * math.sin(t), -r * math.cos(t))


def score_from_board(x, y):
    """Return (label, points) for a point in board coordinates (mm)."""
    r = math.hypot(x, y)
    if r <= R_BULL_IN:
        return "Bull 50", 50
    if r <= R_BULL_OUT:
        return "25", 25
    if r > R_DOUBLE_OUT:
        return "Miss", 0
    ang = math.degrees(math.atan2(x, -y)) % 360
    n = NUMBERS[int(((ang + 9) % 360) // 18)]
    if R_TRIPLE_IN < r <= R_TRIPLE_OUT:
        return f"T{n}", 3 * n
    if R_DOUBLE_IN < r:
        return f"D{n}", 2 * n
    return f"{n}", n


# ---- calibration targets ---------------------------------------------------
# The four wires between segments that are 90 degrees apart.
BOUNDARIES = [("20 and 1", 9), ("6 and 10", 99), ("3 and 19", 189), ("11 and 14", 279)]


def build_steps():
    steps = []
    for r, what in [(R_DOUBLE_OUT, "OUTER edge of the DOUBLE ring"),
                    (R_TRIPLE_OUT, "OUTER edge of the TRIPLE ring")]:
        for name, ang in BOUNDARIES:
            steps.append((f"{what}, on the wire between {name}", board_point(ang, r)))
    steps.append(("exact CENTER of the bullseye", (0.0, 0.0)))
    return steps


STEPS = build_steps()


def compute_homography(img_pts, board_pts):
    src = np.array(img_pts, dtype=np.float32)
    dst = np.array(board_pts, dtype=np.float32)
    H, _ = cv2.findHomography(src, dst, 0)
    if H is None:
        return None, None
    back = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(-1, 2)
    err = float(np.mean(np.linalg.norm(back - dst, axis=1)))
    return H, err


def put_text(img, text, org, scale=0.6, color=(255, 255, 255), thick=1):
    x, y = org
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1), (0, -2), (0, 2), (-2, 0), (2, 0)):
        cv2.putText(img, text, (x + dx, y + dy), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thick, cv2.LINE_AA)
    cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def draw_loupe(img, pos, size=40, zoom=6):
    h, w = img.shape[:2]
    x = int(min(max(pos[0], 0), w - 1))
    y = int(min(max(pos[1], 0), h - 1))
    half = size // 2
    padded = cv2.copyMakeBorder(img, half, half, half, half, cv2.BORDER_CONSTANT)
    crop = padded[y:y + size, x:x + size]
    big = cv2.resize(crop, (size * zoom, size * zoom), interpolation=cv2.INTER_CUBIC)
    c = size * zoom // 2
    cv2.line(big, (c, 0), (c, c - 8), (0, 255, 255), 1)
    cv2.line(big, (c, c + 8), (c, size * zoom), (0, 255, 255), 1)
    cv2.line(big, (0, c), (c - 8, c), (0, 255, 255), 1)
    cv2.line(big, (c + 8, c), (size * zoom, c), (0, 255, 255), 1)
    cv2.rectangle(big, (0, 0), (size * zoom - 1, size * zoom - 1), (255, 255, 255), 2)
    bh, bw = big.shape[:2]
    ox = w - bw - 10 if x < w // 2 else 10
    img[10:10 + bh, ox:ox + bw] = big


def draw_overlay(img, H):
    Hinv = np.linalg.inv(H)

    def proj(pts):
        a = np.array(pts, dtype=np.float32).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(a, Hinv).reshape(-1, 2)

    rings = [(R_BULL_IN, (0, 0, 255)), (R_BULL_OUT, (0, 255, 0)),
             (R_TRIPLE_IN, (255, 200, 0)), (R_TRIPLE_OUT, (255, 200, 0)),
             (R_DOUBLE_IN, (0, 200, 255)), (R_DOUBLE_OUT, (0, 200, 255))]
    for r, col in rings:
        pts = proj([board_point(a, r) for a in np.linspace(0, 360, 181)])
        cv2.polylines(img, [pts.astype(np.int32)], True, col, 1, cv2.LINE_AA)
    for k in range(20):
        a = 9 + 18 * k
        p = proj([board_point(a, R_BULL_OUT), board_point(a, R_DOUBLE_OUT)]).astype(np.int32)
        cv2.line(img, tuple(p[0]), tuple(p[1]), (255, 0, 255), 1, cv2.LINE_AA)
    for k, n in enumerate(NUMBERS):
        p = proj([board_point(18 * k, 188)])[0]
        (tw, th), _ = cv2.getTextSize(str(n), cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        put_text(img, str(n), (int(p[0] - tw / 2), int(p[1] + th / 2)), 0.5, (0, 255, 255))


def overlay_data(H, n_ring=120):
    """The same drawing as draw_overlay, but as data (image pixels) for the browser:
    rings as closed polylines (first point repeated at the end), 20 wires, 20 number positions."""
    Hinv = np.linalg.inv(H)

    def proj(pts):
        a = np.array(pts, dtype=np.float32).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(a, Hinv).reshape(-1, 2)

    def rnd(p):
        return [round(float(p[0]), 1), round(float(p[1]), 1)]

    rings = []
    for name, r in (("bull_inner", R_BULL_IN), ("bull_outer", R_BULL_OUT),
                    ("triple_inner", R_TRIPLE_IN), ("triple_outer", R_TRIPLE_OUT),
                    ("double_inner", R_DOUBLE_IN), ("double_outer", R_DOUBLE_OUT)):
        pts = proj([board_point(a, r) for a in np.linspace(0, 360, n_ring + 1)])
        rings.append({"name": name, "pts": [rnd(p) for p in pts]})
    wires = []
    for k in range(20):
        a = 9 + 18 * k
        p = proj([board_point(a, R_BULL_OUT), board_point(a, R_DOUBLE_OUT)])
        wires.append([rnd(p[0]), rnd(p[1])])
    numbers = []
    for k, n in enumerate(NUMBERS):
        p = proj([board_point(18 * k, 188)])[0]
        numbers.append({"n": n, "x": round(float(p[0]), 1), "y": round(float(p[1]), 1)})
    return {"rings": rings, "wires": wires, "numbers": numbers}


# ---- app -------------------------------------------------------------------
