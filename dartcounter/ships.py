"""Battleships, a party game for two: both players hide ships under numbers of the board, then sink each other's.

  single   opens the number
  double   opens the number and the next one clockwise (the other side, if that one is open already)
  treble   opens the number and both neighbours
  bull     a stray shot at a random closed number (the inner bull: two of them)
An open number is water. A ship under it is sunk, and whoever sinks the whole fleet first wins.

A dart can be read wrong and show a ship that was never hit. When it is corrected, that ship secretly moves to a random
closed number (see corrected), so nobody gains from what they saw.

Everybody sees the same screens, so to_dict never tells where a ship is before it is found (or the game is over)."""
import copy
import random

from .board import NUMBERS, field
from .rules import Rules, option


class Battleships(Rules):
    kind = "ships"
    start_text = "HIDE YOUR SHIPS"        # shown instead of GAME ON, which comes when all ships are hidden

    def __init__(self, n, options=None, seed=None):
        self.rng = random.Random(seed)
        self.count = option(options, "ships", 3, 1, 5)
        self.ships = [None] * n            # the numbers each player's ships are under
        self.open = [[] for _ in range(n)]          # the opened numbers of each player's water, in order
        self.stray = [self.rng.sample(NUMBERS, 20) for _ in range(n)]      # where bulls go (fixed, so corrections repeat it)
        if n == 1:                         # alone: find the computer's ships
            self.ships[0] = self.rng.sample(NUMBERS, self.count)
        self.home, self.seen = None, set()      # see new_turn

    # -- hiding the ships
    @property
    def hiding(self):
        return any(s is None for s in self.ships)

    def place(self, i, spots):
        """Player i hides the ships under these numbers. They can be moved until everybody is ready."""
        if not self.hiding or not isinstance(i, int) or not 0 <= i < len(self.ships) or not isinstance(spots, (list, tuple)):
            return False
        if any(type(s) is not int or s not in NUMBERS for s in spots) or len(set(spots)) != len(spots) or len(spots) != self.count:
            return False
        self.ships[i] = list(spots)
        return True

    # -- the game
    def new_turn(self, i):
        self.home = None           # where all ships were before the first correction of this turn ...
        self.seen = set()          # ... and under which numbers one has been shown in it (see corrected)

    def limit(self, game):
        return 0 if self.hiding else 3

    def target(self, i):
        return (i + 1) % len(self.ships)

    def _aim(self, label, opened, stray):
        """The numbers this dart goes for, the one it hit first."""
        if not field(label):
            return []
        n, m = field(label)
        if n == 25:
            return [k for k in stray if k not in opened][:m]
        at = NUMBERS.index(n)
        left, right = NUMBERS[at - 1], NUMBERS[(at + 1) % 20]
        if m == 2:
            return [n, left if right in opened and left not in opened else right]
        return [n, left, right] if m == 3 else [n]

    def play(self, i, labels):
        """(the opened numbers after these darts, what every dart did)"""
        t = self.target(i)
        opened, out = list(self.open[t]), []
        for lab in labels:
            aim = self._aim(lab, opened, self.stray[t])
            new = [k for k in aim if k not in opened]
            opened += new
            out.append({"label": lab, "aim": aim, "opened": new, "sunk": [k for k in new if k in self.ships[t]]})
        return opened, out

    def corrected(self, game, before, was_over):
        """The darts of this turn were `before` until now. Ships that were seen by mistake move."""
        if self.hiding:
            return
        i, t = game.cur, self.target(game.cur)
        self.home = self.home or copy.deepcopy(self.ships)
        fleet, home = self.ships[t], self.home[t]
        self.seen.update(n for d in self.play(i, before)[1] for n in d["sunk"])
        opened = self.play(i, game.labels)[0]
        for s, n in enumerate(home):       # (a dart does hit it, maybe after all: a wrong tap, put right)
            if n in opened:
                fleet[s] = n
        for s, n in enumerate(fleet):
            if n in self.seen and n not in opened:
                self._move(t, s, opened)
        if was_over and i != t:            # the end of the game had shown the winner's other ships too
            self.ships[i] = list(self.home[i])
            if not self._all_sunk(t, opened):
                for s, n in enumerate(self.ships[i]):
                    if n not in self.open[i]:
                        self._move(i, s, self.open[i])

    def _move(self, j, s, opened):
        """Ship s of player j goes to any closed number that has no ship (it may be the same one: nobody can know)."""
        others = {n for fleet in (self.ships[j], self.home[j]) for k, n in enumerate(fleet) if k != s}
        self.ships[j][s] = self.rng.choice([n for n in NUMBERS if n not in opened and n not in others])

    def _all_sunk(self, t, opened):
        return not self.hiding and all(k in opened for k in self.ships[t])

    def done(self, game):
        return self._all_sunk(self.target(game.cur), self.play(game.cur, game.labels)[0])

    def before_end(self, game):
        self.final = self.play(game.cur, game.labels)[1]

    def end_turn(self, game):
        i, labels = game.cur, game.labels
        t = self.target(i)
        self.open[t], darts = self.play(i, labels)
        sunk = sum(len(d["sunk"]) for d in darts)
        return ({"darts": labels, "total": sunk, "bust": False, "text": f"{sunk} sunk" if sunk else "no ship"},
                i if self._all_sunk(t, self.open[t]) else None)

    def winners(self, game):
        return [game.winner]

    def end_event(self, game):
        return "win", "FLEET SUNK!", f"{game.names[game.winner]} wins"

    def score(self, i):
        """Ships this player has sunk."""
        t = self.target(i)
        return sum(k in self.open[t] for k in self.ships[t] or [])

    def event(self, entry, game):
        return ("big", f"{entry['total']} SHIPS SUNK!") if entry["total"] > 1 else None

    def to_dict(self, game):
        i, n = game.cur, len(self.ships)
        opened, darts = list(self.open), self.final
        if not game.finished and not self.hiding:
            opened[self.target(i)], darts = self.play(i, game.labels)
        seas = []
        for j in range(n):
            found = [k for k in opened[j] if k in (self.ships[j] or [])]
            seas.append({"ready": self.ships[j] is not None, "open": opened[j], "sunk": found, "left": self.count - len(found),
                         "rest": [k for k in self.ships[j] if k not in found] if game.finished else []})
        return {"kind": self.kind, "count": self.count, "hiding": self.hiding, "target": self.target(i),
                "darts": [] if self.hiding else darts, "seas": seas}
