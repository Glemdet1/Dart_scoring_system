"""Turns the darts the detector finds into counted darts: waits until the picture is calm, counts every dart once,
notices when the darts are pulled out, and takes corrections by hand."""
import math

import cv2
import numpy as np

from .config import K9, R_SEARCH, SAME_DART
from .detector import DartDetector, StillnessGate

CHANGED = 150         # pixels: with fewer new pixels than this, the picture is the same as at the last reading
NEW_AREA = 150        # pixels: a piece of new pixels this big that hardly touches a counted dart is a new dart
RESCUE_AREA = 400     # pixels: this much appeared since the last reading but no dart was found: it is one new dart
PART_SHARE = 0.85     # a piece that lies this much inside another dart's outline is a part of that dart
LEFT_PLACE = 0.15     # this much of a counted dart's outline is empty now: the dart moved
TURNED_FITS = 0.7     # and this much of the outline is filled when it is turned like this: that is how the dart leans now
# seconds the bot waits: before a dart, before the first dart of a game (after GAME ON, after the coin flip), with its last dart in
# the board, and when you may want to correct something first
BOT_WAITS = {"dart": 1.4, "game": 3.0, "coin": 6.5, "turn": 2.6, "correct": 6.0}
LEG_WAIT = 7.0        # seconds from the darts being out to the next leg (or the table of the tournament): time to correct the last dart, and to walk back
MAX_SHARE = 0.12      # more of the picture than this differs from the empty board: the light went off, no reading


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _share(picture, d):
    """How much of the piece d lies on the marked pixels of `picture` (0 to 1)."""
    return float((picture[d["mask"]] > 0).mean()) if d["mask"].any() else 0.0


def _point(d):
    """The scored point of a dart, or its tip estimate as long as the point is not measured."""
    return d.get("score_tip", d["tip"])


