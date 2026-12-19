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


def score_from_board(x, y, rings=None):
    """Return (label, points) for a point in board coordinates (mm).
    `rings`: (treble in, treble out, double in, double out) in mm where this point's segment really has its
    wires (measured in the picture, see RingMap); without it the standard sizes are used."""
    r = math.hypot(x, y)
    if r <= R_BULL_IN:
        return "Bull 50", 50
    if r <= R_BULL_OUT:
        return "25", 25
    t_in, t_out, d_in, d_out = rings if rings is not None else (R_TRIPLE_IN, R_TRIPLE_OUT, R_DOUBLE_IN, R_DOUBLE_OUT)
    if r > d_out:
        return "Miss", 0
    ang = math.degrees(math.atan2(x, -y)) % 360
    n = NUMBERS[int(((ang + 9) % 360) // 18)]
    if t_in < r <= t_out:
        return f"T{n}", 3 * n
    if d_in < r:
        return f"D{n}", 2 * n
    return f"{n}", n


class RingMap:
    """Where the treble and double rings really are, measured all around the board in the picture of the
    empty board. The calibration (9 clicked points) can be 1-2 mm off in places, and the rings are only
    8 mm wide; so instead of trusting the standard sizes, the red/green rings themselves are found along
    720 lines from the bull outwards (their colour edges, to a tenth of a mm), and a dart is scored against
    those. Each edge is the inside of a wire: the wire's middle lies `wire` mm further out of the ring."""

    STEP = 0.5            # degrees between measuring lines
    WIRE = 0.5            # mm from the colour edge to the middle of the wire

    def __init__(self, H, picture, src_w):
        self.ok = False
        self.edges = None
        try:
            self._measure(H, picture, src_w)
        except Exception:
            self.ok = False

    def _measure(self, H, picture, src_w):
        sc = picture.shape[1] / float(src_w)
        sat = cv2.GaussianBlur(cv2.cvtColor(picture, cv2.COLOR_BGR2HSV)[:, :, 1], (3, 3), 0).astype(np.float32)
        rs = np.arange(85.0, 185.0, 0.1, dtype=np.float32)
        th = np.radians(np.arange(0, 360, self.STEP, dtype=np.float32) + self.STEP / 2)
        bx = np.sin(th)[:, None] * rs[None, :]
        by = -np.cos(th)[:, None] * rs[None, :]
        pts = cv2.perspectiveTransform(np.stack([bx, by], -1).reshape(-1, 1, 2), np.linalg.inv(H)).reshape(len(th), len(rs), 2) * sc
        prof = cv2.remap(sat, pts[..., 0].astype(np.float32), pts[..., 1].astype(np.float32), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        edges = np.full((len(th), 4), np.nan, np.float32)
        for j, c in enumerate((103.0, 166.0)):
            band = (rs > c - 2) & (rs < c + 2)
            flank = ((rs > c - 9) & (rs < c - 6)) | ((rs > c + 6) & (rs < c + 9))
            hi, lo = np.median(prof[:, band], 1), np.median(prof[:, flank], 1)
            thr = (hi + lo) / 2
            ic = int(np.searchsorted(rs, c))
            for side in (0, 1):    # 0: inner edge (walk inwards), 1: outer edge (walk outwards)
                idx = np.arange(ic, ic - 75, -1) if side == 0 else np.arange(ic, ic + 75)
                seg = prof[:, idx]
                below = seg < thr[:, None]
                first = np.argmax(below, 1)
                okk = below.any(1) & (first > 0) & (hi - lo >= 25)
                k = np.clip(first, 1, len(idx) - 1)
                a = seg[np.arange(len(th)), k - 1]; b = seg[np.arange(len(th)), k]
                frac = np.clip((a - thr) / np.maximum(a - b, 1e-3), 0, 1)
                pos = rs[idx[k - 1]] + (-1 if side == 0 else 1) * 0.1 * frac
                edges[okk, 2 * j + side] = pos[okk]
            w = edges[:, 2 * j + 1] - edges[:, 2 * j]
            bad = ~((w > 6.5) & (w < 11.0))
            edges[bad, 2 * j:2 * j + 2] = np.nan
        if (np.isfinite(edges).mean(0) < 0.3).any():
            return        # (too little of a ring was found: keep the standard sizes)
        # smooth around the board (circular median over +-4 degrees), fill gaps from the neighbours
        n = len(th); win = int(4 / self.STEP)
        out = np.empty_like(edges)
        for c in range(4):
            v = edges[:, c]
            ext = np.concatenate([v[-win:], v, v[:win]])
            for i in range(n):
                s = ext[i:i + 2 * win + 1]
                s = s[np.isfinite(s)]
                out[i, c] = np.median(s) if len(s) else np.nan
            if not np.isfinite(out[:, c]).all():
                good = np.where(np.isfinite(out[:, c]))[0]
                out[:, c] = np.interp(np.arange(n), good, out[good, c], period=n)
        self.edges = out
        self.ok = True

    def to_standard(self, x, y):
        """The same board point, moved radially so that it lies in the same ring of a standard board as it does
        on the measured rings (so the scoreboard drawing always shows the dot in the ring that was scored)."""
        e = self.rings_at(x, y)
        r = math.hypot(x, y)
        if e is None or r < 1e-6:
            return x, y
        k = float(np.interp(r, [0, R_BULL_OUT, e[0], e[1], e[2], e[3], e[3] + 100],
                            [0, R_BULL_OUT, R_TRIPLE_IN, R_TRIPLE_OUT, R_DOUBLE_IN, R_DOUBLE_OUT, R_DOUBLE_OUT + 100])) / r
        return x * k, y * k

    def rings_at(self, x, y):
        """(treble in, treble out, double in, double out) in mm at board point (x, y): the wires' middles."""
        if not self.ok:
            return None
        ang = math.degrees(math.atan2(x, -y)) % 360
        e = self.edges[int(ang / self.STEP) % len(self.edges)]
        w = self.WIRE
        return (float(e[0]) - w, float(e[1]) + w, float(e[2]) - w, float(e[3]) + w)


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
