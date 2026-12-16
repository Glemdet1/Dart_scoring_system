"""Turns detections into counted darts: locking, settling, hand corrections."""
import math

import numpy as np

from .config import R_SEARCH, SAME_DART
from .detector import DartDetector, StillnessGate


# ---- main logic shared by GUI and headless test ---------------------------
class Scorer:
    def __init__(self, H, shape, game, log=print, snap=None):
        # H=None: not calibrated yet (calibrate in the browser). Scoring stays off until set_calibration().
        self.calibrated = H is not None
        self.det = DartDetector(H if H is not None else self.placeholder_H(shape), shape)
        self.helper = None         # optional helper detector (see load_helper)
        self.gate = StillnessGate()
        self.game = game
        self.known = None        # where darts that are already counted sit
        self.dart_tips = []      # tip of each counted dart this turn (None = added by hand)
        self.score_tips = {}     # the tip that was scored, by dart_tips entry
        self.tip_area = {}       # size (pixels) of each counted dart's picture, by its tip
        self.settled = None      # the picture at the last committed reading
        self.pending = None
        self.pending_n = 0
        self.base = None         # picture at the last committed reading (darts so far)
        self.wait_clear = False  # a new game started with darts still in the board
        self.last_eval = -1.0
        self.last_ref = 0.0
        self.log = log
        self.snap = snap or (lambda *a, **k: None)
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
        self.known, self.tips, self.dart_tips = None, [], []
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
        self.empty_since = None
        self.pending_n = 0
        self.base = None
        self.last_ref = t

    def reset_darts(self):
        # darts still in the board must come out before the new game counts anything
        self.wait_clear = bool(self.tips)
        self.dart_tips, self.tips, self.known, self.base = [], [], None, None

    def positions(self):
        out = []
        for k in self.dart_tips:
            out.append(None if k is None else self.det.to_board(k))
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
                self.dart_tips.pop()
            self.log("          (undo last dart)")

    def set_dart(self, k, label):
        """Correct or add a dart by hand. The camera keeps its position, so it is not counted again."""
        if self.game.set_dart(k, label):
            while len(self.dart_tips) < len(self.game.turn):
                self.dart_tips.append(None)
            self.log(f"          (dart {k + 1} set by hand: {label})")

    def new_turn(self):
        self.game.end_turn()
        self.dart_tips = []
        self.score_tips = {}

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
        if math.hypot(c[0] - d["tip"][0], c[1] - d["tip"][1]) < SAME_DART or self.known is None:
            return True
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
            covered = False
            for d in allc + extras:
                tx, ty = d["tip"]
                if bx0 - 8 <= tx <= bx1 + 8 and by0 - 8 <= ty <= by1 + 8:
                    covered = True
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
        still = self.gate.update(frame, t)
        if not self.calibrated or self.det.ref is None:
            return still
        if not still:
            self.pending = None
            self.hist = []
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
        if allc:
            if self.base is not None and self.known is not None:
                newc = self.det.find(self.det.look(frame, self.base))
                newc = [d for d in newc if not self._is_counted(d)
                        and self.det.board_dist(d["tip"]) < R_SEARCH - 10]
                if not newc:
                    newc = self.det.find(raw, self.known)
                if not newc and len(self.dart_tips) < 3:
                    # a new dart can hide in front of / behind a counted one so that the cluster is
                    # one blob; its fitted tip is then still not a counted dart's tip
                    newc = [a for a in allc if self._near(a["tip"]) is None
                            and self.det.board_dist(a["tip"]) < R_SEARCH - 10]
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
                    if (a["mask"] & d["mask"]).any() or math.hypot(a["tip"][0] - d["tip"][0],
                                                                  a["tip"][1] - d["tip"][1]) < 70:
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
        for d in sorted(newc, key=lambda d: d["tip"][1]):
            lab, pts = self.det.score(d.get("score_tip", d["tip"]))
            if lab == "Miss" and any(math.hypot(d["tip"][0] - p[0], d["tip"][1] - p[1]) < 75
                                     and d["tip"][1] < p[1] + 8   # (a flight lies above its dart's tip)
                                     and d["area"] < 1.5 * self.tip_area.get(p, 1e9)
                                     for p in self.dart_tips if p is not None):
                continue   # only the flight of a dart that is already counted (a piece clearly
                           # bigger than that whole dart is another dart, stuck beside it)
            if self.game.finished:
                continue
            if len(self.game.turn) < 3:
                self.game.add_dart(lab, pts)
                self.dart_tips.append(d["tip"])
                self.score_tips[d["tip"]] = d.get("score_tip", d["tip"])
                self.tip_area[d["tip"]] = d["area"]
                counted = True
                self.log(f"[{t:5.1f}s] dart {len(self.dart_tips)}: {lab} = {pts}  "
                         f"(tip at {d['tip'][0]:.1f},{d['tip'][1]:.1f}{d.get('how', '')}"
                         f"{', point +%.1fpx' % math.hypot(d['score_tip'][0] - d['tip'][0], d['score_tip'][1] - d['tip'][1]) if d['score_tip'] != d['tip'] else ''})")
            else:
                self.log(f"[{t:5.1f}s] extra dart ignored: {lab} (remove the darts)")
        self.known = self.det.known_mask(allc, raw.shape)
        self.base = self.det._crop(frame) if allc else None
        self._refresh_markers(allc)
        if counted:
            self.snap("dart", frame, t, full)
        if not allc:
            self.wait_clear = False
            self.empty_since = None
            if self.game.turn:  # board empty again: the turn is over
                self.log(f"[{t:5.1f}s] darts removed, turn total {self.game.turn_total()}")
                self.game.end_turn()
                self.dart_tips = []
                self.log(f"          {self.game.message}  | scores {self.game.scores}")
                self.snap("empty", frame, t, full)
            if np.count_nonzero(raw) < 400:
                self.det.set_empty(frame, full)   # follows slow changes in light and focus
                self.last_ref = t
            self.known = None
            self.dart_tips = []
            self.tip_area = {}
        return still


