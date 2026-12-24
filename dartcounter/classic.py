"""More classic pub games: Shanghai, Halve-It and Killer."""
import random

from .board import field, points_from_label
from .rules import Rules


class Rounds(Rules):
    """Games with a target per round, one turn each, and the highest score at the end."""
    targets = []
    START = 0

    def __init__(self, n, options=None, seed=None):
        self.points = [self.START] * n

    def _round(self, game, i):
        return min(len(game.history[i]), len(self.targets) - 1)

    def done(self, game):
        return len(game.turn) >= 3 and self.last_turn(game, len(self.targets))

    def hit_points(self, label, target):
        """What this dart scores in the round of `target`: a number, 'D' / 'T' (any double / treble) or 'Bull'."""
        n, m = field(label) or (0, 0)
        ok = m == 2 if target == "D" else m == 3 if target == "T" else n == (25 if target == "Bull" else int(target))
        return points_from_label(label) if ok else 0

    def play(self, game, i, labels):
        """(new score, points of every dart)"""
        pts = [self.hit_points(l, self.targets[self._round(game, i)]) for l in labels]
        return self.points[i] + sum(pts), pts

    def before_end(self, game):
        self.final = self.play(game, game.cur, game.labels)[1]

    def end_turn(self, game):
        i, labels, over = game.cur, game.labels, self.last_turn(game, len(self.targets))
        old = self.points[i]
        self.points[i], _ = self.play(game, i, labels)
        d = self.points[i] - old
        return {"darts": labels, "total": d, "bust": False, "text": f"{d:+d}"}, self.best()[0] if over else None

    def to_dict(self, game):
        cur, labels = game.cur, game.labels
        now, res = (self.points[cur], self.final) if game.finished else self.play(game, cur, labels)
        r = self._round(game, cur)
        return {"kind": self.kind, "results": res, "row": None if game.finished else r,
                "target": None if game.finished else self.targets[r],
                "rows": [{"target": t, "cells": [h[k]["total"] if k < len(h) else None for h in game.history]}
                         for k, t in enumerate(self.targets)],
                "players": [{"score": now if j == cur else p} for j, p in enumerate(self.points)]}


class Shanghai(Rounds):
    """Round 1 only the 1 counts, round 2 only the 2 ... A single, a double and a treble of the number in one turn
    is a Shanghai and wins at once."""
    kind = "shanghai"

    def __init__(self, n, options=None, seed=None):
        super().__init__(n)
        rounds = 20 if str((options or {}).get("rounds")) == "20" else 7
        self.targets = [str(k) for k in range(1, rounds + 1)]
        self.shanghai = None

    def _is_shanghai(self, game):
        t = int(self.targets[self._round(game, game.cur)])
        return {(t, 1), (t, 2), (t, 3)} <= {field(l) for l, _ in game.turn}

    def done(self, game):
        return self._is_shanghai(game) or super().done(game)

    def end_turn(self, game):
        i, won = game.cur, self._is_shanghai(game)
        entry, winner = super().end_turn(game)
        if won:
            self.shanghai = i
        return entry, i if won else winner

    def winners(self, game):
        return [self.shanghai] if self.shanghai is not None else self.best()

    def end_event(self, game):
        kind, text, names = super().end_event(game)
        return kind, text if self.shanghai is None else "SHANGHAI!", names


class HalveIt(Rounds):
    """A target per round. Hits add their points, but three darts without a hit halve your whole score."""
    kind = "halve"
    START = 40
    targets = ["15", "16", "D", "17", "18", "T", "19", "20", "Bull"]

    def play(self, game, i, labels):
        new, pts = super().play(game, i, labels)
        return (self.points[i] // 2 if len(labels) >= 3 and not any(pts) else new), pts

    def before_end(self, game):
        while len(game.turn) < 3:                   # pulled out early: the missing darts are misses
            game.turn.append(("Miss", 0))
        super().before_end(game)

    def event(self, entry, game):
        return ("bust", "HALVED!") if entry["total"] <= 0 else None


class Killer(Rules):
    """Everyone gets a number. Hit your own to become a killer, then hit the others' numbers to take their lives.
    A single takes one life, a double two, a treble three (or, with 'double', only doubles count, one life each)."""
    kind = "killer"

    def __init__(self, n, options=None, seed=None):
        o = options or {}
        self.only_doubles = o.get("hits") == "double"
        self.LIVES = 5 if str(o.get("lives")) == "5" else 3
        self.numbers = random.Random(seed).sample(range(1, 21), n)
        self.lives = [self.LIVES] * n
        self.killer = [False] * n

    @property
    def points(self):
        return self.lives

    def is_out(self, i):
        return self.lives[i] <= 0

    def play(self, i, labels):
        """(lives, is player i a killer, what every dart did)"""
        lives, killer, out = list(self.lives), self.killer[i], []
        for lab in labels:
            f, did = field(lab), None
            if f and f[0] in self.numbers and (f[1] == 2 or not self.only_doubles):
                j, k = self.numbers.index(f[0]), 1 if self.only_doubles else f[1]
                if j == i:
                    if not killer:
                        killer, did = True, {"what": "killer", "who": i}
                elif killer and lives[j] > 0:
                    k = min(k, lives[j])
                    lives[j] -= k
                    did = {"what": "hit", "who": j, "lives": k}
            out.append(did)
        return lives, killer, out

    def _now(self, game):
        return self.play(game.cur, game.labels)

    @staticmethod
    def _over(lives):
        return len(lives) > 1 and sum(l > 0 for l in lives) == 1

    def limit(self, game):
        return len(game.turn) if self.done(game) else 3

    def done(self, game):
        return self._over(self._now(game)[0])

    def before_end(self, game):
        self.final = self._now(game)[2]

    def end_turn(self, game):
        i, before = game.cur, sum(self.lives)
        self.lives, self.killer[i], _ = self._now(game)
        k = before - sum(self.lives)
        return ({"darts": game.labels, "total": k, "bust": False, "text": f"took {k}" if k else "no lives taken"},
                i if self._over(self.lives) else None)

    def winners(self, game):
        return [j for j, l in enumerate(self.lives) if l > 0]

    def end_event(self, game):
        return "win", "LAST ONE ALIVE!", game.names[game.winner]

    def event(self, entry, game):
        return ("big", f"{entry['total']} LIVES!") if entry["total"] >= 3 else None

    def to_dict(self, game):
        cur = game.cur
        lives, killer, res = (self.lives, self.killer[cur], self.final) if game.finished else self._now(game)
        return {"kind": self.kind, "results": res, "max": self.LIVES, "only_doubles": self.only_doubles,
                "players": [{"number": x, "lives": lives[j], "killer": killer if j == cur else self.killer[j]}
                            for j, x in enumerate(self.numbers)]}
