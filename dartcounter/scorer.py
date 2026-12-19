"""Turns detections into counted darts: locking, settling, hand corrections."""
import math

import cv2
import numpy as np

from .config import R_SEARCH, SAME_DART
from .detector import DartDetector, StillnessGate


# ---- main logic shared by GUI and headless test ---------------------------
class Scorer:
    def __init__(self, H, shape, game, log=print):
        # H=None: not calibrated yet (calibrate in the browser). Scoring stays off until set_calibration().
        self.calibrated = H is not None
        self.det = DartDetector(H if H is not None else self.placeholder_H(shape), shape)
        self.helper = None         # optional helper detector (see load_helper)
        self.gate = StillnessGate()
        self.game = game
        self.known = None        # where darts that are already counted sit
        self.known_core = None   # the same, not widened
        self.dart_tips = []      # tip of each counted dart this turn (None = added by hand)
        self.score_tips = {}     # the tip that was scored, by dart_tips entry
        self.tip_top = {}        # where the flight of each counted dart ends
        self.tip_dir = {}        # and its direction
        self.use_hidden = False  # (tip of a dart hidden behind another from its flight: tested, made the points worse)
        self.hidden_miss = True  # ... but only for a new dart that would otherwise score a Miss
        self.new_area = 150        # pixels: a piece of new pixels this big, beside a counted dart, is a new dart
        self.core_counted = True   # (is a new piece a counted dart: judged on the counted darts' own pixels, not widened)
        self.dedupe = True         # one dart found twice in the same picture is counted once
        self.fix_overlap = True    # a new piece is only swapped for a cluster of the whole picture that it is part of
        self.flight_gap = -20      # pixels: a Miss piece is a counted dart's own flight only if it ends this far above its tip
        self.rescue_area = 400    # pixels: this much appeared since the last reading but no dart found -> one new dart
        self.ignored = []        # tips of darts removed by hand (undo) that may still be in the board
        self.tip_area = {}       # size (pixels) of each counted dart's picture, by its tip
        self.settled = None      # the picture at the last committed reading
        self.pending = None
        self.pending_n = 0
        self.base = None         # picture at the last committed reading (darts so far)
        self.wait_clear = False  # a new game started with darts still in the board
        self.moved = True        # False after a dart was entered by hand that the camera did not see, until something moves
        self.last_eval = -1.0
        self.last_ref = 0.0
        self.log = log
        self.tips = []           # (tip, label) of every dart seen now, for drawing
        self.empty_since = None
        self.hist = []           # tips of the last agreeing readings (for averaging)
        self.last_full = None    # the newest picture at full camera resolution

    @staticmethod
    def placeholder_H(shape):
        """A harmless stand-in homography (board roughly centred) used only while there is no calibration."""
        return np.array([[0.5, 0, -0.25 * shape[1]], [0, 0.5, -0.25 * shape[0]], [0, 0, 1]], dtype=np.float64)

    def set_calibration(self, H, shape):
        """Hot-reload a new calibration: new detector, and everything that depended on the old
        one (empty-board reference, counted darts' positions) is dropped. The empty board must be re-taken."""
        self.det = DartDetector(H, shape)
        self.calibrated = True
        self.hist = []
        self.known, self.tips, self.dart_tips, self.ignored = None, [], [], []
        self.tip_area = {}
        self.pending, self.pending_n, self.settled, self.base = None, 0, None, None
        self.empty_since = None
        self.wait_clear = False
        self.last_eval = -1.0
        self.log("          calibration reloaded - empty board picture must be taken again")

    def set_empty(self, frame, t=0.0, full=None):
        if not self.calibrated:
            self.log("          (empty board picture ignored: not calibrated yet)")
            return
        self.det.set_empty(frame, full)
        self.hist = []
        self.known, self.tips, self.pending, self.settled = None, [], None, None
        self.ignored = []
        self.empty_since = None
        self.pending_n = 0
        self.base = None
        self.moved = True
        self.last_ref = t

    def reset_darts(self):
        # darts still in the board must come out before the new game counts anything
        self.wait_clear = bool(self.tips)
        self.dart_tips, self.tips, self.known, self.base = [], [], None, None
        self.ignored = []

    def positions(self):
        out = []
        for k in self.dart_tips:   # the point that was scored (the steel point can reach beyond the tip estimate)
            if k is None:
                out.append(None)
                continue
            b = self.det.to_board(self.score_tips.get(k, k))
            rm = self.det.rings if self.det.use_rings else None
            out.append(rm.to_standard(*b) if rm is not None and rm.ok else b)
        return out

    def add_miss(self):
        if len(self.game.turn) < 3 and not self.game.finished:
            self.game.add_dart("Miss", 0)
            self.dart_tips.append(None)
            self.log("          (miss added by hand)")

    def undo(self):
        if self.game.turn or (self.game.finished and self.game.final_turn):
            self.game.undo()
            if self.dart_tips:
                tip = self.dart_tips.pop()
                if tip is not None:      # it is still in the board: do not count it again
                    self.ignored.append(tip)
            self.log("          (undo last dart)")

    def set_dart(self, k, label):
        """Correct or add a dart by hand. The camera keeps its position, so it is not counted again."""
        if self.game.set_dart(k, label):
            while len(self.dart_tips) < len(self.game.turn):
                self.dart_tips.append(None)
                self.moved = False   # (the camera did not see this dart: see process())
            self.log(f"          (dart {k + 1} set by hand: {label})")

    def new_turn(self):
        """End the turn by hand. Without any dart it counts as a turn of 0 (all darts missed or fell out)."""
        if self.game.finished:
            return
        if not self.game.turn:
            self.game.add_dart("Miss", 0)
        self.game.end_turn()
        self.wait_clear = bool(self.tips)   # darts still in the board are not the next player's
        self.dart_tips, self.ignored = [], []
        self.score_tips = {}
        self.log(f"          (turn ended by hand) {self.game.message}  | scores {self.game.scores}")

    def _same(self, a, b):
        """Is tip a the same dart as tip b? Its tip may move a little as the dart settles,
        mostly along the dart (up/down in the picture)."""
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        return math.hypot(dx, dy) < SAME_DART or (dx < 10 and dy < 45)

    def _holds_counted(self, a):
        """Does the cluster a already contain the tip of a counted dart? Then it is several darts
        glued together and its single fitted tip says nothing about the newest one."""
        m, h, w = a["mask"], a["mask"].shape[0], a["mask"].shape[1]
        for k in self.dart_tips:
            if k is None:
                continue
            x, y = int(round(k[0] - self.det.x0)), int(round(k[1] - self.det.y0))
            # (the steel point lies ~13 px beyond the barrel, which is what the mask shows)
            if m[max(y - 16, 0):min(y + 4, h), max(x - 6, 0):min(x + 7, w)].any():
                return True
        return False

    def _is_ignored(self, tip):
        return any(math.hypot(tip[0] - p[0], tip[1] - p[1]) < SAME_DART for p in self.ignored)

    def _near(self, tip, exclude=()):
        best, bd = None, 1e9
        for i, k in enumerate(self.dart_tips):
            if k is None or i in exclude or not self._same(tip, k):
                continue
            d = math.hypot(k[0] - tip[0], k[1] - tip[1])
            if d < bd:
                best, bd = i, d
        return best

    def _is_counted(self, d):
        """Is the piece d (a difference from the last reading) a counted dart? A tip close to a counted
        one is that dart, but a tip only a little further along the dart (the loose `_same` zone) can also
        be a new dart standing right behind it: then most of the piece lies outside the old darts' picture."""
        k = self._near(d["tip"])
        if k is None:
            return False
        c = self.dart_tips[k]
        if self.core_counted and self.known_core is not None and d["area"] >= self.new_area:
            share = float((self.known_core[d["mask"]] > 0).mean())
            if share < 0.2:
                # a sizeable piece of new pixels that hardly touches the counted dart: a new dart right beside
                # or in front of it (a group in the 20), even though its tip is close to the counted one
                return False
        c = self.dart_tips[k]
        if math.hypot(c[0] - d["tip"][0], c[1] - d["tip"][1]) < SAME_DART or self.known is None:
            return True
        if self.core_counted and self.known_core is not None:
            return float((self.known_core[d["mask"]] > 0).mean()) >= 0.5
        return float(self.known[d["mask"]].mean()) >= 0.5

    def _counted_mask(self, d):
        """Where the darts counted so far sit (the picture of the last reading, a little widened),
        without the pixels of dart d itself."""
        if self.known is None:
            return None
        return (self.known > 0) & ~d["mask"]

    def _refresh_markers(self, allc):
        marks = [(k, self.game.turn[i][0]) for i, k in enumerate(self.dart_tips)
                 if k is not None and i < len(self.game.turn)]
        for d in allc:   # darts seen but not counted (more than three, or not yet settled)
            if not any(self._same(d["tip"], k) for k, _ in marks):
                marks.append((d["tip"], self.det.score(d["tip"])[0]))
        self.tips = marks

    def _hidden_tip(self, d, raw, others=()):
        """A dart that lands right behind one already there (mostly in a group in the 20): the camera sees its
        flight and maybe the top of its barrel, but the rest - and the tip - is hidden behind the dart in front,
        so the tip estimate stops at that dart, or even up in the black ring (a Miss). Signs of that:
          - the dart's line runs into a counted dart right where its picture ends, or
          - it would score a Miss in the top half, but what is seen is far shorter than a whole dart, and a
            whole dart along that line would end inside the board, behind another dart.
        The hidden dart is taken parallel to the dart in front (darts in a group are), and its tip is put where
        it shows again below that dart, or else at the usual length of a dart from the back of its flight
        (measured on your darts, depends on where on the board). None if not hidden.
        `others`: the other new darts of this reading."""
        det = self.det
        if d.get("extra") or not d.get("dir") or not d.get("end") or not d.get("top"):
            return None
        vx, vy = d["dir"]
        (ex, ey), (tx, ty) = d["end"], d["top"]
        occ = self.known > 0 if self.known is not None else None
        h, w = det.y1 - det.y0, det.x1 - det.x0

        def inside(mask, s, sx, sy, ux, uy, r=0):
            for o in range(-r, r + 1):
                px, py = int(round(sx + ux * s - uy * o)) - det.x0, int(round(sy + uy * s + ux * o)) - det.y0
                if 0 <= px < w and 0 <= py < h and mask[py, px]:
                    return True
            return False

        start = next((s for s in range(1, 25) if inside(occ, s, ex, ey, vx, vy, 2)), None) if occ is not None else None
        seen = (ex - tx) * vx + (ey - ty) * vy
        length = det.dart_length((tx + vx * 105, ty + vy * 105))
        est = (tx + vx * length, ty + vy * length)
        # the darts that can stand in front of it: (scored point, back of the flight, direction, mask)
        front = [(self.score_tips.get(k, k), self.tip_top.get(k), self.tip_dir.get(k), None) for k in self.dart_tips if k is not None]
        front += [(o.get("score_tip", o["tip"]), o.get("top"), o.get("dir"), o["mask"]) for o in others if o is not d and not o.get("extra")]
        best = None
        for c, top, cd, mask in front:
            along = (c[0] - tx) * vx + (c[1] - ty) * vy
            side = abs((c[0] - tx) * vy - (c[1] - ty) * vx)
            if along > seen - 5 and side < 30 and (best is None or side < best[0]):
                best = (side, c, top, cd, mask)
        if start is None:
            if best is None or det.score(d["score_tip"])[0] != "Miss" or seen >= 0.7 * length or det.to_board(est)[1] > 0 \
                    or det.board_dist(est) > 168:
                return None
        if best is not None:
            side, c, top, cd, mask = best
            # only the flight of that dart (where its own flight belongs)? Then it is no new dart.
            if side < 10:
                ctop = (c[0] - cd[0] * det.dart_length(c), c[1] - cd[1] * det.dart_length(c)) if cd else None
                if ctop is not None and math.hypot(ctop[0] - tx, ctop[1] - ty) < 15:
                    return None
            if cd is not None:
                vx, vy = cd      # parallel to the dart in front
        length = det.dart_length((tx + vx * 105, ty + vy * 105))
        est = (tx + vx * length, ty + vy * length)
        # where does the dart show again below the one in front?
        if start is not None:
            s = start
            while s < start + 120 and inside(occ, s, ex, ey, vx, vy, 1):
                s += 1
            m = (raw > 0) & ~occ
            last, gap = None, 0
            for s2 in range(s, s + 40):
                if inside(m, s2, ex, ey, vx, vy, 2):
                    last, gap = s2, 0
                elif last is not None:
                    gap += 1
                    if gap > 4:
                        break
                elif s2 > s + 10:
                    break
            if last is not None:
                tip = (ex + vx * (last - det.score_back), ey + vy * (last - det.score_back))
                if math.hypot(tip[0] - est[0], tip[1] - est[1]) < 30:   # (where a dart of this length can end)
                    return tip
        return est

    def _behind(self, p, reach=25):
        """Does the point p lie behind a counted dart that is in the board (close to the line from the back of
        its flight to its scored point)?"""
        for k in self.dart_tips:
            if k is None or self.tip_top.get(k) is None:
                continue
            c, top = self.score_tips.get(k, k), self.tip_top[k]
            if self.det.score(c)[0] == "Miss":
                continue
            ux, uy = c[0] - top[0], c[1] - top[1]
            n = math.hypot(ux, uy)
            if n < 1:
                continue
            ux, uy = ux / n, uy / n
            s = (p[0] - top[0]) * ux + (p[1] - top[1]) * uy
            if -5 <= s <= n + 10 and abs((p[0] - top[0]) * uy - (p[1] - top[1]) * ux) <= reach:
                return True
        return False

    def _fresh_dart(self, fresh, raw):
        """A new dart that the normal search did not find (flight and barrel fell apart into pieces that are each
        too small or too short, or most of it is hidden behind darts already there): everything that appeared
        since the last reading is one new dart. Its pieces are joined and measured with relaxed rules.
        None if too little appeared."""
        det = self.det
        app = (fresh > 0) & (raw > 0)
        if self.known_core is not None:
            app &= self.known_core == 0
        if int(app.sum()) < self.rescue_area:
            return None
        # (no opening: the part of the barrel that shows beside the darts in front can be a sliver 3-4 px wide)
        n, lab, st, _ = cv2.connectedComponentsWithStats(app.astype(np.uint8))
        keep = np.zeros(n, bool)
        keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 12
        if not keep.any():
            return None
        pieces = keep[lab]
        # pieces of one dart lie along one line, up to a flight's distance apart
        gn, gl, gs, _ = cv2.connectedComponentsWithStats(cv2.dilate(pieces.astype(np.uint8), np.ones((81, 21), np.uint8)))
        best = 1 + int(np.argmax([int((pieces & (gl == g)).sum()) for g in range(1, gn)]))
        sel = pieces & (gl == best)
        if int(sel.sum()) < self.rescue_area:
            return None
        old = (det.min_area, det.min_extent, det._tipmap, det._wide)
        try:
            det.min_area, det.min_extent, det._tipmap, det._wide = 40, 20, app, None
            r = det._make_dart(sel, depth=1)
        finally:
            det.min_area, det.min_extent, det._tipmap, det._wide = old
        if not isinstance(r, dict) or det.board_dist(r["tip"]) >= R_SEARCH - 10:
            return None
        r["rescued"] = True
        return r

    def _helper_extra(self, frame, raw, allc):
        """Darts that the helper detector sees but the classic method did not find. The tip is taken from the
        picture difference inside the box (relaxed rules); if that fails, from the box itself."""
        if self.helper is None:
            return []
        try:
            boxes = self.helper.boxes(frame)
        except Exception as e:       # never let the optional model stop the game
            self.log(f"          (helper error: {e}) - switching it off")
            self.helper = None
            return []
        det = self.det
        extras = []
        for (bx0, by0, bx1, by1) in boxes:
            # (a counted dart whose tip is in the box or just below it - the helper's boxes often end above the
            # thin point: that dart, even if it is no cluster of its own now)
            covered = self.fix_overlap and any(
                k is not None and bx0 - 8 <= k[0] <= bx1 + 8 and by0 - 8 <= k[1] <= by1 + 30 for k in self.dart_tips)
            for d in allc + extras:
                tx, ty = d["tip"]
                if bx0 - 8 <= tx <= bx1 + 8 and by0 - 8 <= ty <= by1 + (30 if self.dedupe else 8):
                    covered = True     # (a dart found in this picture whose tip is in the box or just below it)
                    break
                ys, xs = np.where(d["mask"])
                if len(xs) and ((xs + det.x0 >= bx0) & (xs + det.x0 <= bx1) & (ys + det.y0 >= by0) & (ys + det.y0 <= by1)).mean() > 0.5:
                    covered = True
                    break
            if covered:
                continue
            sel = np.zeros_like(raw, bool)
            ya, yb, xa, xb = int(by0 - det.y0), int(by1 - det.y0), int(bx0 - det.x0), int(bx1 - det.x0)
            ya, xa = max(ya, 0), max(xa, 0)
            sel[ya:yb, xa:xb] = raw[ya:yb, xa:xb] > 0
            dart = None
            old = (det.min_area, det.min_extent)
            try:
                det.min_area, det.min_extent = 40, 20
                r = det._make_dart(sel)
                if isinstance(r, dict):
                    dart = r
            finally:
                det.min_area, det.min_extent = old
            if dart is None:       # fall back: the lower middle of the box
                tip = ((bx0 + bx1) / 2, by1 + 4)
                dart = {"tip": tip, "area": int(sel.sum()), "mask": sel}
            if det.board_dist(dart["tip"]) < R_SEARCH - 10:
                extras.append(dart)
        return extras

    def process(self, frame, t, full=None):
        """Feed one frame (and, if the camera is bigger, the same picture at full size). Returns True while the picture is still."""
        self.last_full = full
        self.det._full = full      # (the steel point is followed in the full-size picture too)
        still = self.gate.update(frame, t)
        if not self.calibrated or self.det.ref is None:
            return still
        if not still:
            self.pending = None
            self.hist = []
            self.moved = True      # (something moved in front of the board: e.g. a hand pulling the darts)
            return still
        small = self.gate.small
        changed = self.settled is None or float((np.abs(small - self.settled) > 18).mean()) > 0.00012
        idle = False
        if not changed and self.pending is None:
            # nothing new on the board. Look again now and then anyway (a thin dart may have
            # been below the change threshold); refresh the empty picture only if truly empty
            if t - self.last_eval < 1.5:
                return still
            idle = True
        if t - self.last_eval < 0.25:
            return still
        self.last_eval = t
        raw = self.det.look(frame)
        allc = self.det.find(raw)
        extras = self._helper_extra(frame, raw, allc)
        for e in extras:
            e["extra"] = True
        allc = allc + extras
        sig = sorted((round(d["tip"][0]), round(d["tip"][1])) for d in allc)
        # commit only when three checks in a row agree (ignores wobbling, blur and passing hands)
        same = self.pending is not None and len(self.pending) == len(sig) and all(
            abs(a[0] - b[0]) <= 4 and abs(a[1] - b[1]) <= 4 for a, b in zip(self.pending, sig))
        self.pending_n = self.pending_n + 1 if same else 0
        self.pending = sig
        self.hist = (self.hist + [[d["tip"] for d in allc]])[-3:] if same else [[d["tip"] for d in allc]]
        if self.pending_n < 2:
            return still
        self.settled = small
        if not allc and self.game.turn and len(self.game.turn) < 3:
            # a turn with fewer than 3 darts only ends after the board has looked empty
            # for a moment (0.3 s) (a lost dart or a hand in front must not end it)
            if self.empty_since is None:
                self.empty_since = t
            if t - self.empty_since < 0.3:
                return still
        if allc:
            self.empty_since = None
        if not allc and self.game.turn and not self.moved:
            # a dart was entered by hand that the camera does not see: the board "looks empty" although that dart
            # is still in it. The turn only ends once something moved in front of the board (the darts pulled out);
            # otherwise the next empty-board picture would have the dart in it, and the next turn would miss it
            self.pending = None
            return still
        if not allc and self.base is not None:
            # the detector lost the darts, but is the picture really different from the one
            # with the darts in it? If not, they are still there (no false 'darts removed')
            if np.count_nonzero(self.det.look(frame, self.base)) < 150:
                self.pending = None
                return still
        if idle and not allc:
            self.last_eval = t
            if np.count_nonzero(raw) < 40 and not self.game.turn and t - self.last_ref > 30:
                self.det.set_empty(frame, full)
                self.last_ref = t
            return still

        # 1) darts that are already counted stay exactly as they were counted (locked)
        # 2) new darts: first look at what changed since the last reading (a new dart shows up
        #    alone there, even if it sits between others); otherwise mask out the counted darts
        newc = []
        fresh = None
        if allc:
            if self.base is not None and self.known is not None:
                fresh = self.det.look(frame, self.base)
                newc = self.det.find(fresh)
                newc = [d for d in newc if not self._is_counted(d)
                        and self.det.board_dist(d["tip"]) < R_SEARCH - 10]
                if not newc:
                    newc = self.det.find(raw, self.known)
                if not newc and len(self.dart_tips) < 3 and np.count_nonzero(fresh) >= 150:
                    # (only if the picture really changed since the last reading: two counted darts that touch
                    # also form one blob with a tip of its own, which must not become a third dart)
                    # a new dart can hide in front of / behind a counted one so that the cluster is
                    # one blob; its fitted tip is then still not a counted dart's tip
                    newc = [a for a in allc if self._near(a["tip"]) is None
                            and self.det.board_dist(a["tip"]) < R_SEARCH - 10]
                if not newc and len(self.dart_tips) < 3 and self.rescue_area > 0 and not self.wait_clear:
                    r = self._fresh_dart(fresh, raw)
                    if r is not None:
                        newc = [r]
            else:
                newc = allc
            # the diff against the last picture can give only a piece of a dart: use the
            # full cluster (against the empty board) that this piece belongs to
            fixed = []
            for d in newc:
                best = None
                if any(d is a for a in allc):
                    fixed.append(d)   # already a whole cluster of the full picture (nothing to complete)
                    continue
                for a in allc:
                    if self.fix_overlap:
                        # only the cluster this piece is part of; a cluster that is mostly the counted darts'
                        # own pixels (an old dart cut out of a merged group) is not the new dart
                        # (nor a box of the helper detector, whose tip is only a rough guess)
                        ok = not a.get("extra") and (a["mask"] & d["mask"]).any() and (self.known_core is None or
                                                                float((self.known_core[a["mask"]] > 0).mean()) < 0.5)
                    else:
                        ok = (a["mask"] & d["mask"]).any() or math.hypot(a["tip"][0] - d["tip"][0],
                                                                         a["tip"][1] - d["tip"][1]) < 70
                    if ok:
                        if self._holds_counted(a):
                            continue   # a merged cluster (counted darts + this one): its tip is not this dart's
                        if self._near(a["tip"]) is None and (best is None or a["area"] > best["area"]):
                            best = a
                fixed.append(best or d)
            newc = []
            for d in fixed:   # two pieces can belong to the same cluster: count it once
                if not self._is_counted(d) and not any(d is n for n in newc):
                    newc.append(d)
            for e in extras:
                if self._near(e["tip"]) is None and all(math.hypot(e["tip"][0] - n["tip"][0], e["tip"][1] - n["tip"][1]) > 25 for n in newc):
                    newc.append(e)
        counted = False
        if self.wait_clear:
            newc = []
        newc = [d for d in newc if not self._is_ignored(d["tip"])]
        for d in newc:
            how = ""
            try:
                r = self.det.refine(full, d, self._counted_mask(d))
            except Exception as e:
                r = None
                self.log(f"          (tip refinement failed: {e})")
            if r is not None:
                how = f", refined {math.hypot(r[0] - d['tip'][0], r[1] - d['tip'][1]):.1f}px"
                d["tip"] = r
            else:   # average the tip over the agreeing readings
                near = [min(h, key=lambda p: math.hypot(p[0] - d["tip"][0], p[1] - d["tip"][1]))
                        for h in self.hist if h]
                near = [p for p in near if math.hypot(p[0] - d["tip"][0], p[1] - d["tip"][1]) <= 5]
                if len(near) >= 2:
                    d["tip"] = (sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near))
            d["how"] = how
            d["score_tip"] = self.det.extend_tip(d, raw, self.known)   # (d["tip"] itself stays as it was: it identifies the dart)
        for d in newc if (self.use_hidden or self.hidden_miss) else ():
            if not self.use_hidden:
                # only a dart that would score a Miss, and that appeared since the last reading (not a
                # flight of a counted dart that comes up as a piece of its own)
                if self.det.score(d["score_tip"])[0] != "Miss" or fresh is None or not d["mask"].any() \
                        or float((fresh[d["mask"]] > 0).mean()) < 0.5:
                    continue
            hidden = self._hidden_tip(d, raw, newc)
            if hidden is not None and not self.use_hidden and not self._behind(hidden):
                hidden = None   # (a dart that misses the board beside other misses is no hidden hit)
            if hidden is not None:
                d["score_tip"] = hidden
                d["how"] = d.get("how", "") + ", tip hidden behind a dart"
        # real darts first: the flight of a dart that sticks out above the board can come up as a piece of its
        # own in the same reading, and is only recognised as that dart's flight once the dart is counted
        scored = [(d, self.det.score(d.get("score_tip", d["tip"]))) for d in newc]
        now = []   # darts counted in this reading
        for d, (lab, pts) in sorted(scored, key=lambda x: (x[1][0] == "Miss", x[0]["tip"][1])):
            if lab == "Miss" and any(math.hypot(d["tip"][0] - p[0], d["tip"][1] - p[1]) < 75
                                     and d["tip"][1] < p[1] + self.flight_gap   # (a flight lies above its dart's tip)
                                     and d["area"] < 1.5 * self.tip_area.get(p, 1e9)
                                     for p in self.dart_tips + self.ignored if p is not None):
                continue   # only the flight of a dart that is already counted (a piece clearly
                           # bigger than that whole dart is another dart, stuck beside it)
            if lab == "Miss" and any(math.hypot(d["tip"][0] - p[0], d["tip"][1] - p[1]) < 120
                                     and d["tip"][1] < p[1] - 30 for p in now):
                continue   # the flight of a dart that came in with it: it is often bigger than the dart
                           # itself, whose thin barrel hardly shows, so the size test above does not apply
            if self.game.finished:
                continue
            if self.dedupe and any(math.hypot(d["tip"][0] - p[0], d["tip"][1] - p[1]) < 12 for p in now):
                continue   # the same dart found twice in this reading (by the classic method and by the helper)
            if len(self.game.turn) < 3:
                self.game.add_dart(lab, pts)
                self.dart_tips.append(d["tip"])
                now.append(d["tip"])
                self.score_tips[d["tip"]] = d.get("score_tip", d["tip"])
                self.tip_area[d["tip"]] = d["area"]
                self.tip_top[d["tip"]] = d.get("top")
                self.tip_dir[d["tip"]] = d.get("dir")
                counted = True
                self.log(f"[{t:5.1f}s] dart {len(self.dart_tips)}: {lab} = {pts}  "
                         f"(tip at {d['tip'][0]:.1f},{d['tip'][1]:.1f}{d.get('how', '')}"
                         f"{', point +%.1fpx' % math.hypot(d['score_tip'][0] - d['tip'][0], d['score_tip'][1] - d['tip'][1]) if d['score_tip'] != d['tip'] else ''})")
            else:
                self.log(f"[{t:5.1f}s] extra dart ignored: {lab} (remove the darts)")
        self.known = self.det.known_mask(allc, raw.shape)
        self.known_core = self.det.known_mask(allc, raw.shape, widen=False)
        self.base = self.det._crop(frame) if allc else None
        self._refresh_markers(allc)
        if not allc:
            self.wait_clear = False
            self.empty_since = None
            if self.game.turn:  # board empty again: the turn is over
                self.log(f"[{t:5.1f}s] darts removed, turn total {self.game.turn_total()}")
                self.game.end_turn()
                self.dart_tips = []
                self.log(f"          {self.game.message}  | scores {self.game.scores}")
            if np.count_nonzero(raw) < 400:
                self.det.set_empty(frame, full)   # follows slow changes in light and focus
                self.last_ref = t
            self.known = None
            self.dart_tips, self.ignored = [], []
            self.tip_area, self.tip_top, self.tip_dir = {}, {}, {}
        return still