class Scorer:
    """The camera's side of a game. A counted dart is a dict: "tip" (the estimate, tells the darts apart), "score_tip"
    (the point that was scored), "area", "mask" (its outline), "top" (the back of its flight) and "dir" (its direction)."""

    def __init__(self, H, shape, game, log=print, snap=None):
        # H=None: not calibrated yet (calibrate in the browser). Nothing is counted until set_calibration().
        self.calibrated = H is not None
        self.leg_due = None        # when the next leg starts by itself (see play)
        self.det = DartDetector(H if H is not None else self.placeholder_H(shape), shape)
        self.gate = StillnessGate()
        self.helper = None         # optional helper detector (see load_helper)
        self.game = game
        self.log = log
        self.snap = snap or (lambda *a, **k: None)
        self.need_empty = False    # at program start: count nothing until the empty board picture is taken
        self.wait_clear = False    # darts from before are still in the board: count nothing until they are out
        self.moved = True          # False after a dart was entered by hand that the camera did not see, until something moves
        self.tips = []             # (tip, label) of every dart seen now
        self.last_full = None      # the newest picture at full camera resolution
        self.last_eval = -1.0      # time of the last reading
        self._clear_turn()
        self._clear_pictures()

    @staticmethod
    def placeholder_H(shape):
        """A harmless stand-in homography (board roughly centred) used only while there is no calibration."""
        return np.array([[0.5, 0, -0.25 * shape[1]], [0, 0.5, -0.25 * shape[0]], [0, 0, 1]], dtype=np.float64)

    def _clear_turn(self):
        """No darts are counted (yet) in this turn."""
        self.darts = []            # the counted darts, in the order of game.turn (None: added by hand)
        self.ignored = []          # darts taken back by hand (undo) that may still be in the board
        self.confirmed = None      # the darts of this turn that you confirmed as counted right (after a bust)
        self.pulled = False        # the darts of this turn are out of the board already (the last turn of a game) ...
        self.spots = []            # ... and this is where they were
        self.told = False          # "extra dart ignored" is in the log

    def _clear_pictures(self):
        """Forget the last readings."""
        self.seen = []             # the darts of the last reading
        self.known = None          # where the darts of the last reading sit, a little widened
        self.known_core = None     # the same, not widened
        self.base = None           # the picture of the last reading with darts in it
        self.last_read = None      # the picture of the last reading, whether it counted or not
        self.same_n = 0            # so many readings in a row it has been the same
        self.settled = None        # the small picture at the last reading that counted
        self.pending = None        # the tips of the newest reading, and how many readings before it said the same
        self.pending_n = 0
        self.hist = []             # the tips of the last agreeing readings (for averaging)
        self.empty_since = None

    # -- set-up and buttons
    def set_calibration(self, H, shape):
        """A new calibration: new detector, and everything that depended on the old one (the empty board, the
        counted darts' positions) is dropped. The picture of the empty board must be taken again."""
        self.det = DartDetector(H, shape)
        self.calibrated = True
        self._clear_pictures()
        self._clear_turn()
        self.darts = [None] * len(self.game.turn)      # (the darts of a turn in progress stay in the game)
        self.tips, self.wait_clear, self.last_eval = [], False, -1.0
        self.need_empty = True
        self.log("          calibration reloaded - empty board picture must be taken again")

    def too_dark(self, frame):
        """Is the light off? (The white fields are around 180 of 255 with the light on, and below 10 without.)"""
        d = self.det
        part = cv2.cvtColor(frame[d.y0:d.y1, d.x0:d.x1][::4, ::4], cv2.COLOR_BGR2GRAY)
        return float(np.percentile(part[d.roi[::4, ::4] > 0], 85)) < 90

    def set_empty(self, frame, full=None):
        """This is what the empty board looks like."""
        if not self.calibrated:
            self.log("          (empty board picture ignored: not calibrated yet)")
            return
        self.det.set_empty(frame, full)
        self._clear_pictures()
        self.tips, self.ignored = [], []
        self.need_empty, self.moved = False, True

    def reset_darts(self):
        """A new game. Darts that are still in the board must come out before it counts anything."""
        self.wait_clear = self.wait_clear or bool(self.tips)
        self._clear_turn()
        self.tips = []

    def go_on(self):
        """The next leg, or the table of the tournament after a match."""
        game, self.leg_due = self.game, None
        self.reset_darts()
        if game.leg_over:
            game.next_leg()
            self.log(f"          new game: leg {sum(game.legs) + 1}, {game.name} starts")
        else:
            game.next_match()
            self.log(f"          new game: the tournament goes on, {' - '.join(game.names)}")

    def play(self, t):
        """Called all the time: what happens by itself, without a dart of a player."""
        if not (self.game.goes_on and self.pulled) or self.need_empty:
            self.leg_due = None
        elif self.leg_due is None:
            self.leg_due = t + LEG_WAIT
        elif t >= self.leg_due:
            self.go_on()
        self.play_bot(t)

    def new_turn(self):
        """End the turn by hand. Without any dart it counts as a turn of 0 (all darts missed or fell out)."""
        if self.game.finished:
            return
        if not self.game.turn:
            self.game.add_dart("Miss", 0)
            self.darts.append(None)
        self.game.end_turn(self.positions())
        self.wait_clear = self.wait_clear or bool(self.tips)   # darts still in the board are not the next player's
        self._darts_out()
        self.log(f"          (turn ended by hand) {self.game.message}  | scores {self.game.scores}")

    def choose_starter(self, i):
        """The players pick who starts (instead of the bull-off's result). Darts still in the board are not counted."""
        if self.game.choose_starter(i):
            self.wait_clear = self.wait_clear or bool(self.tips)
            self._clear_turn()
            self.log(f"          {self.game.names[i]} chosen to start")

    def add_miss(self):
        if len(self.game.turn) < self.game.turn_limit and not self.game.finished:
            self.game.add_dart("Miss", 0)
            self.darts.append(None)
            self.log("          (miss added by hand)")

    def undo(self):
        if self.game.turn or (self.game.finished and self.game.final_turn):
            self.game.undo()
            if self.darts:
                d = self.darts.pop()
                if d is not None:        # it is still in the board: do not count it again
                    self.ignored.append(d)
            self._corrected()
            self.log("          (undo last dart)")

    def set_dart(self, k, label):
        """Correct or add a dart by hand. The camera keeps its position, so it is not counted again."""
        if self.game.set_dart(k, label):
            self._corrected()
            self.log(f"          (dart {k + 1} set by hand: {label})")

    def _corrected(self):
        """After a correction: one entry for every dart of the turn, None for one that the camera did not see."""
        self.leg_due = None              # (time to look at it, or for the next correction)
        n = len(self.game.final_turn if self.game.finished else self.game.turn)
        places = self.spots if self.pulled else self.darts
        if self.pulled or len(places) < n:
            self.moved = False           # (the board looks empty, but the turn is not over yet: see _still_in_board)
        places[n:] = [None] * (n - len(places))
        self.pulled = self.pulled and n > 0

    def _darts_out(self):
        """The turn is over. The darts of the last turn of a game can still be corrected, and stay on the screen. If that
        takes the win back, the next dart in the board is the next player's."""
        spots, over = self.positions(), self.game.finished
        self._clear_turn()
        if over:
            self.spots, self.pulled = spots, True

    def positions(self):
        """Where the darts of this turn are on the board (mm), None for a dart added by hand."""
        if self.pulled:
            return self.spots
        out = []
        for k, d in enumerate(self.darts):
            bot = self.game.bot.spots.get(k) if self.game.bot else None
            out.append(bot or (self.det.rings.to_standard(*self.det.to_board(d["score_tip"])) if d else None))
        return out

    # -- the bot
    def play_bot(self, t, at_once=False):
        """Called all the time: throws the bot's next dart when it is due. at_once: finish its turn now (the button Next turn)."""
        game, bot = self.game, self.game.bot
        if not bot:
            return
        # a win of the player before the bot was taken back and the darts are out already: nothing else would end that turn
        waits = self.pulled and game.turn and not game.bull and (game.cur + 1) % len(game.names) == bot.player
        if game.finished or not (game.bot_up or waits) or self.calibrated and self.need_empty:
            bot.due = None
            return
        full = len(game.turn) >= game.turn_limit or not game.bull and game.live()[1]        # (after a bust it stops)
        if bot.due is None:
            first = not any(game.history) and not game.turn
            bot.due = t + (BOT_WAITS["correct"] if waits or full and game.bull else BOT_WAITS["turn"] if full else
                           BOT_WAITS["coin"] if first and game.event.get("kind") == "coin" else BOT_WAITS["game"] if first else BOT_WAITS["dart"])
        if t < bot.due and not at_once:
            return
        bot.due = None
        if waits:
            self._end_turn(t)
        elif full:
            clear = game.bull and bool(self.tips)       # (the players' darts for the bull are still in the board)
            game.end_turn(self.positions())
            self.wait_clear = self.wait_clear or clear
            self._clear_turn()
            self.log(f"          (bot) {game.message}  | scores {game.scores}")
        else:
            label, pts, bot.spots[len(game.turn)] = bot.throw(game)
            self.darts.append(None)
            game.add_dart(label, pts)
            if game.finished:
                self.log(f"          (bot) {game.message}  | scores {game.scores}")
            elif at_once and not game.bull:
                self.play_bot(t, True)

    # -- one picture of the camera
    def process(self, frame, t, full=None):
        """Feed one picture (and, if the camera is bigger, the same picture at full size). True while nothing moves."""
        self.last_full = self.det.full = full      # (the steel point is followed in the full-size picture)
        still = self.gate.update(frame, t)
        if not self.calibrated or self.det.ref is None or self.need_empty:
            return still
        if not still:
            # something moves in front of the board: a dart comes in, or a hand pulls the darts out
            self.pending, self.hist, self.moved = None, [], True
        elif self._time_to_read(t):
            self.last_eval = t
            self._read(frame, t, full)
        return still

    def _time_to_read(self, t):
        """Four readings a second, but not of a picture that has been read already."""
        wait = 0.25
        if self.settled is not None and float((np.abs(self.gate.small - self.settled) > 18).mean()) <= 0.00012:
            if self.pending is None:
                wait = 1.5     # nothing new on the board. (Look now and then: a thin dart can stay below this threshold)
            elif self.pending_n >= 3 and self.empty_since is None:
                wait = 1.0
        return t - self.last_eval >= wait

    def _read(self, frame, t, full):
        raw = self.det.look(frame)
        if np.count_nonzero(raw) > MAX_SHARE * np.count_nonzero(self.det.roi):
            self.pending = None      # (three darts change 3 %: this is the light going on or off, or something in front)
            return
        seen = self.det.find(raw)
        extras = self._helper_extra(frame, raw, seen)
        seen = seen + extras
        # darts of the last reading that are still there although they are not found any more: three darts that touch each
        # other are one blob, too wide for a dart (this must not look like an empty board)
        found = np.zeros(raw.shape, bool)
        for d in seen:
            found |= d["mask"]
        kept = [d for d in self.seen if _share(raw, d) > 0.5 and _share(found, d) < 0.5]
        # three readings in a row must agree (this ignores wobbling, blur and passing hands), or three pictures in a row must be
        # the same: where darts touch, a little noise can make the tip jump from reading to reading for seconds
        now, before = self.det.crop(frame), self.last_read
        self.last_read = now
        self.same_n = self.same_n + 1 if before is not None and self.det.changed(now, before) < CHANGED else 0
        agree = self._agrees([d["tip"] for d in seen + kept])
        # nothing may have changed since the reading before this one: the camera catches some darts in the air (a streak in
        # one single picture), and the darts found in it can still be the same as before
        if before is not None and self.same_n == 0:
            self.pending_n = min(self.pending_n, 1)          # (the next reading that agrees counts)
            return
        if not agree and self.same_n < 2:
            return
        self.settled = self.gate.small
        if not seen:
            if self.base is not None and np.count_nonzero(self.det.look(frame, self.base)) < CHANGED:
                self.pending = None      # the picture is the same as with the darts in it: the detector only lost them
                return
            if not kept:
                if not self._still_in_board(t):
                    self._board_empty(frame, raw, t, full)
                return
        self.empty_since = None
        # darts that are counted stay exactly as they were counted; only new ones are looked at
        counted = []
        if not self.wait_clear:
            new, fresh = self._find_new(frame, raw, seen, extras)
            new = [d for d in new if not any(_dist(d["tip"], p["tip"]) < SAME_DART for p in self.ignored)]
            if new and self.pulled and self.game.leg_over:
                self.go_on()             # (somebody throws already)
            if new and (self.game.finished or self.game.bot_up):
                self._refresh_markers(seen + kept)      # (they stay new: they count if the win is taken back, or when the bot is ready)
                return
            self._measure(new, raw, fresh)
            counted = self._count(self._drop_parts(new, fresh), t)
        self.seen = seen + kept + [d for d in counted if not any(d is a for a in seen)]
        self.known = self.det.known_mask(self.seen, raw.shape)
        self.known_core = self.det.known_mask(self.seen, raw.shape, widen=False)
        self.base = self.det.crop(frame)
        self._refresh_markers(self.seen)
        if counted:
            self.snap("dart", frame, full)

    def _agrees(self, tips):
        """Does this reading show the same darts as the one before it (each within 4 pixels), three times in a row?"""
        left = None if self.pending is None else list(self.pending)
        for x, y in tips if left is not None else ():
            k = next((i for i, p in enumerate(left) if abs(p[0] - x) < 4.5 and abs(p[1] - y) < 4.5), None)
            if k is None:
                left = None
                break
            del left[k]
        same = left == []
        self.pending = tips
        self.pending_n = self.pending_n + 1 if same else 0
        self.hist = (self.hist + [tips])[-3:] if same else [tips]
        return self.pending_n >= 2

    def _still_in_board(self, t):
        """The board looks empty: has the turn to go on anyway?"""
        if self.game.turn and not self.game.bot_up:
            if len(self.game.turn) < self.game.turn_limit:
                # a turn with fewer than 3 darts only ends after the board has looked empty for a moment
                # (a lost dart or a hand in front must not end it)
                if self.empty_since is None:
                    self.empty_since = t
                if t - self.empty_since < 0.3:
                    return True
            if not self.moved:
                # a dart was entered by hand that the camera does not see: the board "looks empty" although that dart is
                # still in it. The turn only ends once something moved in front of the board (the darts pulled out);
                # otherwise the next picture of the empty board would have the dart in it, and the next turn would miss it
                self.pending = None
                return True
        return False

    def _board_empty(self, frame, raw, t, full):
        """The darts are out: the turn is over, and this is how the empty board looks now."""
        turn, darts = self.game.turn, []
        if self.game.bot_up:
            darts = self.darts            # (the bot ends its own turn)
        elif turn and len(turn) < self.game.turn_limit and not self.pulled and not any(self.darts) and set(self.game.labels) == {"Miss"}:
            darts = self.darts            # (only misses entered by hand, for darts that bounced out: there are darts left to throw)
        elif turn:
            self._end_turn(t)
            self.snap("empty", frame, full)
        if np.count_nonzero(raw) < 400:
            self.det.set_empty(frame, full)   # follows slow changes in light and focus
        self._darts_out()
        self.darts = darts
        self.tips, self.seen, self.known, self.known_core, self.base = [], [], None, None, None
        self.wait_clear, self.empty_since = False, None

    def _end_turn(self, t):
        self.log(f"[{t:5.1f}s] darts removed, turn total {self.game.turn_total()}")
        self.game.end_turn(self.positions())
        self._darts_out()
        self.log(f"          {self.game.message}  | scores {self.game.scores}")

    # -- which darts are new?
    def _find_new(self, frame, raw, seen, extras):
        """The darts of this reading that are not counted yet, and the picture of what changed since the last reading."""
        det, fresh = self.det, None
        on_board = lambda d: det.board_dist(d["tip"]) < R_SEARCH - 10
        if self.base is None:
            new = seen
        else:
            # first look at what changed since the last reading: a new dart shows up alone there, even if it sits between
            # others. Otherwise mask out the counted darts. In a picture that did not change there is no new dart, whatever
            # the search finds: a loose flight of a counted dart, or two counted darts that touch and look like a third one
            fresh, new = det.look(frame, self.base), []
            self._follow_moved(raw, fresh)
            if np.count_nonzero(fresh) >= CHANGED:
                new = [d for d in det.find(fresh) if not self._is_counted(d) and on_board(d)]
                new = new or det.find(raw, self.known)
                if not new and len(self.darts) < self.game.turn_limit:
                    # a new dart can hide in front of or behind a counted one, so that the cluster is one blob; its tip is
                    # then still not a counted dart's tip
                    new = [a for a in seen if self._near(a["tip"]) is None and on_board(a) and self._new_end(a)]
                    if not new:
                        r = self._fresh_dart(fresh, raw)
                        new = [r] if r else []
        out = []
        app = raw > 0 if fresh is None else (raw > 0) & (fresh > 0) & (self.known_core == 0)      # (all pixels that are new)
        for d in new:
            # the change since the last picture can be only a piece of a dart: take the whole cluster it is part of
            if not any(d is a for a in seen):
                d = self._whole(d, seen)
            if self._only_flight(d):
                free = app.copy()
                for a in seen:
                    if not (a["mask"] & d["mask"]).any():
                        free &= ~a["mask"]          # (the pixels of the other darts are not this one's)
                d = self._with_barrel(d, free)
            if not self._is_counted(d) and not any(d is n for n in out):       # (two pieces can belong to the same cluster)
                out.append(d)
        for e in extras:
            if self._near(e["tip"]) is None and all(_dist(e["tip"], n["tip"]) > 25 for n in out):
                out.append(e)
        return out, fresh

    def _follow_moved(self, raw, fresh):
        """A counted dart can lean another way now: the next dart touched it (and maybe bounced off), or it sags. Its outline
        is turned around its hole until it fits the picture again. What shows there is known from now on: it is no new dart."""
        solid, filled = [cv2.morphologyEx(raw, cv2.MORPH_CLOSE, np.ones((k, k), np.uint8)) > 0 for k in (9, 17)]
        x0, y0 = self.det.x0, self.det.y0
        for c in self.darts + self.ignored:
            if not c or _share(self.known_core, c) < 0.5 or _share(filled, c) > 1 - LEFT_PLACE:
                continue        # (entered by hand, or fallen out before, or still in its place)
            outline, hole = c["mask"].astype(np.uint8), (c["score_tip"][0] - x0, c["score_tip"][1] - y0)
            fresh[(cv2.dilate(outline, K9) > 0) & ~solid] = 0        # (the place that it left is no new dart)
            best, turn = max(TURNED_FITS, _share(solid, c) + 0.05), None
            for degrees in range(-30, 31, 2):
                for length in (0.92, 1, 1.08):          # (it looks shorter or longer when it leans)
                    m = cv2.getRotationMatrix2D(hole, degrees, length)
                    mask = cv2.warpAffine(outline, m, raw.shape[::-1], flags=cv2.INTER_NEAREST) > 0
                    fit = _share(solid, {"mask": mask})
                    if fit > best:
                        best, turn, c["mask"] = fit, m, mask
            if turn is None:
                continue        # (it fell out, or another dart hides it)
            area = cv2.dilate(c["mask"].astype(np.uint8), K9) > 0
            fresh[area] = 0
            self.known[area] = self.known_core[c["mask"] & solid] = 255
            if c["top"]:
                x, y = turn @ (c["top"][0] - x0, c["top"][1] - y0, 1)
                c["top"] = (float(x) + x0, float(y) + y0)
            if c["dir"]:
                x, y = turn[:, :2] @ c["dir"]
                c["dir"] = (float(x) / math.hypot(x, y), float(y) / math.hypot(x, y))
            self.log("          (a counted dart leans another way now)")

    def _only_flight(self, d):
        """Is only the flight of this dart found (far shorter than a dart, and wide down to its end)?"""
        if d.get("extra") or not d.get("top") or _dist(d["tip"], d["top"]) > 0.7 * self.det.dart_length(d["tip"]):
            return False
        ys, xs = np.where(d["mask"])
        rows = [xs[ys == y] for y in range(max(ys.min(), ys.max() - 40), ys.max() + 1)]
        return max(x.max() - x.min() for x in rows if len(x)) >= 14

    def _with_barrel(self, d, app):
        """The dart d, of which only the flight was found, together with the pieces of its barrel and its point: in front of
        a white field, or behind another dart, they can be too small to be found. `app`: the pixels they can be made of. They
        lie below the flight, in a cone that gets wider with the distance (which way the dart leans is not known yet)."""
        ys, xs = np.where(d["mask"])
        fx, fy, length = xs.mean(), ys.mean(), self.det.dart_length(d["tip"])
        n, lab, st, mid = cv2.connectedComponentsWithStats((app & ~d["mask"]).astype(np.uint8))
        down, side = mid[:, 1] - fy, np.abs(mid[:, 0] - fx)
        keep = (st[:, cv2.CC_STAT_AREA] >= 12) & (down > 0) & (down < 1.1 * length) & (side < 10 + 0.45 * down)
        keep[0] = False
        r = self.det.relaxed_dart(d["mask"] | keep[lab], app) if keep.any() else None
        return r if r and r["tip"][1] > d["tip"][1] + 10 else d

    def _whole(self, d, seen):
        """The biggest cluster (against the empty board) that the piece d is part of, or d itself. It must be bigger than d and
        reach as far down, and its lower end must be new: a cluster that ends in a counted dart has that dart's tip. No box of
        the helper detector, whose tip is only a rough guess."""
        if d.get("top") and _dist(d["tip"], d["top"]) > 0.85 * self.det.dart_length(d["tip"]):
            return d            # (as long as a dart: it is no piece)
        fits = [a for a in seen if not a.get("extra") and a["area"] > d["area"] and a["tip"][1] > d["tip"][1] - 8
                and (a["mask"] & d["mask"]).any() and _share(self.known_core, a) < 0.5 and self._new_end(a)
                and not self._holds_counted(a) and self._near(a["tip"]) is None]
        return max(fits, key=lambda a: a["area"], default=d)

    def _new_end(self, a):
        """Is the lower end of the cluster a new, and not a dart that is counted already?"""
        m = a["mask"].copy()
        m[:np.where(m)[0].max() - 20] = False
        return float((self.known_core[m] > 0).mean()) < 0.3

    def _same(self, a, b):
        """Is tip a the same dart as tip b? Its tip may move a little as the dart settles, mostly along the dart
        (up and down in the picture)."""
        return _dist(a, b) < SAME_DART or (abs(a[0] - b[0]) < 10 and abs(a[1] - b[1]) < 45)

    def _near(self, tip):
        """The counted dart that has its tip here, or None."""
        near = [d for d in self.darts if d and self._same(tip, d["tip"])]
        return min(near, key=lambda d: _dist(tip, d["tip"]), default=None)

    def _holds_counted(self, a):
        """Does the cluster a already contain the tip of a counted dart? Then it is several darts glued together, and its
        single fitted tip says nothing about the newest one."""
        m, h, w = a["mask"], a["mask"].shape[0], a["mask"].shape[1]
        for d in self.darts:
            if d:
                x, y = int(round(d["tip"][0] - self.det.x0)), int(round(d["tip"][1] - self.det.y0))
                # (the steel point lies ~13 px beyond the barrel, which is what the mask shows)
                if m[max(y - 16, 0):min(y + 4, h), max(x - 6, 0):min(x + 7, w)].any():
                    return True
        return False

    def _is_counted(self, d):
        """Is the piece d a dart that is counted already? A tip close to a counted one is that dart, but a tip only a little
        further along the dart (the loose zone of _same) can also be a new dart standing right behind it: then most of
        the piece lies outside the old darts' picture."""
        c = self._near(d["tip"])
        if c is None:
            return False
        if self.known_core is None:
            return True
        share = _share(self.known_core, d)
        if d["area"] >= NEW_AREA and share < 0.2:
            # a sizeable piece of new pixels that hardly touches the counted dart: a new dart right beside or in front of
            # it (a group in the 20), even though its tip is close to the counted one
            return False
        return _dist(c["tip"], d["tip"]) < SAME_DART or share >= 0.5

    def _fresh_dart(self, fresh, raw):
        """A new dart that the normal search did not find (flight and barrel fell apart into pieces that are each
        too small or too short, or most of it is hidden behind darts already there): everything that appeared
        since the last reading is one new dart. Its pieces are joined and measured with relaxed rules.
        None if too little appeared."""
        app = (fresh > 0) & (raw > 0) & (self.known_core == 0)
        if int(app.sum()) < RESCUE_AREA:
            return None
        # (no opening: the part of the barrel that shows beside the darts in front can be a sliver 3-4 px wide)
        n, lab, st, _ = cv2.connectedComponentsWithStats(app.astype(np.uint8))
        keep = np.zeros(n, bool)
        keep[1:] = st[1:, cv2.CC_STAT_AREA] >= 12
        if not keep.any():
            return None
        pieces = keep[lab]
        # pieces of one dart lie along one line, up to a flight's distance apart
        gn, gl = cv2.connectedComponents(cv2.dilate(pieces.astype(np.uint8), np.ones((81, 21), np.uint8)))
        sel = pieces & (gl == max(range(1, gn), key=lambda g: int((pieces & (gl == g)).sum())))
        if int(sel.sum()) < RESCUE_AREA:
            return None
        r = self.det.relaxed_dart(sel, app)
        return r if r and self.det.board_dist(r["tip"]) < R_SEARCH - 10 else None

    def _helper_extra(self, frame, raw, seen):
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
        det, extras = self.det, []
        for bx0, by0, bx1, by1 in boxes:
            def covers(d):
                """Is this box the dart d? Its tip is in the box or just below it (the boxes often end above the thin point),
                or most of its picture is in it."""
                tx, ty = d["tip"]
                if bx0 - 8 <= tx <= bx1 + 8 and by0 - 8 <= ty <= by1 + 30:
                    return True
                ys, xs = np.where(d["mask"])
                return len(xs) and ((xs + det.x0 >= bx0) & (xs + det.x0 <= bx1) & (ys + det.y0 >= by0) & (ys + det.y0 <= by1)).mean() > 0.5
            if any(covers(d) for d in [c for c in self.darts if c] + seen + extras):
                continue
            sel = np.zeros_like(raw, bool)
            ya, yb, xa, xb = int(by0 - det.y0), int(by1 - det.y0), int(bx0 - det.x0), int(bx1 - det.x0)
            ya, xa = max(ya, 0), max(xa, 0)
            sel[ya:yb, xa:xb] = raw[ya:yb, xa:xb] > 0
            dart = det.relaxed_dart(sel) or {"tip": ((bx0 + bx1) / 2, by1 + 4), "area": int(sel.sum()), "mask": sel}
            if det.board_dist(dart["tip"]) < R_SEARCH - 10:
                dart["extra"] = True
                extras.append(dart)
        return extras

    # -- where exactly did they hit?
    def _measure(self, new, raw, fresh):
        """Find the scored point of every new dart ("score_tip"). "tip" stays the estimate: it tells the darts apart."""
        for d in new:
            d["how"], r = "", None
            try:
                # (the darts counted so far, without this dart's own pixels, must not be glued to it)
                r = self.det.refine(d, None if self.known is None else (self.known > 0) & ~d["mask"])
            except Exception as e:
                self.log(f"          (tip refinement failed: {e})")
            if r is not None:
                d["how"] = f", refined {_dist(r, d['tip']):.1f}px"
                d["tip"] = r
            else:   # average the tip over the agreeing readings
                near = [min(h, key=lambda p: _dist(p, d["tip"])) for h in self.hist if h]
                near = [p for p in near if _dist(p, d["tip"]) <= 5]
                if len(near) >= 2:
                    d["tip"] = (sum(p[0] for p in near) / len(near), sum(p[1] for p in near) / len(near))
            d["score_tip"] = self.det.extend_tip(d, raw, self.known)
        for d in new:
            # hidden behind another dart? Only a dart that would score a Miss, or of which only the flight is seen, and that
            # appeared since the last reading (not a flight of a counted dart that comes up as a piece of its own)
            if fresh is None or _share(fresh, d) < 0.5 or not (self.det.score(d["score_tip"])[0] == "Miss" or self._only_flight(d)):
                continue
            hidden = self._hidden_tip(d, raw, new)
            if hidden is not None and self._behind(hidden):   # (a dart that misses the board beside other misses is no hidden hit)
                d["score_tip"] = hidden
                d["how"] += ", tip hidden behind a dart"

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
        if d.get("extra") or not d.get("dir"):
            return None
        vx, vy = d["dir"]
        (ex, ey), (tx, ty) = d["end"], d["top"]
        occ = self.known > 0
        h, w = occ.shape

        def inside(mask, s, ux, uy, r):
            """Is anything of the mask s pixels beyond the visible end of the dart in the direction u, or up to r beside it?"""
            for o in range(-r, r + 1):
                px, py = int(round(ex + ux * s - uy * o)) - det.x0, int(round(ey + uy * s + ux * o)) - det.y0
                if 0 <= px < w and 0 <= py < h and mask[py, px]:
                    return True
            return False

        start = next((s for s in range(1, 25) if inside(occ, s, vx, vy, 2)), None)
        seen = (ex - tx) * vx + (ey - ty) * vy
        length = det.dart_length((tx + vx * 105, ty + vy * 105))
        est = (tx + vx * length, ty + vy * length)
        # the darts that can stand in front of it, the one closest to its line
        best = None
        for o in [c for c in self.darts if c] + [o for o in others if o is not d and not o.get("extra")]:
            c = _point(o)
            along = (c[0] - tx) * vx + (c[1] - ty) * vy
            side = abs((c[0] - tx) * vy - (c[1] - ty) * vx)
            if along > seen - 5 and side < 30 and (best is None or side < best[0]):
                best = (side, c, o.get("dir"))
        if start is None:
            if best is None or det.score(d["score_tip"])[0] != "Miss" or seen >= 0.7 * length or det.to_board(est)[1] > 0 \
                    or det.board_dist(est) > 168:
                return None
        if best is not None:
            side, c, cd = best
            if cd:
                # only the flight of that dart (where its own flight belongs)? Then it is no new dart.
                top = (c[0] - cd[0] * det.dart_length(c), c[1] - cd[1] * det.dart_length(c))
                if side < 10 and _dist(top, (tx, ty)) < 15:
                    return None
                vx, vy = cd      # parallel to the dart in front
        length = det.dart_length((tx + vx * 105, ty + vy * 105))
        est = (tx + vx * length, ty + vy * length)
        # where does the dart show again below the one in front?
        if start is not None:
            s = start
            while s < start + 120 and inside(occ, s, vx, vy, 1):
                s += 1
            m = (raw > 0) & ~occ
            last, gap = None, 0
            for s2 in range(s, s + 40):
                if inside(m, s2, vx, vy, 2):
                    last, gap = s2, 0
                elif last is not None:
                    gap += 1
                    if gap > 4:
                        break
                elif s2 > s + 10:
                    break
            if last is not None:
                tip = (ex + vx * (last - det.score_back), ey + vy * (last - det.score_back))
                if _dist(tip, est) < 30:   # (where a dart of this length can end)
                    return tip
        return est

    def _behind(self, p, reach=25):
        """Does the point p lie behind a counted dart that is in the board (close to the line from the back of
        its flight to its scored point)?"""
        for d in self.darts:
            if not d or not d["top"] or self.det.score(d["score_tip"])[0] == "Miss":
                continue
            c, top = d["score_tip"], d["top"]
            n = _dist(c, top)
            if n < 1:
                continue
            ux, uy = (c[0] - top[0]) / n, (c[1] - top[1]) / n
            s = (p[0] - top[0]) * ux + (p[1] - top[1]) * uy
            if -5 <= s <= n + 10 and abs((p[0] - top[0]) * uy - (p[1] - top[1]) * ux) <= reach:
                return True
        return False

    # -- count them
    def _part_of(self, d, tip, axis):
        """Is the piece d only a part of the dart with this scored point and direction? The flight (or the end of
        the barrel) often comes up as a piece of its own: the thin shaft between them is lost on a dark wedge. Where
        the parts of a dart are is known from its point, its direction and the usual length of a dart."""
        ys, xs = np.where(d["mask"])
        if axis is None or not len(xs):
            return False
        length, (vx, vy) = self.det.dart_length(tip), axis
        x, y = xs + self.det.x0 - tip[0], ys + self.det.y0 - tip[1]
        back, side = -(x * vx + y * vy) / length, np.abs(x * vy - y * vx)
        # (half the width in pixels: the flight takes the upper half and stands up to 25 px out,
        # and further back more, because the measured direction can be up to some 15 degrees off when only the
        # lower half of the dart was seen well. A whole dart further up does not fit in there: it is too long)
        wide = np.where(back > 0.6, 27 + 0.2 * back * length, np.where(back > 0.42, 27, 13))
        inside = (back > -0.1) & (back < 1.3) & (side < wide)
        return float(inside.mean()) >= PART_SHARE

    def _drop_parts(self, new, fresh):
        """Take out the pieces that are only a part of another dart: of one that came in the same reading, or of a
        counted one, unless the piece is really new since the last reading (then it is a dart right behind it)."""
        # (the same dart twice: alone, and glued to its neighbour whose flight has another brightness now. The one whose own tip
        # lies nearest to the scored point stays, and the other one is gone before anything is compared with it)
        off = lambda x: _dist(x["tip"], _point(x))
        new = [d for d in new if not any(o is not d and _dist(_point(o), _point(d)) < 4 and (o["mask"] & d["mask"]).any()
                                         and off(o) < off(d) for o in new)]
        out = []
        for d in new:
            part = False
            for o in new:
                if o is d or not o.get("dir") or o.get("extra") or not self._part_of(d, _point(o), o["dir"]):
                    continue
                # (the point of a dart is always lower in the picture than its flight; of two that lie in each
                # other's outline, the one that reaches lower is the dart)
                if _point(o)[1] > _point(d)[1] or (d.get("extra") and _point(o)[1] > _point(d)[1] - 20):
                    part = True
            if not part and fresh is not None and d["mask"].any() and _share(fresh, d) < 0.3:
                part = any(c and self._part_of(d, c["score_tip"], c["dir"]) for c in self.darts + self.ignored)
            if not part:
                out.append(d)
        return out

    def _stands_apart(self, d):
        """Does a good part of the new piece d lie beside the darts that were there before (so it is no part of them)?"""
        return self.known is not None and np.count_nonzero(d["mask"] & (self.known == 0)) >= 300

    def _count(self, new, t):
        """Give the new darts to the game. Returns the ones that counted."""
        if new and self.pulled and not self.game.finished:
            self._end_turn(t)        # a corrected turn whose darts were out already: these are the next player's
        now = []                     # the darts counted in this reading
        # real darts first: the flight of a dart that sticks out above the board can come up as a piece of its
        # own in the same reading, and is only recognised as that dart's flight once the dart is counted
        scored = [(d, self.det.score(d["score_tip"])) for d in new]
        for d, (lab, pts) in sorted(scored, key=lambda x: (x[1][0] == "Miss", x[0]["tip"][1])):
            above = lambda p, reach, by: _dist(d["tip"], p["tip"]) < reach and d["tip"][1] < p["tip"][1] - by
            if lab == "Miss" and not self._stands_apart(d) \
                    and any(above(p, 75, 20) and d["area"] < 1.5 * p["area"] for p in self.darts + self.ignored if p):
                continue   # only the flight of a dart that is already counted (a piece clearly bigger than that
                           # whole dart is another dart, stuck beside it)
            if lab == "Miss" and any(above(p, 120, 30) for p in now):
                continue   # the flight of a dart that came in with it: it is often bigger than the dart
                           # itself, whose thin barrel hardly shows, so the size test above does not apply
            if self.game.finished or self.game.bot_up or any(_dist(d["tip"], p["tip"]) < 12 for p in now):
                continue   # (the same dart found twice in this reading: by the classic method and by the helper)
            if len(self.game.turn) < self.game.turn_limit:
                self.game.add_dart(lab, pts)
                self.darts.append({k: d.get(k) for k in ("tip", "score_tip", "area", "mask", "top", "dir")})
                now.append(d)
                more = _dist(d["score_tip"], d["tip"])
                self.log(f"[{t:5.1f}s] dart {len(self.darts)}: {lab} = {pts}  (tip at {d['tip'][0]:.1f},{d['tip'][1]:.1f}"
                         f"{d['how']}{f', point +{more:.1f}px' if more else ''})")
            elif not self.told:
                self.told = True
                self.log(f"[{t:5.1f}s] extra dart ignored: {lab} (remove the darts)")
        return now

    def _refresh_markers(self, seen):
        marks = [(d["tip"], self.game.turn[i][0]) for i, d in enumerate(self.darts) if d and i < len(self.game.turn)]
        for d in seen:   # darts seen but not counted (more than three, or not yet settled)
            if not any(self._same(d["tip"], k) for k, _ in marks):
                marks.append((d["tip"], self.det.score(d["tip"])[0]))
        self.tips = marks
