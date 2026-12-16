#!/usr/bin/env python3
"""
Dart scorer: detects darts with the camera and scores them.

Needs calibration.json (made with dartboard_calibrate.py) and
dartboard_calibrate.py in the same folder.

Usage (Windows):
    py dartscorer.py                       # USB camera 0, X01 game from 501
    py dartscorer.py --source 1            # another camera
    py dartscorer.py --game 301            # play 301
    py dartscorer.py --game 0              # just count up
    py dartscorer.py --straight-out        # no double needed to finish
    py dartscorer.py --source clip.mp4 --empty-at 12 --no-gui    # test on a video

Keys:
    B  take a picture of the EMPTY board (do this first, hands away)
    M  add a miss (0 points) by hand - for a dart that fell out or bounced off
    U  undo last dart               N  start a new turn manually
    R  restart the game             O  show/hide the ring overlay
    S  save a picture to the debug folder (use it when the score is wrong)
    Q  quit
"""
import argparse, copy, functools, itertools, re, socket, subprocess, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
import sys
import time

import cv2
import numpy as np

from dartboard_calibrate import (CALIB_FILE, R_DOUBLE_OUT, Source, board_point,
                                 draw_overlay, put_text, score_from_board)

EMPTY_FILE = "empty_board.png"
DEBUG_DIR = "debug"
WIN = "Dart scorer"
R_SEARCH = 340          # mm from the bull: also looks at the black ring around the board
SAME_DART = 14          # pixels: a tip this close to a counted dart is that dart
K5 = np.ones((5, 5), np.uint8)
K7 = np.ones((7, 7), np.uint8)
K9 = np.ones((9, 9), np.uint8)
GLUE = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 29))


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

    def _crop(self, frame):
        g = cv2.cvtColor(frame[self.y0:self.y1, self.x0:self.x1], cv2.COLOR_BGR2GRAY)
        return cv2.GaussianBlur(g, (5, 5), 0).astype(np.float32)

    def set_empty(self, frame):
        self.ref = self._crop(frame)

    def look(self, frame, base=None):
        """The difference from the empty board (or from `base`, an earlier cropped picture,
        which shows only what is new), as a 0/255 picture."""
        ref = self.ref if base is None else base
        cur = self._crop(frame)
        gain = float(np.median(ref[self.board])) / max(1.0, float(np.median(cur[self.board])))
        cur = np.clip(cur * gain, 0, 255)  # cancels slow brightness changes
        self._diff = np.abs(cur - ref)
        return ((self._diff > self.thr) & self.roi).astype(np.uint8) * 255

    def find(self, raw, known=None):
        """Return one dict per dart: tip (x, y) in image pixels, area, mask."""
        if known is not None:
            raw = raw.copy()
            raw[known > 0] = 0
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
        return darts

    def _make_dart(self, sel, depth=0):
        """dict for a dart, None for rubbish, 'weak' if too short/lying (may join another piece).
        The axis is fitted on the lower, thin part (the barrel) only, so flights, shadows and
        a neighbouring dart do not tilt it. A merged cluster gives its lowest dart first; the
        rest is then examined once more for a second dart."""
        ys, xs = np.where(sel)
        if len(xs) < self.min_area:
            return None
        width = int(xs.max() - xs.min() + 1)
        height = int(ys.max() - ys.min() + 1)
        if len(xs) > self.max_area or width > 110 or height > 260:
            return None  # far bigger than a dart: a hand or an arm
        pts = np.column_stack((xs, ys)).astype(np.float32)
        vx, vy, x0, y0 = [float(v) for v in cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01).ravel()]
        if vy < 0:
            vx, vy = -vx, -vy
        if abs(vx) > 0.7:      # lying down: board edge or bracket, or a lone flight
            return "weak"
        along = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        extent = float(along.max() - along.min())
        if extent < self.min_extent:
            return "weak"  # too short: just a flight or a shadow
        # axis again, from the lowest ~70 px of the cluster (the barrel)
        low = pts[:, 1] >= pts[:, 1].max() - 70
        if low.sum() >= 40:
            lx, ly, lx0, ly0 = [float(v) for v in cv2.fitLine(pts[low], cv2.DIST_L2, 0, 0.01, 0.01).ravel()]
            if ly < 0:
                lx, ly = -lx, -ly
            if abs(lx) < 0.7 and abs(lx - vx) < 0.5:
                vx, vy, x0, y0 = lx, ly, lx0, ly0
                along = (pts[:, 0] - x0) * vx + (pts[:, 1] - y0) * vy
        k = int(np.argmax(along))
        tip, tmax = (float(pts[k, 0]), float(pts[k, 1])), float(along[k])
        tip = self._walk_to_tip(x0, y0, vx, vy, tmax, tip)
        tip = (tip[0] + self.x0, tip[1] + self.y0)
        out = {"tip": tip, "area": int(len(xs)), "mask": sel}
        if depth == 0 and len(xs) > 1500:
            # probably two darts: cut the barrel of this one away and look at what is left
            perp = np.abs((pts[:, 0] - x0) * vy - (pts[:, 1] - y0) * vx)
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

    def _walk_to_tip(self, x0, y0, vx, vy, tmax, tip):
        """The silver barrel ends at tmax; the thin steel point goes on for about 13 px more
        (measured on many darts). It cannot be seen on a black wedge, and on a white wedge the
        dart's shadow would make it look longer, so a fixed length is the most reliable."""
        end = tmax + self.min_point
        return (x0 + vx * end, y0 + vy * end)

    @staticmethod
    def known_mask(darts, shape):
        if not darts:
            return None
        union = np.zeros(shape, np.uint8)
        for d in darts:
            union[d["mask"]] = 255
        return cv2.dilate(union, K9)

    def to_board(self, pt):
        b = cv2.perspectiveTransform(np.array([[pt]], dtype=np.float32), self.H)[0][0]
        return float(b[0]), float(b[1])

    def score(self, tip):
        return score_from_board(*self.to_board(tip))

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


