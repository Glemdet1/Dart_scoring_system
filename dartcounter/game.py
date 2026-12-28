"""The game: X01 and Cricket, turns, who starts, corrections and undo."""
import copy
import itertools
import math
import random
import time

from .board import DRAWN, FIELDS, NUMBERS, R_BULL_IN, R_BULL_OUT, board_point, field, points_from_label, score_from_board
from .bot import LEVELS, Bot, level_average
from .checkouts import checkouts
from .leaderboard import key_of
from .modes import MODES
from .rules import option
from .tournament import Tournament

CRICKET = [20, 19, 18, 17, 16, 15, 25]
MAX_LEGS = 20
_EVENT_IDS = itertools.count(1)


def spot_for(label, pos):
    """Where a dart is drawn on the scoreboard (board mm, y down): where the camera saw it, unless that spot
    does not score `label` (the dart was corrected or added by hand). Then it goes in the middle of the
    field that was chosen. A miss with no spot off the board gets no dot."""
    if pos is not None and score_from_board(*pos, DRAWN)[0] == label:
        return pos
    if label not in FIELDS:
        return None
    n, mult = FIELDS[label]
    if n == 25:
        return (0.0, 0.0) if mult == 2 else board_point(0, (R_BULL_IN + R_BULL_OUT) / 2)
    if mult == 3:
        r = (DRAWN[0] + DRAWN[1]) / 2
    elif mult == 2:
        r = (DRAWN[2] + DRAWN[3]) / 2
    else:      # the single field: the inner or outer part, whichever the camera's spot was nearer to
        r = 57.45 if pos is not None and math.hypot(*pos) < 103 else 134.5
    return board_point(NUMBERS.index(n) * 18, r)


