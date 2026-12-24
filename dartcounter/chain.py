"""Chain Reaction, a party game for 1 to 4 players on one shared board.

Every number holds a charge. A single adds 1, a double 2, a treble 3. At 3 it explodes: it loses 3 and charges both
neighbours by 1, and if that fills them they explode too. The first explosion of a chain gives 10 points, the second 20,
and so on up to 100 each, so one dart into a long row of full numbers is worth the most.
The outer bull charges 5 numbers, the inner bull all 20. Before every turn some numbers charge by themselves."""
import random

from .board import NUMBERS, field
from .rules import Rules, rounds_of


class ChainReaction(Rules):
    kind = "chain"
    FULL = 3
    SURGE = 4               # numbers that charge by themselves before a turn

    def __init__(self, n, options=None, seed=None):
        self.rng = random.Random(seed)
        self.rounds = rounds_of(options)
        self.points = [0] * n
        self.longest = [0] * n             # the longest chain of each player
        self.charge = [self.rng.choice((0, 1, 1, 2, 2)) for _ in NUMBERS]       # in board order
        self.surged = []                   # the numbers that charged by themselves before this turn

    def new_turn(self, i):
        for k in self.surged:              # (somebody else starts, and nobody has thrown yet: not twice)
            self.charge[k] -= 1
        low = [k for k in range(20) if self.charge[k] < self.FULL - 1]
        self.surged = sorted(self.rng.sample(low, min(self.SURGE, len(low))))
        for k in self.surged:
            self.charge[k] += 1
        self.lucky = self.rng.sample(range(20), 5)         # what the outer bull charges in this turn

    def _hit(self, charge, label):
        """What one dart does: charges (changed in place), the explosions in waves, and the points."""
        f, add, waves, count, pts = field(label), {}, [], 0, 0
        if f:
            n, m = f
            add = {k: 1 for k in (range(20) if m == 2 else self.lucky)} if n == 25 else {NUMBERS.index(n): m}
            for k, a in add.items():
                charge[k] += a
        while True:
            full = [k for k in range(20) if charge[k] >= self.FULL]
            if not full:
                break
            for k in full:                 # a whole wave goes off at the same time
                charge[k] -= self.FULL
                count += 1
                pts += 10 * min(10, count)
            for k in full:
                charge[k - 1] += 1
                charge[(k + 1) % 20] += 1
            waves.append([NUMBERS[k] for k in full])
        return {"label": label, "add": [[NUMBERS[k], a] for k, a in add.items()], "waves": waves, "count": count, "pts": pts}

    def play(self, labels):
        charge = list(self.charge)
        return charge, [self._hit(charge, lab) for lab in labels]

    def done(self, game):
        return len(game.turn) >= 3 and self.last_turn(game, self.rounds)

    before = None            # the charges before the last turn of the game

    def before_end(self, game):
        self.before = list(self.charge)
        self.final = self.play(game.labels)[1]

    def end_turn(self, game):
        i, labels, over = game.cur, game.labels, self.last_turn(game, self.rounds)
        self.charge, darts = self.play(labels)
        if not over:
            self.surged = []               # (that turn is over: new_turn must not take them back)
        total = sum(d["pts"] for d in darts)
        self.points[i] += total
        self.longest[i] = max([self.longest[i]] + [d["count"] for d in darts])
        return {"darts": labels, "total": total, "bust": False, "text": f"+{total}"}, self.best()[0] if over else None

    def end_event(self, game):
        return ("win", "GAME OVER!", f"{self.points[0]} points") if len(self.points) == 1 else super().end_event(game)

    def event(self, entry, game):
        return ("big", f"+{entry['total']}!") if entry["total"] >= 300 else None

    def to_dict(self, game):
        i, n = game.cur, len(self.points)
        over = game.finished
        charge, darts = (self.charge, self.final) if over else self.play(game.labels)
        live = 0 if over else sum(d["pts"] for d in darts)
        longest = max([d["count"] for d in darts] or [0])
        return {"kind": self.kind, "round": min(self.rounds, min(map(len, game.history)) + 1), "rounds": self.rounds, "full": self.FULL,
                "start": self.before if over else list(self.charge), "charge": charge, "surged": [NUMBERS[k] for k in self.surged],
                "darts": darts,
                "end_text": f"{self.points[0]} points. Your longest chain was {self.longest[0]}." if n == 1 and over else None,
                "players": [{"pts": self.points[j] + (live if j == i else 0), "best": max(self.longest[j], longest if j == i and not over else 0)}
                            for j in range(n)]}