class DebugSaver:
    """Writes debug/log.txt and a picture each time a dart is counted or the board empties,
    so that a wrong reading can be sent in and reproduced exactly."""

    def __init__(self, folder):
        self.folder, self.n = folder, 0
        if folder:
            os.makedirs(folder, exist_ok=True)
            self._tidy(folder)
            self.logfile = open(os.path.join(folder, "log.txt"), "a", encoding="utf-8")
            self.logfile.write(f"\n=== started {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")

    @staticmethod
    def _tidy(folder, keep_days=3, keep_log_bytes=300000):
        """Delete debug pictures older than a few days and trim the log, so the folder stays small."""
        try:
            limit = time.time() - keep_days * 86400
            for f in os.listdir(folder):
                p = os.path.join(folder, f)
                if f.lower().endswith(".jpg") and os.path.getmtime(p) < limit:
                    os.remove(p)
            lp = os.path.join(folder, "log.txt")
            if os.path.exists(lp) and os.path.getsize(lp) > keep_log_bytes:
                with open(lp, "rb") as fh:
                    fh.seek(-keep_log_bytes // 2, os.SEEK_END)
                    tail = fh.read()
                with open(lp, "wb") as fh:
                    fh.write(tail)
        except OSError:
            pass

    def log(self, msg):
        print(msg)
        if self.folder:
            self.logfile.write(msg + "\n")
            self.logfile.flush()

    def snap(self, tag, frame, t):
        if not self.folder:
            return
        self.n += 1
        name = f"{time.strftime('%H%M%S')}_{self.n:03d}_{tag}.jpg"
        cv2.imwrite(os.path.join(self.folder, name), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        self.log(f"          saved {name}")

    def save_empty(self, frame):
        if self.folder:
            cv2.imwrite(os.path.join(self.folder, "empty_board.png"), frame)


# ---- game ------------------------------------------------------------------
DOUBLE_PREF = [20, 16, 8, 10, 12, 18, 4, 6, 14, 2, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19]


def _dart_options():
    opts = []
    for n in range(20, 0, -1):
        opts += [(f"T{n}", 3 * n, False), (f"D{n}", 2 * n, True), (str(n), n, False)]
    opts += [("Bull", 50, True), ("25", 25, False)]
    return opts


_OPTS = _dart_options()


@functools.lru_cache(maxsize=None)
def checkouts(rem, darts, double_out=True, limit=3):
    """The best ways to finish `rem` in at most `darts` darts: fewest darts first, then a
    favourite double (D20, D16, D8 ...), and the big scores first."""
    if rem < 2 or darts < 1 or rem > 60 * darts:
        return []
    found = []

    def last_ok(o):
        return o[2] if double_out else True

    def rec(left, k, seq):
        if k == 1:
            for o in _OPTS:
                if o[1] == left and last_ok(o):
                    found.append(seq + [o])
            return
        for o in _OPTS:
            if o[1] < left and (not seq or o[1] <= seq[-1][1]):
                rec(left - o[1], k - 1, seq + [o])
        for o in _OPTS:
            if o[1] == left and last_ok(o):
                found.append(seq + [o])

    for k in range(1, darts + 1):
        rec(rem, k, [])
        if found:
            break

    def pref(seq):
        last = seq[-1][0]
        if last == "Bull":
            lp = 11
        elif last.startswith("D"):
            lp = DOUBLE_PREF.index(int(last[1:])) if int(last[1:]) in DOUBLE_PREF else 20
        else:
            lp = 30
        firsts = sum(0 if o[0] in ("T20", "T19", "T18") else 1 for o in seq[:-1])
        return (len(seq), lp + firsts * 3)

    uniq = {}
    for seq in found:
        uniq.setdefault(tuple(o[0] for o in seq), seq)
    best = sorted(uniq.values(), key=pref)[:limit]
    return [[o[0] for o in seq] for seq in best]


CRICKET = [20, 19, 18, 17, 16, 15, 25]
_EVENT_IDS = itertools.count(1)


def points_from_label(label):
    """'T20' -> 60, 'D16' -> 32, '5' -> 5, 'Bull 50' -> 50, '25' -> 25, 'Miss' -> 0."""
    p = parse_label(label)
    if label == "Bull 50":
        return 50
    if label == "25":
        return 25
    return 0 if not p else p[0] * p[1]


def parse_label(label):
    """'T20' -> (20, 3), 'D16' -> (16, 2), '5' -> (5, 1), 'Bull 50' -> (25, 2), '25' -> (25, 1)."""
    if label in ("Miss", "", None):
        return None
    if label == "Bull 50":
        return 25, 2
    if label[0] in "TD" and label[1:].isdigit():
        return int(label[1:]), 3 if label[0] == "T" else 2
    return (int(label), 1) if label.isdigit() else None


class Game:
    """501 / 301 (any start score, with or without double out) or Cricket, for 1 to 4 players."""

    def __init__(self, mode="501", double_out=True, names=("Player 1",)):
        self.started = False     # becomes True when a game is chosen on the scoreboard page or darts are thrown
        self.starter = 0
        self.configure(mode, double_out, names)

    def configure(self, mode, double_out, names):
        mode = str(mode).lower()
        self.cricket = mode == "cricket"
        self.start = 0 if self.cricket else int(mode)
        self.double_out = bool(double_out)
        self.names = [str(n).strip()[:14] or f"Player {i + 1}" for i, n in enumerate(list(names)[:4])] or ["Player 1"]
        self.reset()

    def reset(self, rematch=False):
        n = len(self.names)
        self.starter = (self.starter + 1) % n if rematch else 0     # the starting player alternates
        self.scores = [0 if self.cricket else self.start] * n
        self.marks = [{c: 0 for c in CRICKET} for _ in range(n)]
        self.history = [[] for _ in range(n)]
        self.cur = self.starter
        self.turn = []
        self.final_turn = []      # the darts of the winning turn, kept on screen
        self.message = ""
        self.finished = False
        self.finished_at = None
        self.winner = None
        self._win_snap = None
        self.event = {"id": next(_EVENT_IDS)}

    # -- the turn in progress
    @property
    def remaining(self):
        return self.scores[self.cur]

    @property
    def name(self):
        return self.names[self.cur]

    def add_dart(self, label, pts):
        if len(self.turn) < 3 and not self.finished:
            self.turn.append((label, pts))
            self.started = True
            self._check_win()

    def set_dart(self, k, label):
        """Correct dart k of this turn by hand (or add it, if k is the next free place)."""
        self._reopen()
        pts = points_from_label(label)
        if 0 <= k < len(self.turn):
            self.turn[k] = (label, pts)
        elif k == len(self.turn) and k < 3:
            self.turn.append((label, pts))
        else:
            return False
        self.started = True
        self._check_win()
        return True

    def undo(self):
        self._reopen()
        if self.turn:
            self.turn.pop()
            self._check_win()

    def _save(self):
        keys = ("scores", "marks", "history", "cur", "turn", "final_turn", "message", "finished",
                "finished_at", "winner", "event")
        return copy.deepcopy({k: getattr(self, k) for k in keys})

    def _reopen(self):
        """The winning turn was a misreading: take the win back so the darts can be corrected."""
        if self.finished and self._win_snap is not None:
            for k, v in self._win_snap.items():
                setattr(self, k, v)
            self._win_snap = None

    def _check_win(self):
        """Declare the winner the moment the winning dart is in (no need to remove the darts)."""
        if self.finished or not self.turn:
            return
        if self.cricket:
            marks, pts = self._cricket_apply(self.cur, self.turn)
            others = [self.scores[j] for j in range(len(self.names)) if j != self.cur]
            if not (all(v == 3 for v in marks.values()) and pts >= max(others, default=0)):
                return
        else:
            new, bust = self.live()
            if new != 0 or bust:
                return
        snap = self._save()
        self.end_turn()
        if self.finished:
            self._win_snap = snap
        else:
            for k, v in snap.items():
                setattr(self, k, v)

    def turn_total(self):
        return sum(p for _, p in self.turn)

    def _cricket_apply(self, i, darts):
        marks, pts = dict(self.marks[i]), self.scores[i]
        others = [j for j in range(len(self.names)) if j != i]
        for lab, _ in darts:
            p = parse_label(lab)
            if not p or p[0] not in CRICKET:
                continue
            n, mult = p
            for _ in range(mult):
                if marks[n] < 3:
                    marks[n] += 1
                elif not others or any(self.marks[j][n] < 3 for j in others):
                    pts += n          # bull counts 25
        return marks, pts

    def live(self):
        """State of the current player once the darts so far are counted: (score, bust)."""
        if self.cricket:
            return self._cricket_apply(self.cur, self.turn)[1], False
        new = self.remaining - self.turn_total()
        bust = new < 0 or (self.double_out and new == 1)
        if new == 0 and self.turn and self.double_out and not (
                self.turn[-1][0].startswith("D") or self.turn[-1][0] == "Bull 50"):
            bust = True
        return new, bust

    def _event(self, kind, text, who=None):
        self.event = {"id": next(_EVENT_IDS), "kind": kind, "text": text, "who": self.name if who is None else who}

    def end_turn(self):
        if not self.turn:
            return
        i, total = self.cur, self.turn_total()
        entry = {"darts": [l for l, _ in self.turn], "total": total, "bust": False, "text": str(total)}
        if self.cricket:
            marks, pts = self._cricket_apply(i, self.turn)
            gained = sum(marks.values()) - sum(self.marks[i].values())
            self.marks[i], self.scores[i] = marks, pts
            entry.update(total=gained, gained=gained, text=f"{gained} marks")
            others = [self.scores[j] for j in range(len(self.names)) if j != i]
            if all(v == 3 for v in marks.values()) and pts >= max(others, default=0):
                self.finished, self.winner = True, i
                self._event("win", "GAME SHOT!")
            elif any(l.startswith("T") for l in entry["darts"]) and gained >= 7:
                self._event("big", "Great turn!")
        else:
            new, bust = self.live()
            if bust:
                entry.update(bust=True, text="BUST", total=0)
                self._event("bust", "BUST")
            else:
                self.scores[i] = new
                if new == 0:
                    self.finished, self.winner = True, i
                    self._event("win", "GAME SHOT!")
                elif total == 180:
                    self._event("180", "ONE HUNDRED AND EIGHTY!")
                elif total >= 100:
                    self._event("ton", f"{total}!")
        self.history[i].append(entry)
        self.message = f"{self.names[i]}: {entry['text']}" + ("  - GAME SHOT!" if self.finished else "")
        if self.finished:
            self.final_turn = list(self.turn)
            self.finished_at = time.time()
        self.turn = []
        if not self.finished:
            self.cur = (self.cur + 1) % len(self.names)

    def average(self, i):
        h = self.history[i]
        if not h:
            return None
        if self.cricket:
            return round(sum(e.get("gained", 0) for e in h) / len(h), 2)   # marks per round
        return round(sum(e["total"] for e in h) / len(h), 1)               # 3-dart average

    def to_dict(self, positions=None):
        n = len(self.names)
        score, bust = self.live()
        players = []
        for i in range(n):
            cur = i == self.cur and not self.finished
            marks, pts = (self._cricket_apply(i, self.turn) if (self.cricket and cur) else
                          (self.marks[i], self.scores[i]))
            players.append({
                "name": self.names[i],
                "score": (pts if self.cricket else (score if (cur and not bust) else self.scores[i])),
                "committed": self.scores[i],
                "marks": [marks[c] for c in CRICKET],
                "avg": self.average(i),
                "last": self.history[i][-1] if self.history[i] else None,
                "turns": len(self.history[i]),
                "active": cur,
                "finish": [],
            })
            if not self.cricket and not self.finished:
                sc = score if cur else self.scores[i]
                left = (3 - len(self.turn)) if cur else 3
                if 2 <= sc <= 170 and left > 0 and not (cur and bust):
                    ways = checkouts(sc, left, self.double_out, 1)
                    players[-1]["finish"] = ways[0] if ways else []
        turn = []
        shown = self.turn or (self.final_turn if self.finished else [])
        for k, (lab, pts) in enumerate(shown):
            pos = positions[k] if positions and k < len(positions) else None
            turn.append({"label": lab, "pts": pts, "x": pos[0] if pos else None, "y": pos[1] if pos else None})
        ways, who = [], self.name
        if not self.cricket and not self.finished and not bust:
            if len(self.turn) >= 3:
                nxt = (self.cur + 1) % n
                who, ways = self.names[nxt], checkouts(self.scores[nxt] if n > 1 else score, 3, self.double_out)
            elif len(self.turn) < 3:
                ways = checkouts(score, 3 - len(self.turn), self.double_out)
        return {
            "mode": "cricket" if self.cricket else str(self.start),
            "double_out": self.double_out, "names": self.names, "cur": self.cur,
            "started": self.started, "finished": self.finished, "winner": self.winner, "message": self.message,
            "players": players, "turn": turn, "bust": bust, "turn_total": self.turn_total() if self.turn else sum(p for _, p in shown),
            "complete": len(self.turn) >= 3, "winner_name": self.names[self.winner] if self.winner is not None else None, "checkout": {"who": who, "ways": ways},
            "event": self.event, "cricket": CRICKET,
        }


# ---- main logic shared by GUI and headless test ---------------------------
class Scorer:
    def __init__(self, H, shape, game, log=print, snap=None):
        self.det = DartDetector(H, shape)
        self.helper = None         # optional helper detector (see load_helper)
        self.gate = StillnessGate()
        self.game = game
        self.known = None        # where darts that are already counted sit
        self.dart_tips = []      # tip of each counted dart this turn (None = added by hand)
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

    def set_empty(self, frame, t=0.0):
        self.det.set_empty(frame)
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

    def _same(self, a, b):
        """Is tip a the same dart as tip b? Its tip may move a little as the dart settles,
        mostly along the dart (up/down in the picture)."""
        dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
        return math.hypot(dx, dy) < SAME_DART or (dx < 10 and dy < 45)

    def _near(self, tip, exclude=()):
        best, bd = None, 1e9
        for i, k in enumerate(self.dart_tips):
            if k is None or i in exclude or not self._same(tip, k):
                continue
            d = math.hypot(k[0] - tip[0], k[1] - tip[1])
            if d < bd:
                best, bd = i, d
        return best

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

    def process(self, frame, t):
        """Feed one frame. Returns True while the picture is still."""
        still = self.gate.update(frame, t)
        if self.det.ref is None:
            return still
        if not still:
            self.pending = None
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
        allc = allc + extras
        sig = sorted((round(d["tip"][0]), round(d["tip"][1])) for d in allc)
        # commit only when three checks in a row agree (ignores wobbling, blur and passing hands)
        same = self.pending is not None and len(self.pending) == len(sig) and all(
            abs(a[0] - b[0]) <= 4 and abs(a[1] - b[1]) <= 4 for a, b in zip(self.pending, sig))
        self.pending_n = self.pending_n + 1 if same else 0
        self.pending = sig
        if self.pending_n < 2:
            return still
        self.settled = small
        if not allc and self.known is not None:
            # darts that were counted: if their pixels still differ from the empty board they
            # are still there, even if the detector lost them for a moment
            kn = self.known > 0
            if kn.any() and float((raw[kn] > 0).mean()) > 0.12:
                self.pending = None
                return still
        if not allc and self.game.turn and len(self.game.turn) < 3:
            # a turn with fewer than 3 darts only ends after the board has looked empty
            # for a good 2 seconds (a lost dart or a hand in front must not end it)
            if self.empty_since is None:
                self.empty_since = t
            if t - self.empty_since < 2.0:
                self.pending = None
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
                self.det.set_empty(frame)
                self.last_ref = t
            return still

        # 1) darts that are already counted stay exactly as they were counted (locked)
        # 2) new darts: first look at what changed since the last reading (a new dart shows up
        #    alone there, even if it sits between others); otherwise mask out the counted darts
        newc = []
        if allc:
            if self.base is not None and self.known is not None:
                newc = self.det.find(self.det.look(frame, self.base))
                newc = [d for d in newc if self._near(d["tip"]) is None
                        and self.det.board_dist(d["tip"]) < R_SEARCH - 10]
                if not newc:
                    newc = self.det.find(raw, self.known)
            else:
                newc = allc
            # the diff against the last picture can give only a piece of a dart: use the
            # full cluster (against the empty board) that this piece belongs to
            fixed = []
            for d in newc:
                best = None
                for a in allc:
                    if (a["mask"] & d["mask"]).any() or math.hypot(a["tip"][0] - d["tip"][0],
                                                                  a["tip"][1] - d["tip"][1]) < 70:
                        if self._near(a["tip"]) is None and (best is None or a["area"] > best["area"]):
                            best = a
                fixed.append(best or d)
            newc = [d for d in fixed if self._near(d["tip"]) is None]
            for e in extras:
                if self._near(e["tip"]) is None and all(math.hypot(e["tip"][0] - n["tip"][0], e["tip"][1] - n["tip"][1]) > 25 for n in newc):
                    newc.append(e)
        counted = False
        if self.wait_clear:
            newc = []
        for d in sorted(newc, key=lambda d: d["tip"][1]):
            lab, pts = self.det.score(d["tip"])
            if lab == "Miss" and any(math.hypot(d["tip"][0] - p[0], d["tip"][1] - p[1]) < 75
                                     for p in self.dart_tips):
                continue   # only the flight of a dart that is already counted
            if self.game.finished:
                continue
            if len(self.game.turn) < 3:
                self.game.add_dart(lab, pts)
                self.dart_tips.append(d["tip"])
                counted = True
                self.log(f"[{t:5.1f}s] dart {len(self.dart_tips)}: {lab} = {pts}  "
                         f"(tip at {d['tip'][0]:.0f},{d['tip'][1]:.0f})")
            else:
                self.log(f"[{t:5.1f}s] extra dart ignored: {lab} (remove the darts)")
        self.known = self.det.known_mask(allc, raw.shape)
        self.base = self.det._crop(frame) if allc else None
        self._refresh_markers(allc)
        if counted:
            self.snap("dart", frame, t)
        if not allc:
            self.wait_clear = False
            self.empty_since = None
            if self.game.turn:  # board empty again: the turn is over
                self.log(f"[{t:5.1f}s] darts removed, turn total {self.game.turn_total()}")
                self.game.end_turn()
                self.dart_tips = []
                self.log(f"          {self.game.message}  | scores {self.game.scores}")
                self.snap("empty", frame, t)
            if np.count_nonzero(raw) < 400:
                self.det.set_empty(frame)   # follows slow changes in light and focus
                self.last_ref = t
            self.known = None
            self.dart_tips = []
        return still


def _panel(img, x, y, w, h, alpha=0.55):
    sub = img[y:y + h, x:x + w]
    img[y:y + h, x:x + w] = (sub * (1 - alpha)).astype(np.uint8)


def draw_hud(img, scorer, still, show_overlay, H, fps=None, url=None):
    """Small status panel in the camera window. The real scoreboard is the web page."""
    if show_overlay:
        draw_overlay(img, H)
    for tip, label in scorer.tips:
        p = (int(tip[0]), int(tip[1]))
        cv2.circle(img, p, 6, (0, 255, 0), 2, cv2.LINE_AA)
        put_text(img, label, (p[0] + 8, p[1] + 5), 0.6, (0, 255, 0), 2)
    g = scorer.game
    if scorer.det.ref is None:
        put_text(img, "Empty the board, then press B to take the reference picture",
                 (15, 30), 0.7, (0, 255, 255), 2)
        return
    n = len(g.names)
    _panel(img, 0, 0, 300, 50 + 34 * n + 120)
    x, y = 15, 30
    put_text(img, ("Cricket" if g.cricket else f"{g.start} " + ("double out" if g.double_out else "straight out")),
             (x, y), 0.6, (180, 180, 180), 1)
    y += 30
    for i, name in enumerate(g.names):
        cur = (i == g.cur) and not g.finished
        col = (0, 255, 255) if cur else (255, 255, 255)
        put_text(img, f"{'>' if cur else ' '} {name}", (x, y), 0.7, col, 2)
        put_text(img, f"{g.scores[i]}", (x + 215, y), 0.8, col, 2)
        y += 34
    y += 6
    for i in range(3):
        txt = f"{i + 1}: {g.turn[i][0]} = {g.turn[i][1]}" if i < len(g.turn) else f"{i + 1}: -"
        put_text(img, txt, (x, y), 0.65, (255, 255, 255) if i < len(g.turn) else (120, 120, 120))
        y += 26
    if len(g.turn) >= 3 and not g.finished:
        put_text(img, "Remove the darts", (x, y + 4), 0.65, (0, 200, 255), 2)
    if g.finished:
        put_text(img, f"{g.names[g.winner]} wins!", (x, y + 4), 0.8, (0, 255, 0), 2)
    status = ("waiting..." if not still else "ready") + (f"   {fps:.0f} fps" if fps else "")
    if url:
        status += f"   scoreboard: {url}"
    put_text(img, status, (15, img.shape[0] - 15), 0.5, (180, 180, 180))


class PcVoice:
    """Says 'Game on' and 'Game shot' through the pc's speakers (Windows speech)."""

    def __init__(self, enabled=True):
        self.enabled = enabled and sys.platform == "win32"
        self.lock = threading.Lock()

    def say_event(self, ev):
        kind = ev.get("kind")
        who = re.sub(r"[^A-Za-z0-9 ]", "", str(ev.get("who", "")))
        text = {"start": "Game on", "win": f"Game shot. {who} wins the game", "180": "One hundred and eighty"}.get(kind)
        if text:
            self.say(text)

    def say(self, text):
        if not self.enabled:
            return
        script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "try { $v = $s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo } | Where-Object { $_.Culture.Name -like 'en*' } | "
                  "Select-Object -First 1; if ($v) { $s.SelectVoice($v.Name) } } catch {}; "
                  f"$s.Speak('{text}')")

        def run():
            with self.lock:
                try:
                    subprocess.run(["powershell", "-NoProfile", "-Command", script], timeout=20,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                except (OSError, subprocess.SubprocessError):
                    pass
        threading.Thread(target=run, daemon=True).start()


# ---- web scoreboard (shown on a TV / phone / second screen) -----------------
def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))      # nothing is sent; it only picks the right network card
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


