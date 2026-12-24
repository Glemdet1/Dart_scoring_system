"""The dartboard: its fields and their sizes in mm, what a point on it scores, and the calibration."""
import math

import cv2
import numpy as np

# Standard dartboard, clockwise from the top. Radii in mm, to the wires (the 8 mm that the rules give a ring are the space
# between its two wires, so from wire to wire it is wider).
NUMBERS = [20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5]
R_BULL_IN, R_BULL_OUT = 6.35, 15.9
R_TRIPLE_IN, R_TRIPLE_OUT = 97.5, 107.0
R_DOUBLE_IN, R_DOUBLE_OUT = 160.5, 170.0
DRAWN = (99.0, 107.0, 162.0, 170.0)        # the same rings on the board that the web page draws
# every field by its label: (number, 1 / 2 / 3 for single / double / treble)
FIELDS = {"25": (25, 1), "Bull 50": (25, 2)}
FIELDS.update({f"{ring}{n}": (n, m) for n in NUMBERS for m, ring in ((1, ""), (2, "D"), (3, "T"))})


def field(label):
    """'T20' -> (20, 3), 'D16' -> (16, 2), '5' -> (5, 1), '25' -> (25, 1), 'Bull 50' -> (25, 2), 'Miss' -> None."""
    return FIELDS.get(label)


def points_from_label(label):
    """'T20' -> 60, 'D16' -> 32, 'Bull 50' -> 50, 'Miss' -> 0."""
    n, m = FIELDS.get(label, (0, 0))
    return n * m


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
    those. Each edge is the inside of a wire: the wire's middle lies `wire` mm further out of the ring.
    A real ring is round, so each edge is a smooth curve through most of the places where it was found: here and
    there a shadow or the print beside the ring is taken for its edge, up to 4 mm off."""

    STEP = 0.5            # degrees between measuring lines
    WIRE = 0.5            # mm from the colour edge to the middle of the wire

    def __init__(self, H, picture, src_w=None):
        """`src_w`: the width of the picture that H belongs to, if `picture` is a bigger one of the same view."""
        self.edges = None
        try:
            found = self._measure(H, picture, src_w)
            if (np.isfinite(found).mean(0) >= 0.3).all():       # (else too little of a ring was found: the standard sizes)
                self.edges = np.column_stack([self._smooth(e) for e in found.T])
        except Exception:
            pass
        self.ok = self.edges is not None

    def _measure(self, H, picture, src_w):
        """The radius (mm) of the four edges on every measuring line, nan where an edge was not found."""
        sc = picture.shape[1] / src_w if src_w else 1
        rs = np.arange(85.0, 185.0, 0.1, dtype=np.float32)
        th = np.radians(np.arange(0, 360, self.STEP, dtype=np.float32) + self.STEP / 2)
        bx = np.sin(th)[:, None] * rs[None, :]
        by = -np.cos(th)[:, None] * rs[None, :]
        pts = cv2.perspectiveTransform(np.stack([bx, by], -1).reshape(-1, 1, 2), np.linalg.inv(H)).reshape(len(th), len(rs), 2) * sc
        x, y = pts.astype(np.float32).transpose(2, 0, 1)
        prof = cv2.remap(cv2.GaussianBlur(picture, (3, 3), 0), x, y, cv2.INTER_LINEAR, borderValue=0).astype(np.float32)
        most, least = prof.max(2), prof.min(2)
        prof = 255 * (most - least) / (most + 30)       # how coloured it is (without the 30, black would look coloured too)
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
        return edges

    @staticmethod
    def _smooth(edge):
        """A smooth curve all around the board through most of the points of one edge: fitted again and again, with less and
        less weight for the points that lie beside it."""
        ok = np.isfinite(edge)
        r = edge[ok]
        th = np.radians((np.arange(len(edge)) + 0.5) * 360 / len(edge))
        waves = np.column_stack([np.ones_like(th)] + [f(k * th) for k in (1, 2, 3) for f in (np.cos, np.sin)])
        weight = (np.abs(r - np.median(r)) < 4).astype(float)
        for _ in range(25):
            curve = np.linalg.lstsq(waves[ok] * weight[:, None], r * weight, rcond=None)[0]
            off = np.abs(r - waves[ok] @ curve)
            weight = 1 / (1 + (off / max(0.2, 3 * np.median(off))) ** 2)
        return waves @ curve

    def to_standard(self, x, y):
        """The same board point, moved radially so that it lies in the same ring of the drawn board as it does
        on the measured rings (so the scoreboard drawing always shows the dot in the ring that was scored)."""
        e = self.rings_at(x, y)
        r = math.hypot(x, y)
        if r < 1e-6:
            return x, y
        k = float(np.interp(r, [0, R_BULL_OUT, *e, e[3] + 100],
                            [0, R_BULL_OUT, *DRAWN, DRAWN[3] + 100])) / r
        return x * k, y * k

    def rings_at(self, x, y):
        """(treble in, treble out, double in, double out) in mm at board point (x, y): the wires' middles."""
        if not self.ok:
            return R_TRIPLE_IN, R_TRIPLE_OUT, R_DOUBLE_IN, R_DOUBLE_OUT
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


def overlay_data(H, picture, n_ring=120):
    """The board as the program sees it with this calibration, in picture pixels, for the browser to draw over the picture: the
    rings as closed lines (first point repeated at the end), the 20 wires and where the 20 numbers go. The treble and double
    rings are drawn where they were found in the picture, because that is what a dart is scored against."""
    Hinv, found = np.linalg.inv(H), RingMap(H, picture)

    def proj(pts):
        a = np.array(pts, dtype=np.float32).reshape(-1, 1, 2)
        return [[round(float(x), 1), round(float(y), 1)] for x, y in cv2.perspectiveTransform(a, Hinv).reshape(-1, 2)]

    around = [(a, (R_BULL_IN, R_BULL_OUT) + found.rings_at(*board_point(a, 1))) for a in np.linspace(0, 360, n_ring + 1)]
    rings = [{"name": name, "pts": proj([board_point(a, r[k]) for a, r in around])} for k, name in enumerate(
        ("bull_inner", "bull_outer", "triple_inner", "triple_outer", "double_inner", "double_outer"))]
    wires = [proj([board_point(9 + 18 * k, R_BULL_OUT), board_point(9 + 18 * k, R_DOUBLE_OUT)]) for k in range(20)]
    numbers = [dict(zip(("n", "x", "y"), [n] + proj([board_point(18 * k, 188)])[0])) for k, n in enumerate(NUMBERS)]
    return {"rings": rings, "wires": wires, "numbers": numbers}