class Game:
    """501 / 301 (any start score, with or without double out), Cricket, or one of the games in modes.py
    (self.special), for 1 to 4 players. A dart is (label, points): ("T20", 60)."""
    leaderboards = None      # leaderboard.Leaderboards, set by the app

    def __init__(self, mode="501", double_out=True, names=("Player 1",), options=None):
        self.started = False     # becomes True when a game is chosen on the scoreboard page or darts are thrown
        self.starter = 0
        self.configure(mode, double_out, names, options)

    def configure(self, mode, double_out, names, options=None):
        """Start another game. (Everything is checked before anything is changed.)"""
        mode = str(mode).lower()
        start = 0 if mode == "cricket" or mode in MODES else int(mode)
        if mode != "cricket" and mode not in MODES and start < 2:
            raise ValueError(f"unknown game: {mode}")
        self.names = [str(n).strip()[:14] or f"Player {i + 1}" for i, n in enumerate(list(names)[:4])] or ["Player 1"]
        self.tour, self.hold = None, False      # the tournament this match belongs to. hold: its table is on the screen, nobody throws
        self.mode, self.cricket, self.start = mode, mode == "cricket", start
        self.double_out = bool(double_out)
        self.options = options if isinstance(options, dict) else {}      # settings of a game in modes.py, of the bot, and the legs
        self.to_win = option(self.options, "legs", 1, 1, MAX_LEGS) if start else 1        # a match: first to this many legs
        level = option(self.options, "bot", 0, 0, LEVELS) if start else 0
        self.bot = None            # the bot plays along as the last player (only in 301, 501 ...)
        if level:
            self.names = self.names[:3] + [f"Bot level {level}"]
            self.bot = Bot(len(self.names) - 1, level, option(self.options, "follow", 1, 0, 1) == 1)
        self.reset()

    def tournament(self, mode, double_out, names, options=None):
        """Start a tournament. The first match begins when start_match() is called."""
        options = dict(options) if isinstance(options, dict) else {}
        options["bot"] = 0
        if int(mode) < 2:
            raise ValueError(f"no tournament of {mode}")
        names = [str(n).strip()[:14] or f"Player {i + 1}" for i, n in enumerate(names)]
        self._tour_match(Tournament(names, options.get("format")), mode, double_out, options)

    def _tour_match(self, tour, mode, double_out, options):
        self.configure(mode, double_out, [tour.names[p] for p in tour.players], options)
        self.tour, self.hold, self.started = tour, True, True

    def next_match(self):
        """The match is over: its result goes into the table. The next one waits for start_match()."""
        self.tour.result(self.legs, [self.thrown(0), self.thrown(1)])
        if self.tour.winner is None:
            whole = self.match_id
            self._tour_match(self.tour, self.mode, self.double_out, self.options)
            self.match_id = whole           # (one id for the whole tournament: an open menu is not closed)
        else:
            self.hold = True
            self._event("win", "CHAMPION!", self.tour.names[self.tour.winner])

    @property
    def goes_on(self):
        """The leg is over, and something comes after it by itself: the next leg, or the table of the tournament."""
        return self.leg_over or self.finished and self.tour is not None and not self.hold

    def reset(self, rematch=False):
        """A new match. (Most games are just one leg.)"""
        n = len(self.names)
        self.first = (self.first + 1) % n if rematch else 0      # who starts the first leg: the players take turns in a rematch too
        self.legs = [0] * n                 # legs won
        self.earlier = [(0, 0)] * n          # points and darts of everybody in the legs before this one
        self.match_id = f"{time.time():.3f}-{next(_EVENT_IDS)}"
        self._new_leg(self.first)

    def next_leg(self):
        """The leg is over but not the match: the next one. The players take turns to start."""
        self.earlier = [self.thrown(i) for i in range(len(self.names))]
        self._new_leg((self.starter + 1) % len(self.names))
        self._event("start", f"LEG {sum(self.legs) + 1}", f"{self.name} starts")

    @property
    def leg_over(self):
        """Has somebody won this leg, with more legs to come? (`finished` alone can also be the end of the match.)"""
        return self.finished and self.start > 0 and max(self.legs) < self.to_win

    def _new_leg(self, starter):
        n = len(self.names)
        self.starter = starter
        self.scores = [0 if self.cricket else self.start] * n
        self.marks = [{c: 0 for c in CRICKET} for _ in range(n)]
        self.history = [[] for _ in range(n)]
        self.cur = self.starter
        self.game_id = f"{time.time():.3f}-{next(_EVENT_IDS)}"
        self.special = MODES[self.mode](n, self.options) if self.mode in MODES else None
        if self.special:
            self.special.new_turn(self.cur)
            self.scores = [self.special.score(i) for i in range(n)]
        self.turn = []
        self.clock = {"used": [0.0] * n, "since": None, "darts": []}      # see time_used
        self.final_turn = []      # the darts of the winning turn, kept on screen
        self.message = ""
        self.finished = False
        self.winner = None
        self._before_win = None   # everything as it was before the last turn, to take a win back
        self._won_by_dart = False      # the last dart ended the game (not: its darts were pulled out)
        self.bull = None          # while throwing for the bull: {"who": players still throwing, "round": 1, 2 ...}
        self.event = {"id": next(_EVENT_IDS)}
        if self.bot:
            self.bot.reset()

    # -- who starts
    def begin_bull(self):
        """Throw for the bull: every player throws one dart (in player order, the darts stay in the board);
        the dart closest to the middle starts the first leg. Two inner bulls (or all misses) throw again."""
        if len(self.names) < 2:
            return self._start_leg(0)
        self.bull = {"who": list(range(len(self.names))), "round": 1}
        self.cur = 0
        self.turn = []
        self._event("start", "THROW FOR THE BULL", "Closest to the middle starts")

    def coin_flip(self):
        """Flip a coin (with 3-4 players: draw lots) for who starts."""
        i = random.randrange(len(self.names))
        self._start_leg(i, announce=False)
        self.event = {"id": next(_EVENT_IDS), "kind": "coin", "text": f"{self.names[i]} starts",
                      "who": self.names[i], "winner": i}

    def _start_leg(self, i, announce=True):
        self.bull = None
        if self.bot:
            self.bot.reset()
        self.starter = self.cur = i
        if not any(self.legs):
            self.first = i
        self.turn = []
        if self.special:
            self.special.new_turn(i)
        if announce:
            self.start_event(f"{self.names[i]} starts")

    def start_event(self, who=""):
        """GAME ON, or what the players must do first (Battleships: hide the ships)."""
        self._event("start", self.special.start_text if self.special and self.special.hiding else "GAME ON", who)

    def hide_ships(self, i, spots):
        """Battleships: player i hides the ships. The game starts when everybody is ready. True if they were hidden."""
        if self.bull or not hasattr(self.special, "place") or not self.special.place(i, spots):
            return False
        if not self.special.hiding:
            self.start_event(f"{self.name} starts")
        return True

    def choose_starter(self, i):
        """The players decide who starts (e.g. the camera judged a close bull-off wrong). Only before the
        first turn of the game."""
        if not 0 <= i < len(self.names) or self.finished or any(self.history):
            return False
        if self.turn and not self.bull:
            return False
        self._start_leg(i)
        return True

    def bull_throws(self, positions=None):
        """The bull-off darts so far: [{"player", "label", "dist" (mm from the middle, None if unknown)}]."""
        out = []
        for k, (lab, _) in enumerate(self.turn):
            pos = spot_for(lab, positions[k] if positions and k < len(positions) else None)
            dist = math.hypot(*pos) if pos is not None else None
            out.append({"player": self.bull["who"][k], "label": lab,
                        "dist": None if dist is None else round(dist, 1)})
        return out

    def bull_result(self, positions=None):
        """Once everyone in this round has thrown: {"starter": i} or {"again": [players who throw again]}."""
        if not self.bull or len(self.turn) < len(self.bull["who"]):
            return None
        throws = [t for t in self.bull_throws(positions) if t["label"] != "Miss"]
        if not throws:
            return {"again": list(self.bull["who"])}
        inner = [t["player"] for t in throws if t["label"] == "Bull 50"]
        if len(inner) >= 2:
            return {"again": inner}
        best = min(throws, key=lambda t: 1e9 if t["dist"] is None else t["dist"])
        tied = [t["player"] for t in throws if t["dist"] == best["dist"]]
        return {"starter": best["player"]} if len(tied) == 1 else {"again": tied}

    @property
    def turn_limit(self):
        """How many darts this turn has: 3, or one per player while throwing for the bull."""
        return 0 if self.hold else len(self.bull["who"]) if self.bull else self.special.limit(self) if self.special else 3

    # -- the turn in progress
    @property
    def name(self):
        return self.names[self.cur]

    @property
    def bot_up(self):
        """Is it the bot's turn (or was the last turn of the game its turn)? Then the camera has nothing to count."""
        return self.bot is not None and self.cur == self.bot.player

    def bot_dart(self, k):
        """Is dart k of this turn the bot's? (While throwing for the bull the others' darts are in the same turn.)"""
        if self.bot and self.bull and k < len(self.bull["who"]):
            return self.bull["who"][k] == self.bot.player
        return self.bot_up

    @property
    def labels(self):
        """The darts of this turn: ["T20", "5"]."""
        return [l for l, _ in self.turn]

    def add_dart(self, label, pts):
        if len(self.turn) < self.turn_limit and not self.finished:
            self.turn.append((label, pts))
            self._dart_time()
            self.started = True
            self._bull_cur()
            self._check_win()

    # -- how long each player has thrown
    def _dart_time(self):
        now = time.time()
        if not self.bull:
            self.clock["darts"].append(now)
            if self.clock["since"] is None:
                self.clock["since"] = now

    def time_used(self, i):
        """Seconds player i has used: from the end of the turn before theirs (the game starts with the first dart) until
        they have pulled out their darts, or have thrown the last dart of the game."""
        c = self.clock
        live = i == self.cur and not self.finished and c["since"] is not None
        return c["used"][i] + (max(0, time.time() - c["since"]) if live else 0)

    def _stop_clock(self, i):
        c, now = self.clock, time.time()
        end = c["darts"][-1] if self.finished and c["darts"] else now
        c["used"][i] += max(0, end - (now if c["since"] is None else c["since"]))
        c["since"], c["darts"] = now, []

    def _bull_cur(self):
        if self.bull:
            who = self.bull["who"]
            self.cur = who[min(len(self.turn), len(who) - 1)]

    def set_dart(self, k, label):
        """Correct dart k of this turn by hand (or add it, if k is the next free place)."""
        if self.hold or label != "Miss" and label not in FIELDS:
            return False
        over, by_dart = self.finished, self._won_by_dart
        if not 0 <= k <= len(self.final_turn if over else self.turn):
            return False
        self._reopen()
        before = self.labels
        pts = points_from_label(label)
        if k < len(self.turn):
            self.turn[k] = (label, pts)
        elif k < self.turn_limit:
            self.turn.append((label, pts))
            self._dart_time()
        else:
            self._check_win()          # nothing was corrected, so a win stays a win
            return False
        self.started = True
        self._bull_cur()
        self._corrected(before, over)
        self._check_win()
        if over and not by_dart and not self.finished:
            self.end_turn()            # (this turn was over already)
        return True

    def undo(self):
        """Take the last dart back."""
        if self.hold:
            return
        over = self.finished
        self._reopen()
        if self.turn:
            before = self.labels
            self.turn.pop()
            del self.clock["darts"][len(self.turn):]
            if not self.turn and not any(self.history):
                self.clock["since"] = None       # (the game has not started after all)
            self._bull_cur()
            self._corrected(before, over)
            self._check_win()

    def _corrected(self, before, over):
        """Tell the special game that a dart was corrected (Battleships: what was seen by mistake must not help)."""
        if self.special and not self.bull:
            self.special.corrected(self, before, over)

    def _save(self):
        keys = ("scores", "marks", "history", "cur", "turn", "final_turn", "message", "finished", "winner", "event", "special", "clock", "legs")
        return copy.deepcopy({k: getattr(self, k) for k in keys})

    def _restore(self, saved):
        for k, v in saved.items():
            setattr(self, k, v)

    def _reopen(self):
        """The last turn of a finished game was a misreading: take the win back so the darts can be corrected."""
        if self.finished:
            self._restore(self._before_win)
            self._before_win = None
            self.event = {"id": next(_EVENT_IDS)}      # (the shout before the win is not shown again)
            if self.leaderboards:
                self.leaderboards.take_back(self.game_id)

    def _check_win(self):
        """Declare the winner the moment the winning dart is in (no need to remove the darts)."""
        if self.finished or not self.turn or self.bull:
            return
        if self.special:
            if not self.special.done(self):
                return
        elif self.cricket:
            if not self._cricket_won(self.cur, *self._cricket_apply(self.cur, self.turn)[:2]):
                return
        else:
            new, bust = self.live()
            if new != 0 or bust:
                return
        self.end_turn()
        self._won_by_dart = True

    def turn_total(self):
        return sum(p for _, p in self.turn)

    def _cricket_apply(self, i, darts):
        """Player i's marks, points and how many marks these darts are worth (the ones that score points count too)."""
        marks, pts, gained = dict(self.marks[i]), self.scores[i], 0
        others = [j for j in range(len(self.names)) if j != i]
        for lab, _ in darts:
            n, mult = field(lab) or (0, 0)
            for _ in range(mult if n in CRICKET else 0):
                if marks[n] < 3:
                    marks[n] += 1
                elif not others or any(self.marks[j][n] < 3 for j in others):
                    pts += n          # bull counts 25
                else:
                    continue          # (closed by everybody)
                gained += 1
        return marks, pts, gained

    def _cricket_won(self, i, marks, pts):
        others = [p for j, p in enumerate(self.scores) if j != i]
        return all(v == 3 for v in marks.values()) and pts >= max(others, default=0)

    def live(self):
        """State of the current player once the darts so far are counted: (score, bust)."""
        if self.cricket:
            return self._cricket_apply(self.cur, self.turn)[1], False
        if self.special:
            return self.scores[self.cur], False
        new = self.scores[self.cur] - self.turn_total()
        bust = new < 0 or (self.double_out and new == 1)
        if new == 0 and self.double_out and self.turn and (field(self.turn[-1][0]) or (0, 0))[1] != 2:
            bust = True
        return new, bust

    def _event(self, kind, text, who=None):
        self.event = {"id": next(_EVENT_IDS), "kind": kind, "text": text, "who": self.name if who is None else who}

    def end_turn(self, positions=None):
        if not self.turn:
            return
        if self.bull:
            return self._end_bull(positions)
        before = self._save()
        i, total = self.cur, self.turn_total()
        entry = {"darts": self.labels, "total": total, "bust": False, "text": str(total)}
        if self.special:
            self.special.before_end(self)
            entry, winner = self.special.end_turn(self)
            self.scores = [self.special.score(j) for j in range(len(self.names))]
            if winner is not None:
                self.finished, self.winner = True, winner
            shout = self.special.end_event(self) if self.finished else self.special.event(entry, self)
            if shout:
                self._event(*shout)
        elif self.cricket:
            self.marks[i], self.scores[i], gained = self._cricket_apply(i, self.turn)
            entry.update(total=gained, text=f"{gained} marks")
            if self._cricket_won(i, self.marks[i], self.scores[i]):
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
                    self.legs[i] += 1
                    what = " wins the leg" if self.leg_over else " wins the match" if self.to_win > 1 or self.tour else ""
                    self._event("lose" if self.bot_up else "win", "GAME SHOT!", self.name + what)
                elif total == 180:
                    self._event("180", "ONE HUNDRED AND EIGHTY!")
                elif total >= 100:
                    self._event("ton", f"{total}!")
        self.history[i].append(entry)
        self.message = f"{self.names[i]}: {entry['text']}" + ("  - GAME SHOT!" if self.finished else "")
        if self.finished:
            self.final_turn, self._before_win, self._won_by_dart = self.turn, before, False
        self._stop_clock(i)
        if self.finished and self.leaderboards:
            self.leaderboards.put(self)
        self.turn = []
        if not self.finished:
            if self.bot:
                self.bot.reset()
            self.cur = (self.cur + 1) % len(self.names)
            if self.special:
                while self.special.is_out(self.cur):
                    self.cur = (self.cur + 1) % len(self.names)
                self.special.new_turn(self.cur)

    def winners(self):
        """The winner, or everyone with the top score in the games that count points for a number of rounds."""
        return self.special.winners(self) if self.special else [self.winner]

    def _end_bull(self, positions):
        """The bull-off darts are pulled out: the closest player starts, or the tied players throw again.
        A player who did not throw counts as a miss."""
        while len(self.turn) < len(self.bull["who"]):
            self.turn.append(("Miss", 0))
        res = self.bull_result(positions)
        if "starter" in res:
            self.message = f"{self.names[res['starter']]} won the bull-off and starts"
            self._start_leg(res["starter"])
            return
        again = res["again"]
        self.bull = {"who": again, "round": self.bull["round"] + 1}
        self.turn = []
        if self.bot:
            self.bot.reset()
        self.cur = again[0]
        self.message = "Bull-off: " + " and ".join(self.names[i] for i in again) + " throw again"
        self._event("start", "THROW AGAIN", " and ".join(self.names[i] for i in again))

    def average(self, i):
        h = self.history[i]
        if not h or self.special:
            return None
        if self.cricket:
            return round(sum(e["total"] for e in h) / len(h), 2)   # marks per round
        points, darts = self.thrown(i, match=False)
        return round(3 * points / darts, 1)

    def thrown(self, i, match=True):
        """Points and darts of player i in the finished turns of this match (or only of this leg)."""
        h = self.history[i]
        points, darts = self.earlier[i] if match else (0, 0)
        darts += 3 * len(h)      # (only the winning turn can really be shorter than 3 darts)
        if self.finished and self.winner == i:
            darts -= 3 - len(h[-1]["darts"])
        return points + sum(e["total"] for e in h), darts

    def _match_average(self, i):
        points, darts = self.thrown(i) if self.start else (0, 0)
        return round(3 * points / darts, 1) if darts else self.average(i)

    def _finish(self, score, darts):
        """How to finish this score, the best way first."""
        return [] if self.cricket or self.special or self.finished or self.bull else checkouts(score, darts, self.double_out)

    def to_dict(self, positions=None):
        """Everything the scoreboard shows. positions: where the darts of this turn are (see spot_for)."""
        n, over = len(self.names), len(self.turn) >= self.turn_limit
        score, bust = (self.scores[self.cur], False) if self.bull else self.live()
        players = []
        for i in range(n):
            now = i == self.cur and not self.finished and not (self.bull and over)     # (all have thrown for the bull: nobody)
            count = now and not bust and not self.bull             # the darts of this turn count already
            marks = self._cricket_apply(i, self.turn)[0] if self.cricket and count else self.marks[i]
            left = 3 - len(self.turn) if now else 3
            ways = self._finish(score if now else self.scores[i], left) if not (now and bust) else []
            players.append({
                "name": self.names[i],
                "score": score if count else self.scores[i],
                "committed": self.scores[i],
                "marks": [marks[c] for c in CRICKET],
                "avg": self._match_average(i),
                "last": self.history[i][-1] if self.history[i] else None,
                "turns": len(self.history[i]),
                "time": round(self.clock["used"][i]),
                "active": now,
                "finish": ways[0] if ways else [],
                "bot": {"level": self.bot.level, "avg": round(self.bot.average(self)), "top": level_average(self.bot.level)}
                if self.bot and i == self.bot.player else None,
            })
        turn = []
        shown = self.turn or (self.final_turn if self.finished else [])
        for k, (lab, pts) in enumerate(shown):
            pos = spot_for(lab, positions[k] if positions and k < len(positions) else None)
            turn.append({"label": lab, "pts": pts, "x": pos[0] if pos else None, "y": pos[1] if pos else None})
        # how to finish: this player, or the next one once all darts are thrown
        who, ways = self.name, self._finish(score, 3 - len(self.turn)) if not bust else []
        if len(self.turn) >= 3 and not bust:
            i = (self.cur + 1) % n
            who, ways = self.names[i], self._finish(self.scores[i] if n > 1 else score, 3)
        won = self.winners() if self.finished else []
        return {
            "mode": self.mode, "match_id": self.match_id, "tour": dict(self.tour.to_dict(), hold=self.hold) if self.tour else None,
            "game_id": self.game_id, "cricket": CRICKET, "double_out": self.double_out,
            "legs": None if self.to_win == 1 else {
                "to": self.to_win, "won": self.legs, "number": sum(self.legs) + (not self.finished), "more": self.leg_over},
            "special": self.special.to_dict(self) if self.special and not self.bull else None,
            "started": self.started, "finished": self.finished, "winner": self.winner,
            "winners": won, "winner_name": " and ".join(self.names[j] for j in won) if self.finished else None,
            "leaderboard": self.leaderboards.view(key_of(self)) if self.finished and self.leaderboards else None,
            "cur": self.cur, "players": players, "bot_up": self.bot_up and not self.finished,
            "turn": turn, "turn_total": sum(p for _, p in shown), "bust": bust, "complete": over and self.turn_limit > 0,
            "checkout": {"who": who, "ways": ways}, "event": self.event,
            "bull": None if not self.bull else {
                "who": self.bull["who"], "round": self.bull["round"],
                "throws": self.bull_throws(positions), "result": self.bull_result(positions)},
        }