class ScoreServer:
    """Serves scoreboard.html and the game state; takes button presses (undo, new game ...) back."""

    def __init__(self, get_state, push_action, port=8000):
        self.get_state, self.push_action, self.port = get_state, push_action, port
        html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "scoreboard.html")
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = self.path.split("?")[0]
                if path == "/api/state":
                    self._send(200, json.dumps(outer.get_state()).encode(), "application/json")
                elif path in ("/", "/index.html"):
                    try:
                        with open(html_path, "rb") as f:
                            self._send(200, f.read(), "text/html; charset=utf-8")
                    except OSError:
                        self._send(404, b"scoreboard.html not found next to dartscorer.py", "text/plain")
                else:
                    self._send(404, b"not found", "text/plain")

            def do_POST(self):
                if self.path == "/api/action":
                    try:
                        n = int(self.headers.get("Content-Length", 0))
                        outer.push_action(json.loads(self.rfile.read(n) or b"{}"))
                        self._send(200, b"{}", "application/json")
                    except (ValueError, OSError):
                        self._send(400, b"{}", "application/json")
                else:
                    self._send(404, b"not found", "text/plain")

        self.httpd = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()


def handle_action(a, scorer, game, frame, t, debug):
    """A button press from the scoreboard page."""
    kind = a.get("type")
    if kind == "new":
        game.configure(a.get("mode", "501"), a.get("double_out", True), a.get("names", ["Player 1"]))
        game.started = True
        scorer.reset_darts()
        game._event("start", "GAME ON", "")
        debug.log(f"          new game: {game.names} {'cricket' if game.cricket else game.start}")
    elif kind == "rematch":
        game.reset(rematch=True)
        scorer.reset_darts()
        game._event("start", "GAME ON", "")
    elif kind in ("set", "undo", "miss"):
        # every manual correction saves a picture + what the camera saw, so it can be reproduced
        seen = [lab for _, lab in scorer.tips]
        before = [l for l, _ in (game.turn or game.final_turn)]
        if kind == "set":
            try:
                scorer.set_dart(int(a.get("index", 0)), str(a.get("label", "Miss")))
            except (TypeError, ValueError):
                return
        elif kind == "undo":
            scorer.undo()
        else:
            scorer.add_miss()
        after = [l for l, _ in (game.turn or game.final_turn)]
        debug.log(f"          EDIT ({kind}): counted {before} -> {after} | camera saw {seen}")
        debug.snap("edit", frame, t)
    elif kind == "snap":
        note = str(a.get("note", "")).strip()[:300]
        if note:
            debug.log(f"          NOTE: {note}")
        debug.snap("manual", frame, t)
    elif kind == "reference":
        scorer.set_empty(frame, t)
        cv2.imwrite(EMPTY_FILE, frame)
        debug.save_empty(frame)
        debug.log("          empty board picture updated")


