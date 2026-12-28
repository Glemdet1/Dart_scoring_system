"""Finding darts in the camera picture (picture difference against the empty board)."""
import math

import cv2
import numpy as np

from .board import R_DOUBLE_OUT, RingMap, board_point, score_from_board
from .config import GLUE, K5, K7, K9, LONE_AREA, LONE_EXTENT, NARROW, R_SEARCH, SAME_DART


class DartDetector:
    """Finds darts by comparing the picture with a picture of the empty board.

    A dart is often seen in pieces (a dark flight on a dark wedge is invisible),
    so the pieces are grouped into one object per dart before scoring.
    Darts that stick in the black ring around the board are found too (they score 0).
    """

    # Settings, in pixels of the normal-size picture (1280 wide). Most were found by replaying the ~480 recorded turns (tune/).
    thr = 40              # grey levels: a pixel that differs this much from the empty board may be a dart
    min_frag = 25         # area of the smallest piece that counts
    min_area = 120        # area of the smallest whole dart
    min_extent = 40       # a dart is at least this long
    max_area = 7000       # larger than this is a hand or an arm
    wide_thr = 28         # a silver barrel on a white wedge differs less than `thr` from the board: pixels this close
    wide_reach = 4        # ... beside the dart count for its axis if they differ by wide_thr
    thin_width = 6        # a mask this thin at its end is the steel point itself
    min_point = 13        # shortest steel point beyond the silver barrel
    point_reach = 10      # the steel point may show up this far beyond barrel end + min_point
    # where the point enters the board lies a little before the end of what the camera sees of it (the point's shadow
    # and the blur of its end): measured on ~500 corrected darts, on the turns that were held back alike
    score_back = 2.0      # the scored point lies this far back from the end that is seen
    back_hidden = 0.0     # ... but not where the dart goes behind a counted dart right below its visible end
    trace_back = 2.5      # ... and this far from the end that _trace_full found
    # the grey steel point on a red/green ring has about the grey of the ring, so the picture difference loses it
    # there; but the ring is strongly coloured and the point is not: where the colour (saturation) drops by this much
    # inside a ring, the point is there (a shadow keeps the colour, so it does not count)
    sat_drop = 50
    follow_gap = 5        # rows without the point that _follow_point bridges (its dilation joins 4 px)
    tip_reach = 6.0       # a point that is not joined to the mask ends at most this far beyond the tip estimate
    max_apart = 5.0       # the point's end in the full-size picture lies closer than this to the one in the normal-size picture
    trace_dark = 11       # _trace_full: grey levels the point is at least brighter than a black field ...
    trace_light = 30      # ... darker than a white field ...
    trace_mid = 17        # ... or different from anything in between (red, green)
    trace_gap = 5         # full-size pixels without the point that are bridged (a wire in front of it)
    trace_run = 5         # ... if the line goes on for at least this long after it

    def __init__(self, H, shape):
        self.H = H
        Hinv = np.linalg.inv(H)

        def region(radius):
            pts = np.array([board_point(a, radius) for a in np.linspace(0, 360, 240)],
                           dtype=np.float32).reshape(-1, 1, 2)
            poly = cv2.perspectiveTransform(pts, Hinv).astype(np.int32)
            m = np.zeros(shape[:2], np.uint8)
            cv2.fillPoly(m, [poly], 255)
            return m

        roi = region(R_SEARCH)
        board = region(R_DOUBLE_OUT + 4)
        x, y, w, h = cv2.boundingRect(roi)
        self.x0, self.y0 = max(0, x), max(0, y)
        self.x1, self.y1 = min(shape[1], x + w), min(shape[0], y + h)
        self.roi = roi[self.y0:self.y1, self.x0:self.x1] > 0
        self.board = board[self.y0:self.y1, self.x0:self.x1] > 0
        self.src_w = shape[1]
        self.rings = None         # where the treble and double rings really are (measured on the empty board)
        self.ref = None           # the empty board (cropped, grey)
        self.ref_sat = None       # its colour strength inside the red and green rings (else 0)
        self.full = None          # the current picture at full camera size (set by the scorer), and of the empty board:
        self.ref_full = self.ref_full_sat = None                         # for refine and _follow_full
        self.ref_cut = self.ref_trace = self.ref_trace_sat = None        # for _trace_full
        self._gain = 1.0          # what the brightness of the current picture is multiplied with
        self._satpt = None        # where the current picture lost the rings' colour
        self._wides = []          # (raw picture, weak difference mask) of the last looks
        self._wide = self._tipmap = None      # the weak and the strong difference that _make_dart is looking at

    def crop(self, frame):
        """The part of the picture around the board, in grey, a little blurred."""
        g = cv2.cvtColor(frame[self.y0:self.y1, self.x0:self.x1], cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32)

    def _sat(self, frame):
        return cv2.cvtColor(frame[self.y0:self.y1, self.x0:self.x1], cv2.COLOR_BGR2HSV)[:, :, 1].astype(np.int16)

    @staticmethod
    def _ring_sat(img, k):
        """Colour strength (saturation) of the empty board inside the red and green rings, 0 elsewhere: bright and coloured
        (dark pixels of the black wedges and wires have a random saturation), not the ring edges."""
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        s = hsv[:, :, 1].astype(np.int16)
        ring = cv2.erode(((s > 100) & (hsv[:, :, 2] > 80)).astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
        return np.where(ring, s, 0).astype(np.int16)

    def set_empty(self, frame, full=None):
        self.ref = self.crop(frame)
        self.ref_sat = self._ring_sat(frame[self.y0:self.y1, self.x0:self.x1], 1)
        self.ref_full = None
        if full is not None and full.shape[1] >= 1.5 * frame.shape[1]:
            g = cv2.cvtColor(full, cv2.COLOR_BGR2GRAY)
            self.ref_full = cv2.GaussianBlur(g, (9, 9), 0).astype(np.float32)
            self.ref_full_sat = self._ring_sat(full, 2)
            self.ref_cut = full
            self.ref_trace = cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32)
            self.ref_trace_sat = cv2.GaussianBlur(cv2.cvtColor(full, cv2.COLOR_BGR2HSV)[:, :, 1], (5, 5), 0).astype(np.float32)
        rings = RingMap(self.H, frame if self.ref_full is None else full, self.src_w)
        if rings.ok or self.rings is None:
            self.rings = rings

    def _has_full(self):
        """Is there a full-size picture of this moment and of the empty board?"""
        return self.full is not None and self.ref_full is not None and self.full.shape[:2] == self.ref_full.shape

    def changed(self, now, before):
        """How many pixels differ between two cropped pictures?"""
        gain = float(np.median(before[self.board])) / max(1.0, float(np.median(now[self.board])))
        return np.count_nonzero((np.abs(np.clip(now * gain, 0, 255) - before) > self.thr) & self.roi)

    def look(self, frame, base=None):
        """The difference from the empty board (or from `base`, an earlier cropped picture,
        which shows only what is new), as a 0/255 picture."""
        ref = self.ref if base is None else base
        cur = self.crop(frame)
        gain = float(np.median(ref[self.board])) / max(1.0, float(np.median(cur[self.board])))
        if base is None:
            self._gain = gain
            self._satpt = (self.ref_sat - self._sat(frame)) > self.sat_drop
        cur = np.clip(cur * gain, 0, 255)  # cancels slow brightness changes
        diff = np.abs(cur - ref)
        raw = ((diff > self.thr) & self.roi).astype(np.uint8) * 255
        self._wides = (self._wides + [(raw, (diff > self.wide_thr) & self.roi)])[-4:]
        return raw

    def find(self, raw, known=None):
        """Return one dict per dart: tip (x, y) in image pixels, area, mask."""
        wide = next((w for r, w in self._wides if r is raw), None)
        if known is not None:
            raw = raw.copy()
            raw[known > 0] = 0
            if wide is not None:
                wide = wide & (known == 0)
        self._wide = wide
        self._tipmap = raw > 0
        clean = cv2.morphologyEx(raw, cv2.MORPH_OPEN, K5)   # thin lines (board edges) vanish
        clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, K7)
        n, labels, stats, _ = cv2.connectedComponentsWithStats(clean)
        if n <= 1:
            return []
        lut = np.zeros(n, np.uint8)
        lut[1:] = (stats[1:, cv2.CC_STAT_AREA] >= self.min_frag) * 255
        keep = lut[labels]
        if not keep.any():
            return []
        # glue the pieces of one dart together (reach: +-9 px sideways, +-14 px up/down)
        gn, glabels = cv2.connectedComponents(cv2.dilate(keep, GLUE))
        darts = []
        weak = []   # pieces that failed on their own (a lone flight, a lone barrel)
        for g in range(1, gn):
            sel = (glabels == g) & (keep > 0)
            r = self._make_dart(sel)
            if (r == "weak" or r is None) and sel.sum() >= 1000:
                # several darts side by side look like one lying (or far too wide) object: glue them less widely
                sub = self._split_narrow(sel)
                if sub:
                    darts.extend(sub)
                    continue
            if r == "weak":
                weak.append(sel)
            elif r:
                darts.append(r)
                darts.extend(r.pop("more", []))
        # a flight and its barrel can sit further apart than the glue reaches: join weak pieces
        # that lie above each other (same x, gap up to ~40 px) and test them again
        merged = True
        while merged and len(weak) > 1:
            merged = False
            for i in range(len(weak)):
                for j in range(i + 1, len(weak)):
                    yi, xi = np.where(weak[i]); yj, xj = np.where(weak[j])
                    if xi.min() - 14 > xj.max() or xj.min() - 14 > xi.max():
                        continue
                    gap = max(yi.min() - yj.max(), yj.min() - yi.max())
                    if gap > 40:
                        continue
                    sel = weak[i] | weak[j]
                    r = self._make_dart(sel)
                    if r == "weak":
                        weak[i] = sel; del weak[j]
                    else:
                        if r:
                            darts.append(r); darts.extend(r.pop("more", []))
                        del weak[j]; del weak[i]
                    merged = True
                    break
                if merged:
                    break
        # a lone short upright piece with the size of a barrel (a dart whose flight is lost in
        # the dark ring around the board) still counts, if it is not just a sliver
        for sel in weak:
            r = self._make_dart(sel, limits=(LONE_AREA, LONE_EXTENT))
            if not isinstance(r, dict):
                continue
            tx, ty = r["tip"]
            host = None   # a dart found above it on the same line: this is its barrel
            for d in darts:
                if 0 < ty - d["tip"][1] < 90 and abs(tx - d["tip"][0]) < 30:
                    host = d
            if host is not None:
                host.update({k: r[k] for k in ("tip", "dir", "end")})
                host["mask"] = host["mask"] | r["mask"]
                host["area"] += r["area"]
            elif not any(math.hypot(tx - d["tip"][0], ty - d["tip"][1]) < 2 * SAME_DART for d in darts):
                darts.append(r)
        return darts

    def relaxed_dart(self, sel, tipmap=None):
        """One dart from pixels that are known to belong to a dart, however few they are; None if there is no line in them.
        `tipmap`: look for its steel point in this difference picture (else in that of the last find)."""
        old = self._tipmap, self._wide
        if tipmap is not None:
            self._tipmap, self._wide = tipmap, None
        try:
            r = self._make_dart(sel, depth=1, limits=(40, 20))
        finally:
            self._tipmap, self._wide = old
        return r if isinstance(r, dict) else None

    def _split_narrow(self, sel):
        """A cluster that is too wide for one dart: glue its pieces only along the dart direction
        (reach +-3 px sideways) so that darts standing side by side fall apart."""
        keep = sel.astype(np.uint8) * 255
        gn, gl = cv2.connectedComponents(cv2.dilate(keep, NARROW))
        if gn <= 2:
            return []
        out = []
        for g in range(1, gn):
            r = self._make_dart((gl == g) & sel, depth=1)
            if isinstance(r, dict):
                out.append(r)
                out.extend(r.pop("more", []))
        return out

    def _make_dart(self, sel, depth=0, sc=1.0, off=None, limits=None):
        """dict for a dart, None for rubbish, 'weak' if too short/lying (may join another piece).
        The axis is fitted on the lower, thin part (the barrel) only, so flights, shadows and
        a neighbouring dart do not tilt it. A merged cluster gives its lowest dart first; the
        rest is then examined once more for a second dart (depth 0). `sc`: size of the picture that sel was cut from, against
        the normal-size one, `off`: where it was cut out; `limits`: other limits than min_area, min_extent."""
        min_area, min_extent = limits or (self.min_area, self.min_extent)
        ys, xs = np.where(sel)
        if len(xs) < min_area * sc * sc:
            return None
        width = int(xs.max() - xs.min() + 1)
        height = int(ys.max() - ys.min() + 1)
        if len(xs) > self.max_area * sc * sc or width > 110 * sc or height > 260 * sc:
            return None  # far bigger than a dart: a hand or an arm
        pts = np.column_stack((xs, ys)).astype(np.float32)
        vx, vy, x0, y0 = [float(v) for v in cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01).ravel()]
        if vy < 0:
            vx, vy = -vx, -vy
        lying = abs(vx) > 0.7
        if lying and len(xs) < 1000 * sc * sc:
            return "weak"      # lying down: board edge or bracket, or a lone flight
        # (a big cluster of several darts side by side also fits as "lying": try its barrel axis)
        along = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        extent = float(along.max() - along.min())
        if extent < min_extent * sc:
            return "weak"  # too short: just a flight or a shadow
        # axis again, from the lowest ~70 px of the cluster (the barrel)
        low = pts[:, 1] >= pts[:, 1].max() - 70 * sc
        if low.sum() >= 40 * sc * sc:
            lx, ly, lx0, ly0 = [float(v) for v in cv2.fitLine(pts[low], cv2.DIST_L2, 0, 0.01, 0.01).ravel()]
            if ly < 0:
                lx, ly = -lx, -ly
            if abs(lx) < 0.7 and (lying or abs(lx - vx) < 0.5):
                vx, vy, x0, y0 = lx, ly, lx0, ly0
                lying = False
                along = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        if lying:
            return "weak"
        cut_axis = (vx, vy, x0, y0)   # (cutting a merged cluster apart keeps using the mask's own axis)
        if self._wide is not None and low.sum() >= 40 * sc * sc:
            # the barrel is silver: over a white wedge it hardly differs from the board and falls out of
            # the mask, so the mask (and the axis fitted on it) sits on the dark side of a wedge edge.
            # Take the weaker differences right beside the mask in for the axis.
            r = int(round(self.wide_reach * sc))
            band = cv2.dilate(sel.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))) > 0
            ey, ex = np.where((band & self._wide) | sel)
            ep = np.column_stack((ex, ey)).astype(np.float32)
            ep = ep[ep[:, 1] >= pts[:, 1].max() - 70 * sc]
            if len(ep) >= 40 * sc * sc:
                lx, ly, lx0, ly0 = [float(v) for v in cv2.fitLine(ep, cv2.DIST_L2, 0, 0.01, 0.01).ravel()]
                if ly < 0:
                    lx, ly = -lx, -ly
                if abs(lx) < 0.7 and abs(lx - vx) < 0.3:
                    vx, vy, x0, y0 = lx, ly, lx0, ly0
                    along = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        tmax = float(along.max())
        tip = self._walk_to_tip(x0, y0, vx, vy, tmax, sc, self._thin_tail(pts, x0, y0, vx, vy, tmax, sc))
        ox, oy = (self.x0, self.y0) if off is None else off
        tip = (tip[0] + ox, tip[1] + oy)
        # (dir: the dart's direction, pointing to the tip; end: where the barrel ends, in normal-size picture pixels)
        out = {"tip": tip, "area": int(len(xs)), "mask": sel, "dir": (float(vx), float(vy)),
               "end": ((x0 + vx * tmax + ox) / sc, (y0 + vy * tmax + oy) / sc),
               "top": ((x0 + vx * float(along.min()) + ox) / sc, (y0 + vy * float(along.min()) + oy) / sc)}   # (back end of the flight)
        if depth == 0 and len(xs) > 1500:
            # probably two darts: cut the barrel of this one away and look at what is left
            cvx, cvy, cx0, cy0 = cut_axis
            perp = np.abs((pts[:, 0] - cx0) * cvy - (pts[:, 1] - cy0) * cvx)
            rest = np.zeros_like(sel)
            keep = perp > 11
            rest[ys[keep], xs[keep]] = True
            rest = cv2.morphologyEx(rest.astype(np.uint8) * 255, cv2.MORPH_OPEN, K5) > 0
            if rest.sum() >= self.min_area:
                n2, l2 = cv2.connectedComponents(rest.astype(np.uint8))
                extra = []
                for g in range(1, n2):
                    r = self._make_dart(l2 == g, depth=1)
                    if isinstance(r, dict):
                        extra.append(r)
                if extra:
                    out["more"] = extra
        return out

    def extend_tip(self, d, raw, known=None):
        """The scored point of dart d (image pixels): the axis estimate, or where the thin steel point really ends if it can
        be followed. `raw` is the picture difference (0/255) of the normal-size picture, `known` the mask of darts that
        are already counted."""
        if d.get("extra") or not d["mask"].any():
            return d["tip"]   # (a dart from the helper detector has no mask of its own)
        vx, vy = d["dir"]
        m = (raw > 0) | self._satpt          # (or the point across a red/green ring)
        if known is not None:
            m = m & (known == 0)
        t0 = (d["tip"][0] - self.x0, d["tip"][1] - self.y0)
        t = self._follow_point(d["mask"], t0, m)
        # (when the point was not seen, the tip estimate is where the visible dart ends: the barrel end, or where the dart goes
        # behind another one. Then its point is hidden there, and lies further on, not further back)
        back = self.score_back
        if t is t0 and known is not None:
            for s in range(1, 7):
                px, py = int(round(t0[0] + vx * s)), int(round(t0[1] + vy * s))
                if 0 <= py < known.shape[0] and 0 <= px < known.shape[1] and known[py, px]:
                    back = self.back_hidden
                    break
        seen = t is not t0
        t = (t[0] + self.x0, t[1] + self.y0)
        f = self._follow_full(d, known)
        if f is not None and not (seen and math.dist(f, t) >= self.max_apart):     # (else it left the point and followed a wire)
            t, back = f, self.score_back
        f, i = self._trace_full(d, known)
        if f is not None:
            short = (t[0] - vx * back - f[0]) * vx + (t[1] - vy * back - f[1]) * vy + self.trace_back    # (how far it ends before the usual estimate)
            # not if it stopped far before the usual estimate while the barrel is still around it, or on a field where
            # the point can be too faint to be seen to its end
            if not (short > 5 and i["above"] > 0.6) and not (short > 6 and i["base"] < 150 and i["len"] < 12):
                t, back = f, self.trace_back
        return (t[0] - vx * back, t[1] - vy * back)

    def _follow_point(self, sel, tip, m, sc=1):
        """The axis estimate (_walk_to_tip) can stop short: a silver barrel on a white wedge or on
        a green/red ring does not show in the mask, and a tilted axis misses the point sideways.
        The dark steel point itself does show as a thin line in the picture difference `m`, which
        joins the lowest part of the dart mask `sel` (gaps of a few pixels are bridged, where the
        barrel end has the same grey as the ring). Follow that line downwards, keeping to its own
        sideways position (+-4 px), for at most 34 px; if it ends below `tip`, its end is the tip.
        (On a black wedge the point is invisible and nothing changes.)
        `sc`: pixels of `m` per normal-size pixel (2 in the full-size picture)."""
        h, w = m.shape
        ys, xs = np.where(sel)
        yb = int(ys.max())
        xb = float(xs[ys >= yb - 3 * sc].mean())
        x_lo, x_hi = max(int(xb - 14 * sc), 0), min(int(xb + 15 * sc), w)
        y_lo, y_hi = max(yb - 4 * sc, 0), min(yb + 35 * sc, h)
        if y_hi - y_lo < 6 * sc or x_hi - x_lo < 6 * sc:
            return tip
        win, selw = m[y_lo:y_hi, x_lo:x_hi], sel[y_lo:y_hi, x_lo:x_hi]
        k = K5 if sc == 1 else np.ones((4 * sc + 1, 4 * sc + 1), np.uint8)
        n, lab = cv2.connectedComponents(cv2.dilate((win | selw).astype(np.uint8), k))
        seed = selw.copy()
        seed[yb - y_lo + 1:] = False
        ty, tx = tip[1] - y_lo, tip[0] - x_lo
        from_tip = 0 <= ty < win.shape[0] and 0 <= tx < win.shape[1]
        if from_tip:
            # (the axis estimate already says the dart reaches down to `tip`: a point seen right there belongs
            # to it even when a gap separates it from the mask - a grey point on a red ring shows only in parts)
            yy, xx = np.ogrid[:win.shape[0], :win.shape[1]]
            near = win & ((yy - ty) ** 2 + (xx - tx) ** 2 <= (3 * sc) ** 2)
        mask_ids = np.unique(lab[seed])
        if from_tip:
            seed |= near
        ids = np.unique(lab[seed])
        comp = np.isin(lab, ids[ids > 0]) & win & ~selw
        end_y, end_x, gap, xc = None, 0.0, 0, xb - x_lo
        for y in range(yb - y_lo + 1, win.shape[0]):
            c0 = max(int(xc) - 4 * sc, 0)
            cols = np.where(comp[y, c0:int(xc) + 4 * sc + 1])[0] + c0
            if len(cols):
                xc = 0.5 * xc + 0.5 * float(cols.mean())
                end_y, end_x, gap = y, float(cols.mean()), 0
            else:
                gap += 1
                if gap > self.follow_gap * sc and not (from_tip and y < ty):
                    break
        if end_y is not None and end_y + y_lo + 1.0 > tip[1]:
            if from_tip and lab[end_y, int(round(end_x))] not in mask_ids and end_y + 1.0 > ty + self.tip_reach * sc:
                return tip      # (seen only from the tip estimate, and far beyond it: a wire or a shadow, not the point)
            return (end_x + x_lo, end_y + y_lo + 1.0)
        return tip

    def _follow_full(self, d, known=None):
        """_follow_point in the full camera picture (twice the pixels): a 'zoom' on the steel point.
        Returns the end of the point seen (normal-size picture pixels), or None (no full picture)."""
        if not self._has_full():
            return None
        full, sc = self.full, self.full.shape[1] // self.src_w
        if sc < 2 or sc * self.src_w != full.shape[1]:
            return None          # (only whole steps: this cuts the same pixels out of both pictures)
        ys, xs = np.where(d["mask"])
        yb = int(ys.max())
        xb = float(xs[ys >= yb - 3].mean())
        cx0, cx1 = max(int(xb) - 18, 0), min(int(xb) + 19, d["mask"].shape[1])
        cy0, cy1 = max(int(ys.min()), yb - 30, 0), min(yb + 40, d["mask"].shape[0])
        fx0, fy0 = (cx0 + self.x0) * sc, (cy0 + self.y0) * sc
        fx1, fy1 = (cx1 + self.x0) * sc, (cy1 + self.y0) * sc
        if fx1 > full.shape[1] or fy1 > full.shape[0] or fx1 - fx0 < 20 or fy1 - fy0 < 20:
            return None
        size = (fx1 - fx0, fy1 - fy0)
        cur = cv2.GaussianBlur(cv2.cvtColor(full[fy0:fy1, fx0:fx1], cv2.COLOR_BGR2GRAY), (9, 9), 0).astype(np.float32)
        m = np.abs(np.clip(cur * self._gain, 0, 255) - self.ref_full[fy0:fy1, fx0:fx1]) > self.thr
        s = cv2.cvtColor(full[fy0:fy1, fx0:fx1], cv2.COLOR_BGR2HSV)[:, :, 1].astype(np.int16)
        m |= (self.ref_full_sat[fy0:fy1, fx0:fx1] - s) > self.sat_drop
        up = lambda a: cv2.resize(a[cy0:cy1, cx0:cx1].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST) > 0
        m &= up(self.roi)
        if known is not None:
            m &= ~up(known > 0)
        sel = up(d["mask"])
        if not sel.any():
            return None
        q = 0.5 - 0.5 / sc     # (pixel centres: full-size pixel j lies at j / sc - q in normal-size pixels)
        tip = ((d["tip"][0] - self.x0 - cx0 + q) * sc, (d["tip"][1] - self.y0 - cy0 + q) * sc)
        t = self._follow_point(sel, tip, m, sc)
        if t is tip:
            return None          # (no point seen beyond the tip estimate: the normal-size result stays)
        return (t[0] / sc + cx0 + self.x0 - q, t[1] / sc + cy0 + self.y0)

    def _trace_full(self, d, known=None):
        """Follow the dart down to where its steel point ends, in the full camera picture. On a black field the point is a
        grey line only some 15 to 30 levels brighter than the board, far below the usual threshold; on a white one it
        is much darker. So what counts as 'the dart is here' depends on the empty board below it. Starts in the barrel
        and goes down until nothing is there any more: the end may lie before the tip estimate (whose length of the
        point is only an average) as well as beyond it. Returns the end (normal-size pixels), or None if not sure, and
        what the line looked like."""
        vx, vy = d["dir"]
        if not self._has_full() or vy < 0.6:
            return None, None
        full, sc = self.full, self.full.shape[1] / self.src_w
        ys, xs = np.where(d["mask"])
        x, y = float(xs[ys >= ys.max() - 3].mean()) + self.x0, float(ys.max() - 1 + self.y0)      # the lower end of the dart's mask
        q = 0.5 - 0.5 / sc       # (see _follow_full)
        x0, y0 = (x + q) * sc, (y + q) * sc
        back, reach, half = int(8 * sc), int(32 * sc), int(6 * sc)
        # a strip of the picture along the dart: row = pixels along it, column = sideways
        n = np.arange(-back, reach + 1, dtype=np.float32)[:, None]
        o = np.arange(-half, half + 1, dtype=np.float32)[None, :]
        mx, my = (x0 + vx * n + vy * o).astype(np.float32), (y0 + vy * n - vx * o).astype(np.float32)
        ax, bx, ay, by = int(mx.min()) - 4, int(mx.max()) + 5, int(my.min()) - 4, int(my.max()) + 5
        if ax < 0 or ay < 0 or bx > full.shape[1] or by > full.shape[0]:
            return None, None
        cut = full[ay:by, ax:bx]
        g = cv2.GaussianBlur(cv2.cvtColor(cut, cv2.COLOR_BGR2GRAY), (5, 5), 0).astype(np.float32)
        sat = cv2.GaussianBlur(cv2.cvtColor(cut, cv2.COLOR_BGR2HSV)[:, :, 1], (5, 5), 0).astype(np.float32)
        strip = lambda a: cv2.remap(a, mx - ax, my - ay, cv2.INTER_LINEAR)
        base = strip(self.ref_trace[ay:by, ax:bx])
        diff = cv2.blur(strip(np.clip(g * self._gain, 0, 255)) - base, (1, 5))      # (averaged along the dart)
        bsat = strip(self.ref_trace_sat[ay:by, ax:bx])
        dsat = cv2.blur(bsat - strip(sat), (1, 5))
        # only a narrow line counts: when a dart hits, the board shakes a little, and every wire then shows up as a
        # difference right across the strip. So take off what the board itself does on both sides of the line.
        w = int(round(3.5 * sc))
        line = cv2.blur(diff, (3, 1))
        pad = cv2.copyMakeBorder(line, 0, 0, w + 1, w + 1, cv2.BORDER_REPLICATE)
        s1, s2 = pad[:, :-2 * (w + 1)], pad[:, 2 * (w + 1):]
        up = line - np.maximum(np.maximum(s1, s2), 0)           # brighter than the board on both sides
        down = np.minimum(np.minimum(s1, s2), 0) - line         # darker
        dline = cv2.blur(dsat, (3, 1))
        dark, light = base < 75, base > 150
        ring = (bsat > 110) & ~dark
        hit = np.where(dark, up > self.trace_dark, np.where(light & ~ring, down > self.trace_light,
                       (np.maximum(up, down) > self.trace_mid) | (ring & (dline > 40))))
        # (the end of the barrel is wider than the line, and so is a wire: such rows neither count nor end the line)
        hit[:back] |= np.abs(diff[:back]) > 25
        wide = (np.abs(line) > 25) & ~hit
        if known is not None:
            kx, ky = np.clip((mx / sc - q - self.x0).round().astype(int), 0, known.shape[1] - 1), np.clip((my / sc - q - self.y0).round().astype(int), 0, known.shape[0] - 1)
            hit &= known[ky, kx] == 0
        c, last, lastc, gap = float(half), None, 0.0, 0
        at = lambda i, r: np.where(hit[i, max(int(round(c)) - r, 0):int(round(c)) + r + 1])[0] + max(int(round(c)) - r, 0)
        for i in range(hit.shape[0]):
            cols = at(i, 3 if i > back else 5)
            # after a gap the line has to go on for some pixels, not just show one speck
            if len(cols) and i > back and gap >= 2 and sum(len(at(k, 3)) > 0 for k in range(i, min(i + self.trace_run, hit.shape[0]))) < self.trace_run:
                cols = ()
            if len(cols):
                m = float(cols.mean())
                c = 0.7 * c + 0.3 * m
                last, lastc, gap = i, m, 0
            else:
                gap += 0.4 if wide[i, int(round(c))] else 1
                if i > back and gap > self.trace_gap:
                    break
        else:
            return None, None      # (never ended: another dart, or a shadow)
        # it has to be the point that ended there: a thin line for its last part, and nothing of the dart below it
        # (else the trace got stuck beside the barrel, or the point is behind another dart)
        if last is None or last < back - 2 * sc or last + self.trace_run >= hit.shape[0]:
            return None, None
        j = int(round(lastc))
        n0 = max(last - 2 * self.trace_run, 0)
        thin = [np.abs(line[i, max(j - w - 2, 0)]) < 0.6 * np.abs(line[i, max(j - 1, 0):j + 2]).max() and
                np.abs(line[i, min(j + w + 2, 2 * half)]) < 0.6 * np.abs(line[i, max(j - 1, 0):j + 2]).max() for i in range(n0, last + 1)]
        below = np.abs(line[last + 3:last + 3 + 2 * self.trace_run, max(j - w - 2, 0):j + w + 3]).max(axis=1)
        # (a silver barrel on a white field hardly differs in grey: look at the colours and the fine pattern too)
        fine = strip(np.abs(cv2.GaussianBlur(cut, (3, 3), 0).astype(np.float32) * self._gain - cv2.GaussianBlur(self.ref_cut[ay:by, ax:bx], (3, 3), 0).astype(np.float32)).max(axis=2))
        box = fine[last + 4:last + 4 + 2 * self.trace_run, max(j - w - 2, 0):j + w + 3]
        look = {"above": float((fine[max(last - 14, 0):max(last - 2, 1), max(j - w - 2, 0):j + w + 3] > 30).mean()),
                "base": float(base[last, j]), "len": (last - back) / sc}
        if np.mean(thin) < 0.5 or np.median(below) > 45 or (box > 30).mean() > 0.3 or look["above"] > 0.7 or abs(lastc - half) > 9:
            return None, None
        return (float(mx[last, j]) / sc - q, float(my[last, j]) / sc - q), look

    def _thin_tail(self, pts, x0, y0, vx, vy, tmax, sc):
        """Length (along the axis, in pixels of the picture looked at) of the thin end of the mask:
        on a white wedge the dark steel point itself is part of the mask (about 5 px wide, the
        barrel is 8-11 px), so the mask then already reaches the tip and the fixed point length
        must not be added a second time."""
        al = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        pp = np.abs((pts[:, 0] - x0) * (-vy) + (pts[:, 1] - y0) * vx)
        near = pp <= 12 * sc
        n = int(self.min_point * sc) + 4
        width = np.bincount(np.clip((tmax - al[near]).astype(int), 0, n), minlength=n + 1)[:n] / sc   # width in normal-size pixels
        tail = 0
        while tail < n and 0 < width[tail] <= self.thin_width:
            tail += 1
        return float(tail)

    def _walk_to_tip(self, x0, y0, vx, vy, tmax, sc, tail):
        """The silver barrel ends at tmax; the thin steel point goes on for about 13 px more
        (measured on many darts). It cannot be seen on a black wedge, and on a white wedge the
        dart's shadow would make it look longer, so a fixed length is the most reliable.
        One exception: a silver barrel on a green/red ring has the same grey as the ring, so the
        mask can stop a few pixels too early and the fixed length then ends short of the real
        tip. If the dark point itself still shows up on the axis beyond a short gap, it is the
        evidence of where the tip really is (looked for only a few pixels beyond the fixed length)."""
        end = tmax + max(0.0, self.min_point * sc - tail)
        m, side = self._tipmap, int(round(2 * sc))
        h, w = m.shape
        t, last, gap = tmax, tmax, 0
        while t < end + self.point_reach * sc and gap <= int(10 * sc):
            t += 1.0
            for o in range(-side, side + 1):
                px, py = int(round(x0 + vx * t - vy * o)), int(round(y0 + vy * t + vx * o))
                if 0 <= px < w and 0 <= py < h and m[py, px]:
                    last, gap = t, 0
                    break
            else:
                gap += 1
        end = max(end, last)
        return (x0 + vx * end, y0 + vy * end)

    def refine(self, d, counted=None):
        """Measure the tip of dart d again in the full camera picture (twice the pixels), with
        the same method as at normal size. Returns the tip in normal-size pixels, or None
        (nothing to compare with, a merged cluster, or the result is far from the first one).
        `counted` is a mask (normal size, cropped like d["mask"]) of the darts already counted:
        a dart lying right beside the new one must not be glued to it, or its barrel tilts the axis."""
        if not self._has_full() or d.get("extra") or d["area"] > 1500 or not d["mask"].any():
            return None
        full, sc = self.full, self.full.shape[1] / self.src_w
        ys, xs = np.where(d["mask"])
        cx0, cx1 = max(int(xs.min()) - 14, 0), min(int(xs.max()) + 15, d["mask"].shape[1])
        cy0 = max(int(ys.min()) - 14, 0)
        cy1 = min(int(ys.max()) + 15 + int(self.point_reach) + 4, d["mask"].shape[0])   # (room below for the steel point)
        fx0, fx1 = int((cx0 + self.x0) * sc), int((cx1 + self.x0) * sc)
        fy0, fy1 = int((cy0 + self.y0) * sc), int((cy1 + self.y0) * sc)
        if fx1 - fx0 < 20 or fy1 - fy0 < 20:
            return None
        size = (fx1 - fx0, fy1 - fy0)
        cur = cv2.GaussianBlur(cv2.cvtColor(full[fy0:fy1, fx0:fx1], cv2.COLOR_BGR2GRAY), (9, 9), 0).astype(np.float32)
        dfl = np.abs(np.clip(cur * self._gain, 0, 255) - self.ref_full[fy0:fy1, fx0:fx1])
        diff = dfl > self.thr
        up = lambda a: cv2.resize(a[cy0:cy1, cx0:cx1].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST)
        near = cv2.dilate(up(d["mask"]), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))) > 0
        inside = up(self.roi) > 0
        free = True if counted is None else up(counted) == 0
        raw = (diff & near & inside & free).astype(np.uint8) * 255
        k = int(round(sc))
        clean = cv2.morphologyEx(raw, cv2.MORPH_OPEN, np.ones((4 * k + 1, 4 * k + 1), np.uint8))
        clean = cv2.morphologyEx(clean, cv2.MORPH_CLOSE, np.ones((6 * k + 1, 6 * k + 1), np.uint8))
        n, labels, stats, _ = cv2.connectedComponentsWithStats(clean)
        if n <= 1:
            return None
        lut = np.zeros(n, np.uint8)
        lut[1:] = (stats[1:, cv2.CC_STAT_AREA] >= self.min_frag * sc * sc) * 255
        keep = lut[labels]
        if not keep.any():
            return None
        glue = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(19 * sc) | 1, int(29 * sc) | 1))
        gn, gl = cv2.connectedComponents(cv2.dilate(keep, glue))
        best, bn = None, 0
        for g in range(1, gn):
            sel = (gl == g) & (keep > 0)
            if sel.sum() > bn:
                best, bn = sel, int(sel.sum())
        if best is None:
            return None
        old = self._tipmap, self._wide
        self._tipmap, self._wide = diff & inside, (dfl > self.wide_thr) & inside & free
        try:
            r = self._make_dart(best, depth=1, sc=sc, off=(fx0, fy0))
            if not isinstance(r, dict) and counted is not None:
                # flight and barrel can fall apart (a dark shaft on a dark wedge); what is left near this
                # dart's own mask (neighbours are cut away) belongs to it
                r = self._make_dart(keep > 0, depth=1, sc=sc, off=(fx0, fy0))
        finally:
            self._tipmap, self._wide = old
        if not isinstance(r, dict):
            return None
        tip = (r["tip"][0] / sc, r["tip"][1] / sc)
        if math.hypot(tip[0] - d["tip"][0], tip[1] - d["tip"][1]) > 4.0:
            return None
        return tip

    @staticmethod
    def known_mask(darts, shape, widen=True):
        if not darts:
            return None
        union = np.zeros(shape, np.uint8)
        for d in darts:
            union[d["mask"]] = 255
        return cv2.dilate(union, K9) if widen else union

    # length (pixels) from the back of a dart's flight to its scored point, by where the point is in the picture:
    # fitted on ~300 darts of fully right turns (typical error 8 px). Used only when the tip itself is hidden.
    LEN_COEF = (105.0, -0.2, -0.8, 3.4, 1.7, -0.9)

    def dart_length(self, p):
        u, v = (p[0] - 640.0) / 100.0, (p[1] - 360.0) / 100.0
        c = self.LEN_COEF
        return float(np.clip(c[0] + c[1] * u + c[2] * v + c[3] * u * u + c[4] * v * v + c[5] * u * v, 70, 140))

    def to_board(self, pt):
        b = cv2.perspectiveTransform(np.array([[pt]], dtype=np.float32), self.H)[0][0]
        return float(b[0]), float(b[1])

    def score(self, tip):
        b = self.to_board(tip)
        return score_from_board(*b, self.rings and self.rings.rings_at(*b))

    def board_dist(self, tip):
        return math.hypot(*self.to_board(tip))


def load_helper(path):
    """Optional extra detector. `path` is a python file that defines load() and returns an
    object with boxes(frame) -> list of (x0, y0, x1, y1) around every dart it sees in the
    full camera picture. It only ADDS darts; the classic method still finds the tip.
    See README ("Optional helper detector")."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("dart_helper", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.load()


class StillnessGate:
    """True when nothing in the picture has moved for `hold` seconds."""

    def __init__(self, hold=0.5, frac=0.0012):
        self.hold, self.frac = hold, frac
        self.small = None         # the newest picture, small and grey
        self.last_motion = 0.0

    def update(self, frame, t):
        small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (320, 180),
                           interpolation=cv2.INTER_AREA).astype(np.int16)
        if self.small is None or float((np.abs(small - self.small) > 18).mean()) > self.frac:
            self.last_motion = t
        self.small = small
        return (t - self.last_motion) >= self.hold
