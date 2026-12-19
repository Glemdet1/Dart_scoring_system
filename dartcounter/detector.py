"""Finding darts in the camera picture (picture difference against the empty board)."""
import math

import cv2
import numpy as np

from .board import R_DOUBLE_OUT, RingMap, board_point, score_from_board
from .config import GLUE, K5, K7, K9, LONE_AREA, LONE_EXTENT, NARROW, R_SEARCH, SAME_DART


# ---- detection -------------------------------------------------------------
class DartDetector:
    """Finds darts by comparing the picture with a picture of the empty board.

    A dart is often seen in pieces (a dark flight on a dark wedge is invisible),
    so the pieces are grouped into one object per dart before scoring.
    Darts that stick in the black ring around the board are found too (they score 0).
    """

    def __init__(self, H, shape, thr=40, min_frag=25, min_area=120, min_extent=40):
        self.H = H
        self.thr = thr
        self.min_frag = min_frag      # smallest piece that counts
        self.min_area = min_area      # smallest whole dart
        self.min_extent = min_extent  # a dart is at least this long (pixels)
        self.wide_thr = 28            # a silver barrel on a white wedge differs less than `thr` from the board:
        self.wide_reach = 4           # pixels beside the mask that count for the axis if they differ this much
        self._wides = []              # (raw picture, weak difference mask) of the last looks
        self._wide = None
        self.thin_width = 6           # a mask this thin (pixels) at its end is the steel point itself
        self.min_point = 13           # shortest steel point beyond the silver barrel (pixels)
        self.max_area = 7000          # larger than this is a hand or an arm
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
        self.ref = None
        self.ref_full = None      # the empty board at full camera resolution (for the tip refinement)
        self.src_w = shape[1]
        self._gain = 1.0
        self._tipmap = None       # the raw picture difference (0/255) that find() / refine() is looking at
        self.point_reach = 10     # the steel point may show up this far (pixels) beyond barrel end + min_point
        self.rings = None         # where the treble and double rings really are (measured on the empty board)
        self.use_rings = True
        self.score_back = 2.0     # pixels: the scored point lies this far back from the end of the steel point seen
        self.back_unseen = 2.0    # pixels back when the point itself was not seen
        self.back_hidden = 0.0    # ... and when the dart goes behind a counted dart right below its visible end
        # the grey steel point on a red/green ring has about the grey of the ring, so the picture difference loses
        # it there; but the ring is strongly coloured and the point is not: where the colour (saturation) drops by
        # this much inside a ring, the point is there (a shadow keeps the colour, so it does not count)
        self.sat_drop = 50        # 0: off
        self.whole_w = 0.0        # weight of the whole-dart line (flight middle -> barrel middle) in the axis
        self.whole_min = 90.0     # ... only for a dart this long (px) in the picture
        self.whole_maxdeg = 12.0  # ... and when it is within this many degrees of the barrel axis
        self.follow_from_tip = True  # follow the point from the tip estimate too (not only from the mask)
        self.tip_reach = 6.0      # ... but such a point (not joined to the mask) ends at most this far beyond the estimate
        self.follow_gap = 5       # rows without the point that _follow_point bridges (its dilation joins 4 px)
        self.full_follow = True   # follow the steel point in the full camera picture too (see _follow_full)
        self.score_back_full = 2.0
        self.full_blur = 9        # blur (full-size pixels) for _follow_full: a lighter blur sees the wires move
        self.ref_full_g = None    # the empty board at full size, blurred like that (for _follow_full)
        self.ref_sat_full = None
        self._full = None         # the current picture at full size (set by the scorer)
        self.ref_sat = None       # saturation of the empty board inside the coloured rings (else 0)
        self._satpt = None        # where the last picture lost the rings' colour (bool, cropped)

    def _crop(self, frame):
        g = cv2.cvtColor(frame[self.y0:self.y1, self.x0:self.x1], cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32)

    def _sat(self, frame):
        return cv2.cvtColor(frame[self.y0:self.y1, self.x0:self.x1], cv2.COLOR_BGR2HSV)[:, :, 1].astype(np.int16)

    @staticmethod
    def _ring_sat(img, k):
        """Saturation of the empty board inside the red and green rings, 0 elsewhere: bright and coloured
        (dark pixels of the black wedges and wires have a random saturation), not the ring edges."""
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        s = hsv[:, :, 1].astype(np.int16)
        ring = cv2.erode(((s > 100) & (hsv[:, :, 2] > 80)).astype(np.uint8), np.ones((2 * k + 1, 2 * k + 1), np.uint8)) > 0
        return np.where(ring, s, 0).astype(np.int16)

    def set_empty(self, frame, full=None):
        self.ref = self._crop(frame)
        self.ref_sat = self.ref_sat_full = self.ref_full_g = None
        if self.sat_drop > 0:
            self.ref_sat = self._ring_sat(frame[self.y0:self.y1, self.x0:self.x1], 1)
        self.ref_full = None
        if full is not None and full.shape[1] >= 1.5 * frame.shape[1]:
            g = cv2.cvtColor(full, cv2.COLOR_BGR2GRAY)
            self.ref_full = cv2.GaussianBlur(g, (9, 9), 0).astype(np.float32)
            if self.full_follow:
                k = int(self.full_blur) | 1
                self.ref_full_g = self.ref_full if k == 9 else cv2.GaussianBlur(g, (k, k), 0).astype(np.float32)
                if self.sat_drop > 0:
                    self.ref_sat_full = self._ring_sat(full, 2)
        if self.use_rings:
            big = full is not None and full.shape[1] >= 1.5 * frame.shape[1]
            rm = RingMap(self.H, full if big else frame, self.src_w)
            if rm.ok or self.rings is None:
                self.rings = rm

    def look(self, frame, base=None):
        """The difference from the empty board (or from `base`, an earlier cropped picture,
        which shows only what is new), as a 0/255 picture."""
        ref = self.ref if base is None else base
        cur = self._crop(frame)
        gain = float(np.median(ref[self.board])) / max(1.0, float(np.median(cur[self.board])))
        if base is None:
            self._gain = gain
        cur = np.clip(cur * gain, 0, 255)  # cancels slow brightness changes
        self._diff = np.abs(cur - ref)
        raw = ((self._diff > self.thr) & self.roi).astype(np.uint8) * 255
        self._wides = (self._wides + [(raw, (self._diff > self.wide_thr) & self.roi)])[-4:]
        if self.ref_sat is not None and self.sat_drop > 0:
            self._satpt = (self.ref_sat - self._sat(frame)) > self.sat_drop
        else:
            self._satpt = None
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
        old = (self.min_area, self.min_extent)
        try:
            self.min_area, self.min_extent = LONE_AREA, LONE_EXTENT
            for sel in weak:
                r = self._make_dart(sel)
                if not isinstance(r, dict) or r["area"] < LONE_AREA:
                    continue
                tx, ty = r["tip"]
                host = None   # a dart found above it on the same line: this is its barrel
                for d in darts:
                    if 0 < ty - d["tip"][1] < 90 and abs(tx - d["tip"][0]) < 30:
                        host = d
                if host is not None:
                    host["tip"] = r["tip"]
                    host["mask"] = host["mask"] | r["mask"]
                    host["area"] += r["area"]
                elif not any(math.hypot(tx - d["tip"][0], ty - d["tip"][1]) < 2 * SAME_DART for d in darts):
                    darts.append(r)
        finally:
            self.min_area, self.min_extent = old
        return darts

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

    def _make_dart(self, sel, depth=0, sc=1.0, off=None):
        """dict for a dart, None for rubbish, 'weak' if too short/lying (may join another piece).
        The axis is fitted on the lower, thin part (the barrel) only, so flights, shadows and
        a neighbouring dart do not tilt it. A merged cluster gives its lowest dart first; the
        rest is then examined once more for a second dart."""
        ys, xs = np.where(sel)
        if len(xs) < self.min_area * sc * sc:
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
        if extent < self.min_extent * sc:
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
        if self.wide_reach > 0 and self._wide is not None and self._wide.shape == sel.shape and low.sum() >= 40 * sc * sc:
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
        if self.whole_w > 0 and depth == 0 and len(xs) <= 1500 * sc * sc and low.sum() >= 40 * sc * sc:
            # darts are straight: the line from the middle of the flight through the middle of the barrel is long,
            # so a small error at either end tilts it less than the short barrel axis (only for a lone dart: in a
            # group the top part can be another dart's flight)
            ext_ = float(along.max() - along.min())
            if ext_ >= self.whole_min * sc:
                fl = along <= along.min() + 0.3 * ext_
                fx, fy = float(pts[fl, 0].mean()), float(pts[fl, 1].mean())
                bx, by = float(pts[low, 0].mean()), float(pts[low, 1].mean())
                ux, uy = bx - fx, by - fy
                n = math.hypot(ux, uy)
                if n > 0 and (ux * vx + uy * vy) / n > math.cos(math.radians(self.whole_maxdeg)):
                    wx, wy = (1 - self.whole_w) * vx + self.whole_w * ux / n, (1 - self.whole_w) * vy + self.whole_w * uy / n
                    m_ = math.hypot(wx, wy)
                    vx, vy, x0, y0 = wx / m_, wy / m_, bx, by
                    along = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        k = int(np.argmax(along))
        tip, tmax = (float(pts[k, 0]), float(pts[k, 1])), float(along[k])
        tip = self._walk_to_tip(x0, y0, vx, vy, tmax, tip, sc, self._thin_tail(pts, x0, y0, vx, vy, tmax, sc))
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

    def _follow_barrel(self, x0, y0, vx, vy, tmax, reach=45, thr=16):
        """A silver barrel on a white wedge hardly differs from the board, so the mask can stop
        short. Walk on along the axis while a thin line there still differs from the empty
        board (gaps up to 6 px are bridged)."""
        d = getattr(self, "_diff", None)
        if d is None:
            return tmax
        h, w = d.shape
        last, gap, t = tmax, 0, tmax
        while t < tmax + reach and gap <= 6:
            t += 1.0
            cx, cy = x0 + vx * t, y0 + vy * t
            vals = []
            for o in (-2, -1, 0, 1, 2):
                px, py = int(round(cx - vy * o)), int(round(cy + vx * o))
                if 0 <= px < w and 0 <= py < h:
                    vals.append(d[py, px])
            if vals and max(vals) > thr and self.roi[min(max(int(cy), 0), h - 1), min(max(int(cx), 0), w - 1)]:
                last, gap = t, 0
            else:
                gap += 1
        return last

    def extend_tip(self, d, raw, known=None):
        """Tip of dart d (image pixels) for scoring: the axis estimate, or further out if the thin
        steel point can be followed beyond it. `raw` is the picture difference (0/255) of the
        normal-size picture, `known` the mask of darts that are already counted."""
        if d.get("extra") or not d["mask"].any():
            return d["tip"]   # (a dart from the helper detector has no mask of its own)
        m = raw > 0
        if self._satpt is not None and self._satpt.shape == m.shape:
            m = m | self._satpt          # (the point across a red/green ring)
        if known is not None:
            m = m & (known == 0)
        t0 = (d["tip"][0] - self.x0, d["tip"][1] - self.y0)
        t = self._follow_point(d["mask"], t0, m)
        followed = t is not t0
        t = (t[0] + self.x0, t[1] + self.y0)
        # (when the point was not seen, the tip estimate is where the visible dart ends - the barrel end, or where
        # the dart goes behind another one - and the point lies further on, not further back)
        back = self.score_back if followed else self.back_unseen
        if not followed and known is not None and self.back_hidden != back:
            # the visible dart ends where it goes behind a dart already counted: its point is hidden there, so the
            # end seen is not "a little past" where it enters the board
            vx, vy = d.get("dir", (0.0, 0.0))
            hx, hy = d["tip"][0] - self.x0, d["tip"][1] - self.y0
            for s in range(1, 7):
                px, py = int(round(hx + vx * s)), int(round(hy + vy * s))
                if 0 <= py < known.shape[0] and 0 <= px < known.shape[1] and known[py, px]:
                    back = self.back_hidden
                    break
        if self.full_follow:
            f = self._follow_full(d, known)
            if f is not None:
                t, back = f, self.score_back_full
        # where the point enters the board lies a little before the end of what the camera sees of it (the
        # point's shadow and the blur of its end): measured on ~500 darts with your corrections, 2 px back
        # along the dart scores best (train and held-back turns alike)
        vx, vy = d.get("dir", (0.0, 0.0))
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
        from_tip = self.follow_from_tip and 0 <= ty < win.shape[0] and 0 <= tx < win.shape[1]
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
        full = getattr(self, "_full", None)
        if full is None or self.ref_full_g is None or full.shape[:2] != self.ref_full_g.shape:
            return None
        sc = int(round(full.shape[1] / float(self.src_w)))
        if sc < 2:
            return None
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
        k = int(self.full_blur) | 1
        cur = cv2.GaussianBlur(cv2.cvtColor(full[fy0:fy1, fx0:fx1], cv2.COLOR_BGR2GRAY), (k, k), 0).astype(np.float32)
        m = np.abs(np.clip(cur * self._gain, 0, 255) - self.ref_full_g[fy0:fy1, fx0:fx1]) > self.thr
        if self.ref_sat_full is not None:
            s = cv2.cvtColor(full[fy0:fy1, fx0:fx1], cv2.COLOR_BGR2HSV)[:, :, 1].astype(np.int16)
            m |= (self.ref_sat_full[fy0:fy1, fx0:fx1] - s) > self.sat_drop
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

    def _thin_tail(self, pts, x0, y0, vx, vy, tmax, sc=1.0):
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

    def _walk_to_tip(self, x0, y0, vx, vy, tmax, tip, sc=1.0, tail=0.0):
        """The silver barrel ends at tmax; the thin steel point goes on for about 13 px more
        (measured on many darts). It cannot be seen on a black wedge, and on a white wedge the
        dart's shadow would make it look longer, so a fixed length is the most reliable.
        One exception: a silver barrel on a green/red ring has the same grey as the ring, so the
        mask can stop a few pixels too early and the fixed length then ends short of the real
        tip. If the dark point itself still shows up on the axis beyond a short gap, it is the
        evidence of where the tip really is (looked for only a few pixels beyond the fixed length)."""
        end = tmax + max(0.0, self.min_point * sc - tail)
        m = self._tipmap
        if m is not None and self.point_reach > 0:
            h, w = m.shape
            gap_max, last, gap = int(10 * sc), None, 0
            t = tmax
            while t < end + self.point_reach * sc and gap <= gap_max:
                t += 1.0
                hit = False
                for o in range(-int(round(2 * sc)), int(round(2 * sc)) + 1):
                    px, py = int(round(x0 + vx * t - vy * o)), int(round(y0 + vy * t + vx * o))
                    if 0 <= px < w and 0 <= py < h and m[py, px]:
                        hit = True
                        break
                if hit:
                    last, gap = t, 0
                else:
                    gap += 1
            if last is not None and last > end:
                end = last
        return (x0 + vx * end, y0 + vy * end)

    def refine(self, full, d, counted=None):
        """Measure the tip of dart d again in the full camera picture (twice the pixels), with
        the same method as at normal size. Returns the tip in normal-size pixels, or None
        (nothing to compare with, a merged cluster, or the result is far from the first one).
        `counted` is a mask (normal size, cropped like d["mask"]) of the darts already counted:
        a dart lying right beside the new one must not be glued to it, or its barrel tilts the axis."""
        if self.ref_full is None or full is None or d.get("extra") or d["area"] > 1500:
            return None
        if full.shape[:2] != self.ref_full.shape:
            return None
        sc = full.shape[1] / float(self.src_w)
        ys, xs = np.where(d["mask"])
        if not len(xs):
            return None
        cx0, cx1 = max(int(xs.min()) - 14, 0), min(int(xs.max()) + 15, d["mask"].shape[1])
        cy0 = max(int(ys.min()) - 14, 0)
        cy1 = min(int(ys.max()) + 15 + int(self.point_reach) + 4, d["mask"].shape[0])   # (room below for the steel point)
        fx0, fx1 = int((cx0 + self.x0) * sc), int((cx1 + self.x0) * sc)
        fy0, fy1 = int((cy0 + self.y0) * sc), int((cy1 + self.y0) * sc)
        fx0, fy0 = max(fx0, 0), max(fy0, 0)
        fx1, fy1 = min(fx1, full.shape[1]), min(fy1, full.shape[0])
        if fx1 - fx0 < 20 or fy1 - fy0 < 20:
            return None
        size = (fx1 - fx0, fy1 - fy0)
        cur = cv2.GaussianBlur(cv2.cvtColor(full[fy0:fy1, fx0:fx1], cv2.COLOR_BGR2GRAY), (9, 9), 0).astype(np.float32)
        dfl = np.abs(np.clip(cur * self._gain, 0, 255) - self.ref_full[fy0:fy1, fx0:fx1])
        diff = dfl > self.thr
        near = cv2.resize(d["mask"][cy0:cy1, cx0:cx1].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST)
        near = cv2.dilate(near, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))) > 0
        inside = cv2.resize(self.roi[cy0:cy1, cx0:cx1].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST) > 0
        raw = (diff & near & inside).astype(np.uint8) * 255
        if counted is not None and counted.any():
            old = cv2.resize(counted[cy0:cy1, cx0:cx1].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST)
            raw[old > 0] = 0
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
        saved, self._tipmap = self._tipmap, (diff & inside)
        saved_w, self._wide = self._wide, ((dfl > self.wide_thr) & inside & (cv2.resize(counted[cy0:cy1, cx0:cx1].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST) == 0 if counted is not None and counted.any() else True))
        try:
            r = self._make_dart(best, depth=1, sc=sc, off=(fx0, fy0))
            if not isinstance(r, dict) and counted is not None:
                # flight and barrel can fall apart (a dark shaft on a dark wedge); what is left near this
                # dart's own mask (neighbours are cut away) belongs to it
                r = self._make_dart(keep > 0, depth=1, sc=sc, off=(fx0, fy0))
        finally:
            self._tipmap = saved
            self._wide = saved_w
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
        rm = self.rings if self.use_rings else None
        return score_from_board(*b, rm.rings_at(*b) if rm is not None else None)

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
        self.prev = None
        self.small = None
        self.last_motion = 0.0

    def update(self, frame, t):
        small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (320, 180),
                           interpolation=cv2.INTER_AREA).astype(np.int16)
        if self.prev is not None:
            if float((np.abs(small - self.prev) > 18).mean()) > self.frac:
                self.last_motion = t
        else:
            self.last_motion = t
        self.prev = self.small = small
        return (t - self.last_motion) >= self.hold