def load_calibration():
    with open(CALIB_FILE) as f:
        d = json.load(f)
    return np.array(d["H"], dtype=np.float64), d["frame_size"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0")
    ap.add_argument("--max-width", type=int, default=1280)
    ap.add_argument("--capture-size", default="1920x1080")
    ap.add_argument("--game", default="501", help="501, 301, ... or cricket (can be changed on the scoreboard page)")
    ap.add_argument("--port", type=int, default=8000, help="port of the web scoreboard")
    ap.add_argument("--no-pc-sound", action="store_true", help="do not say 'Game on' through the pc's speakers")
    ap.add_argument("--no-server", action="store_true", help="do not start the web scoreboard")
    ap.add_argument("--players", type=int, default=1, help="number of players (1v1 = 2)")
    ap.add_argument("--names", default="", help="names separated by commas, e.g. Alice,Bob")
    ap.add_argument("--straight-out", action="store_true", help="no double needed to finish")
    ap.add_argument("--auto-empty", action="store_true",
                    help="use the first 1.5 s of the source as the empty board (for test videos)")
    ap.add_argument("--no-gui", action="store_true", help="print results only (testing)")
    ap.add_argument("--empty-at", type=float, default=None,
                    help="use the picture at this many seconds as the empty board (test videos)")
    ap.add_argument("--no-debug", action="store_true",
                    help="do not save pictures of every counted dart to the debug folder")
    ap.add_argument("--helper", default="auto",
                    help="python file with an optional helper detector (see README). Default: the first of "
                         "extra_detector_yolo.py / extra_detector_torchvision.py next to the program that "
                         "exists and works; 'off' to switch it off")
    args = ap.parse_args()

    if not os.path.exists(CALIB_FILE):
        print(f"{CALIB_FILE} not found. Run dartboard_calibrate.py first.")
        return 1
    H, size = load_calibration()
    cap_size = None if args.capture_size == "default" else \
        tuple(int(v) for v in args.capture_size.lower().split("x"))
    src = Source(args.source, args.max_width, cap_size, loop=False)
    if not src.opened():
        print("Could not open the video source.")
        return 1
    first = src.read()
    if first is None:
        print("No frames from the source.")
        return 1
    if not src.is_file:
        print(f"Camera: {int(src.cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x"
              f"{int(src.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}")
    if [first.shape[1], first.shape[0]] != size:
        print("The picture size differs from the calibration. Recalibrate with the same settings.")
        return 1

    names = [n.strip() for n in args.names.split(",") if n.strip()]
    count = max(args.players, len(names), 1)
    names += [f"Player {i + 1}" for i in range(len(names), count)]
    game = Game(args.game, not args.straight_out, names[:count])
    lock = threading.RLock()
    actions = []
    scorer_ref = {}
    debug = DebugSaver(None if args.no_debug else DEBUG_DIR)
    scorer = Scorer(H, first.shape, game, log=debug.log, snap=debug.snap)
    here = os.path.dirname(os.path.abspath(__file__))
    cands = ([] if args.helper.lower() == "off" else
             [os.path.join(here, n) for n in ("extra_detector_yolo.py", "extra_detector_torchvision.py")]
             if args.helper == "auto" else [args.helper])
    for path in cands:
        if not os.path.exists(path):
            continue
        try:
            scorer.helper = load_helper(path)
            debug.log(f"Helper detector on ({os.path.basename(path)})")
            break
        except Exception as e:
            debug.log(f"Helper {os.path.basename(path)} not used ({e})")
    status = {"still": False, "fps": 0.0}

    def get_state():
        with lock:
            d = game.to_dict(scorer.positions())
            d["status"] = {"ready": scorer.det.ref is not None, "still": status["still"],
                           "fps": round(status["fps"], 1), "clear": scorer.wait_clear}
            return d

    server, url = None, None
    if not args.no_server:
        try:
            server = ScoreServer(get_state, lambda a: actions.append(a), args.port)
            url = f"http://{local_ip()}:{args.port}"
            print(f"Scoreboard: open {url} on the TV or a phone (on this pc: http://localhost:{args.port})")
        except OSError as e:
            print(f"Could not start the scoreboard server ({e}). Is the port already in use? Try --port 8001")
    voice = PcVoice(not args.no_pc_sound)
    last_ev = game.event["id"]
    show_overlay = False
    if not args.no_gui:
        cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)

    idx = 0
    if args.empty_at is not None and src.is_file:
        src.cap.set(cv2.CAP_PROP_POS_MSEC, args.empty_at * 1000)
        scorer.set_empty(src.read())
        src.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    elif args.auto_empty:
        frames = [first]
        for _ in range(int(1.5 * src.fps)):
            f = src.read()
            idx += 1
            if f is not None:
                frames.append(f)
        scorer.set_empty(np.median(np.stack(frames[::3]), axis=0).astype(np.uint8))
    elif os.path.exists(EMPTY_FILE) and not src.is_file:
        img = cv2.imread(EMPTY_FILE)
        if img is not None and img.shape == first.shape:
            scorer.set_empty(img)
    elif src.is_file:
        src.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    t0, fps, last = time.time(), 0.0, time.time()
    while True:
        frame = src.read()
        if frame is None:
            break
        idx += 1
        now = time.time()
        t = idx / src.fps if src.is_file else now - t0
        fps = 0.9 * fps + 0.1 / max(1e-3, now - last) if fps else 1.0 / max(1e-3, now - last)
        last = now
        with lock:
            still = scorer.process(frame, t)
            while actions:
                handle_action(actions.pop(0), scorer, game, frame, t, debug)
            if game.event["id"] != last_ev:
                last_ev = game.event["id"]
                voice.say_event(game.event)
        status["still"], status["fps"] = still, fps
        if args.no_gui:
            continue
        show = frame.copy()
        draw_hud(show, scorer, still, show_overlay, H, None if src.is_file else fps, url)
        cv2.imshow(WIN, show)
        key = cv2.waitKey(int(1000 / src.fps) if src.is_file else 1) & 0xFF
        if key in (ord("q"), 27):
            break
        elif key == ord("b"):
            scorer.set_empty(frame, t)
            cv2.imwrite(EMPTY_FILE, frame)
            debug.save_empty(frame)
            print("Empty board saved.")
        elif key == ord("n"):
            with lock:
                scorer.new_turn()
        elif key == ord("m"):
            with lock:
                scorer.add_miss()
        elif key == ord("s"):
            debug.snap("manual", frame, t)
        elif key == ord("u"):
            with lock:
                scorer.undo()
        elif key == ord("r"):
            with lock:
                scorer.game.reset()
                scorer.reset_darts()
        elif key == ord("o"):
            show_overlay = not show_overlay

    if server:
        server.stop()
    if args.no_gui:
        print("Final scores:", dict(zip(game.names, game.scores)), "| darts in current turn:", game.turn)
    src.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
