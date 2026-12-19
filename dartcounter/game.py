"""The game: X01 and Cricket, turns, checkouts, undo."""
import copy, functools, itertools, time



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
        start = 0 if mode == "cricket" else int(mode)     # (checked before anything is changed)
        if mode != "cricket" and start < 2:
            raise ValueError(f"unknown game: {mode}")
        self.cricket, self.start = mode == "cricket", start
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
                entry.update(bust=True, text="NO SCORE", total=0)
                self._event("bust", "NO SCORE")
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
        darts = 3 * len(h)       # 3-dart average; only the winning turn can really be shorter than 3 darts
        if self.finished and self.winner == i:
            darts -= 3 - len(h[-1]["darts"])
        return round(3 * sum(e["total"] for e in h) / darts, 1)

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


