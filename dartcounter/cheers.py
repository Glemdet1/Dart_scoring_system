"""Cheers, a drinking game for 2 to 4 players: beat the score of the player before you, or drink the glass.

There is one glass. Whoever beats the score adds a sip to it and sets the next score to beat; whoever does not drinks it,
and it starts again at one sip. Before every turn the game picks whether the score has to be higher or lower. Doubles, trebles and bulls hand out sips, and a dart off the board costs one.

The sips that a double or treble hands out go to whoever has had the fewest, so nobody has to choose and nobody gets it all.
The one with the fewest sips at the end wins."""
import random

from .board import field, points_from_label
from .rules import Rules, rounds_of


class Cheers(Rules):
    kind = "cheers"
    FIRST, MISS = 26, 25     # the first score to beat; what a miss counts when the score has to be lower
    GIVE = {2: 1, 3: 2}      # a double hands out 1 sip, a treble 2
    FULL = 5                 # sips that fit into the glass
    LOWER = (20, 60)         # "lower" only comes up for these scores: below it is hopeless, above it cannot go wrong

    def __init__(self, n, options=None, seed=None):
        self.rng = random.Random(seed)
        self.rounds = rounds_of(options)
        self.sips = [0] * n
        self.target, self.way, self.glass = self.FIRST, "higher", 1
        self.last = None                   # how the last turn ended, for the message

    @property
    def points(self):
        return self.sips

    def _next_way(self, total):
        """Higher or lower than this score?"""
        return "lower" if self.LOWER[0] <= total <= self.LOWER[1] and self.rng.random() < .5 else "higher"

    def play(self, i, labels, over=False):
        """What these darts do. over: the turn is finished, so darts that were not thrown count as misses."""
        low, n = self.way == "lower", len(self.sips)
        sips, darts, total = list(self.sips), [], 0
        for lab in labels:
            f, to, k = field(lab), [], 0
            pts = points_from_label(lab) if f else self.MISS if low else 0
            if f is None:
                to, k = [i], 1
            elif f[0] == 25:                                       # a bull: everybody else drinks
                to, k = [j for j in range(n) if j != i], f[1]
            elif f[1] > 1 and n > 1:                               # to the one with the fewest, the next in line first
                to, k = [min(((i + d) % n for d in range(1, n)), key=lambda j: sips[j])], self.GIVE[f[1]]
            for j in to:
                sips[j] += k
            total += pts
            darts.append({"pts": pts, "to": to, "sips": k if to else 0})
        done = over or len(labels) >= 3
        if low:
            shown = total + (self.MISS * (3 - len(labels)) if over else 0)
            state = "drink" if shown >= self.target else "safe" if done else "open"
        else:
            shown = total
            state = "safe" if shown > self.target else "drink" if done else "open"
        if state == "drink":
            sips[i] += self.glass
        return {"darts": darts, "total": shown, "state": state, "sips": sips}

    def done(self, game):
        return len(game.turn) >= 3 and self.last_turn(game, self.rounds)

    def before_end(self, game):
        self.final = dict(self.play(game.cur, game.labels, True), target=self.target, way=self.way, glass=self.glass)

    def end_turn(self, game):
        i, over = game.cur, self.last_turn(game, self.rounds)
        r = self.play(i, game.labels, True)
        drink = r["state"] == "drink"
        self.last = {"who": i, "drink": drink, "glass": self.glass}
        self.sips = r["sips"]
        self.glass = 1 if drink else min(self.FULL, self.glass + 1)
        self.way = self._next_way(r["total"])
        self.target = r["total"]
        return ({"darts": game.labels, "total": r["total"], "bust": False, "text": str(r["total"])}, self.best()[0] if over else None)

    def best(self):
        """Whoever has drunk the least wins."""
        return [j for j, s in enumerate(self.sips) if s == min(self.sips)]

    def event(self, entry, game):
        a = self.last
        return ("big", f"Cheers, {game.names[a['who']]}!") if a["drink"] else None     # (how many was on the screen already)

    def end_event(self, game):
        kind, text, names = super().end_event(game)
        s = min(self.sips)
        return kind, text, f"{names}, only {s} sip" + "s" * (s != 1)

    def to_dict(self, game):
        i, over = game.cur, game.finished
        r = self.final if over else self.play(i, game.labels)
        at = self.final if over else {"target": self.target, "way": self.way, "glass": self.glass}
        return {"kind": self.kind, "round": len(game.history[i]) + (not over), "rounds": self.rounds,
                "target": at["target"], "way": at["way"], "glass": at["glass"], "full": self.FULL, "miss": self.MISS,
                "state": r["state"], "total": r["total"], "darts": r["darts"],
                "players": [{"sips": s, "more": 0 if over else s - self.sips[j]} for j, s in enumerate(r["sips"])]}
