"""Random Target (1 to 4 players): every round picks something to hit. And 9-dart high score, a training game.
Both count points per round like the games in classic.py."""
import random

from .board import NUMBERS, field, points_from_label
from .classic import Rounds
from .rules import rounds_of


def color_of(label):
    """The colour of a field: 'black', 'red' or 'green', or 'white', which counts for nothing. None for a miss."""
    f = field(label)
    if f is None:
        return None
    n, m = f
    if n == 25:
        return "red" if m == 2 else "green"
    dark = NUMBERS.index(n) % 2 == 0           # the 20 is black, with a red double and treble
    return ("black" if dark else "white") if m == 1 else ("red" if dark else "green")


class RandomTarget(Rounds):
    """Targets: a number, any double ('D'), any treble ('T'), a bull (either one), or the three colours ('Colors')."""
    kind = "target"
    NUMBER, DOUBLE, TREBLE, BULL, COLOR, ALL3, PERFECT = 10, 30, 50, 50, 20, 40, 50
    WEIGHTS = {"number": 8, "D": 3, "T": 3, "Bull": 2.5, "Colors": 3.5}

    def __init__(self, n, options=None, seed=None):
        super().__init__(n)
        self.rng = random.Random(seed)
        self.rounds = rounds_of(options)
        self.targets, old = [], set()
        while len(self.targets) < self.rounds:
            t = self.rng.choices(list(self.WEIGHTS), list(self.WEIGHTS.values()))[0]
            if t == "number":
                t = str(self.rng.choice([k for k in range(1, 21) if str(k) not in old]))
                old.add(t)
                if len(old) > 12:
                    old = {t}
            elif t in self.targets[-2:]:       # not the same thing again right away
                continue
            self.targets.append(t)

    def play(self, game, i, labels):
        t, pts, seen = self.targets[self._round(game, i)], [], set()
        for lab in labels:
            f, p = field(lab), 0
            if t == "Colors":
                c = color_of(lab)
                if c in ("green", "black", "red") and c not in seen:
                    seen.add(c)
                    p = self.COLOR + (self.ALL3 if len(seen) == 3 else 0)
            elif f:
                n, m = f
                if t == "D":
                    p = self.DOUBLE * (m == 2)
                elif t == "T":
                    p = self.TREBLE * (m == 3)
                elif t == "Bull":
                    p = self.BULL * (n == 25)
                elif n == int(t):
                    p = self.NUMBER * m
            pts.append(p)
        if t != "Colors" and len(pts) == 3 and all(pts):
            pts[2] += self.PERFECT
        return self.points[i] + sum(pts), pts

    def _what(self, t):
        return {"D": ("Any double", f"{self.DOUBLE} points for every double"),
                "T": ("Any treble", f"{self.TREBLE} points for every treble"),
                "Bull": ("Bull", f"{self.BULL} points, the outer and the inner bull both count"),
                "Colors": ("Green, black, red", f"{self.COLOR} points for each colour, {self.ALL3} extra for all three")}.get(
                    t, (t, f"Single {self.NUMBER}, double {2 * self.NUMBER}, treble {3 * self.NUMBER} points"))

    def event(self, entry, game):
        t = self.targets[self._round(game, game.cur)]
        if t == "Colors":
            return ("big", "ALL THREE COLOURS!") if entry["total"] == 3 * self.COLOR + self.ALL3 else None
        # (three hits: the points of one dart times three, and the bonus)
        return ("big", "3 OUT OF 3!") if len(self.final) == 3 and all(self.final) else None

    def to_dict(self, game):
        d = super().to_dict(game)
        over = game.finished
        t = self.targets[-1] if over else d["target"]
        labels = [l for l, _ in game.final_turn] if over else game.labels
        name, text = self._what(t)
        # (the targets of later rounds stay a secret)
        return {"kind": self.kind, "round": min(self.rounds, len(game.history[game.cur]) + (0 if over else 1)), "rounds": self.rounds,
                "target": t, "name": name, "text": text, "darts": d["results"], "total": sum(d["results"]),
                "colors": [c for c in ("green", "black", "red") if c in {color_of(l) for l in labels}] if t == "Colors" else None,
                # (alone there is nobody to win against)
                "end_text": f"{self.points[0]} points in {self.rounds} rounds" if over and len(d["players"]) == 1 else None,
                "players": [{"pts": p["score"], "last": game.history[j][-1]["total"] if game.history[j] else None}
                            for j, p in enumerate(d["players"])]}


class NineDarts(Rounds):
    """9 darts, as many points as you can."""
    kind = "nine"
    targets = ["1", "2", "3"]                  # (three turns; every field counts)

    def hit_points(self, label, target):
        return points_from_label(label)

    def event(self, entry, game):
        t = entry["total"]
        return ("180", "ONE HUNDRED AND EIGHTY!") if t == 180 else ("ton", f"{t}!") if t >= 100 else None

    def to_dict(self, game):
        d = super().to_dict(game)
        now = 0 if game.finished else len(game.turn)
        return {"kind": self.kind, "results": d["results"],
                "end_text": f"{self.points[0]} points with 9 darts" if game.finished and len(d["players"]) == 1 else None,
                "players": [{"score": p["score"], "thrown": 3 * len(game.history[j]) + (now if j == game.cur else 0)}
                            for j, p in enumerate(d["players"])]}
