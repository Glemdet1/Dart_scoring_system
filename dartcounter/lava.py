"""The Floor is Lava: every point you throw lifts you 1 metre. When everyone has thrown, the lava rises, a bit more
each round. Whoever it reaches is out, and the last one standing wins. Alone, you see how many rounds you survive."""
import random

from .board import field
from .rules import Rules


class LavaRun(Rules):
    kind = "lava"
    START = 60               # metres above the lava at the start
    CRYSTAL = 30             # what the glowing number gives on top
    KNOCK = 10               # a double knocks every rival down this much

    def __init__(self, n, options=None, seed=None):
        self.rng = random.Random(seed)
        self.h = [self.START] * n          # height of each player
        self.lava = 0
        self.round = 1
        self.out = [None] * n              # the round a player burned in
        self.thrown = [False] * n          # has thrown in this round
        self.crystal = 20
        self.last_rise = 0

    @property
    def points(self):
        return self.h

    def new_turn(self, i):
        self.crystal = self.rng.choice([n for n in range(1, 21) if n != self.crystal])

    @staticmethod
    def rise(r):
        """How far the lava climbs at the end of round r: 24, 32, 40 ... A turn of 45 lasts about 8 rounds, 25 about 5."""
        return 16 + 8 * r

    def is_out(self, i):
        return self.out[i] is not None

    def _alive(self):
        return [j for j in range(len(self.h)) if self.out[j] is None]

    def play(self, i, labels):
        """(all heights after these darts, what every dart did). The lava itself does not move."""
        h, out, rivals = list(self.h), [], [j for j in self._alive() if j != i]
        for lab in labels:
            f, up, knock, crystal = field(lab), 0, 0, False
            if f:
                n, m = f
                up = n * m
                crystal = n == self.crystal
                if crystal:
                    up += self.CRYSTAL
                if m == 2:                 # doubles (and twice as much for the inner bull) knock the others down
                    knock = self.KNOCK if n != 25 else 2 * self.KNOCK
                    for j in rivals:
                        h[j] = max(self.lava + 1, h[j] - knock)         # nobody is pushed into the lava directly
            h[i] += up
            out.append({"label": lab, "up": up, "knock": knock if rivals else 0, "crystal": crystal})
        return h, out

    def _settle(self, i, labels):
        """The state after this turn: (heights, lava, out, thrown, round, rise)"""
        h, _ = self.play(i, labels)
        thrown, out, lava, rnd, rise = list(self.thrown), list(self.out), self.lava, self.round, 0
        thrown[i] = True
        if all(thrown[j] for j in self._alive()):
            rise = self.rise(rnd)
            lava += rise
            for j in self._alive():
                if h[j] <= lava:
                    out[j] = rnd
            rnd += 1
            thrown = [False] * len(h)
        return h, lava, out, thrown, rnd, rise

    @staticmethod
    def _over(out):
        alive = sum(o is None for o in out)
        return alive == 0 or (len(out) > 1 and alive == 1)

    def done(self, game):
        return len(game.turn) >= 3 and self._over(self._settle(game.cur, game.labels)[2])

    def before_end(self, game):
        self.final = self.play(game.cur, game.labels)[1]

    def end_turn(self, game):
        i, labels = game.cur, game.labels
        gained = self.play(i, labels)[0][i] - self.h[i]
        self.h, self.lava, self.out, self.thrown, self.round, self.last_rise = self._settle(i, labels)
        return ({"darts": labels, "total": gained, "bust": False, "text": f"+{gained} m"},
                self.best()[0] if self._over(self.out) else None)

    def best(self):
        """The last one standing. If the lava took the last ones in the same round: the highest of them."""
        rank = [(1e9 if o is None else o, h) for o, h in zip(self.out, self.h)]
        return [j for j, r in enumerate(rank) if r == max(rank)]

    def end_event(self, game):
        if len(self.h) == 1:
            r = self.out[0]
            return "lose", "BURNED!", f"You lasted {r} round{'s' if r != 1 else ''}"
        kind, text, names = super().end_event(game)
        return kind, "LAST ONE STANDING!" if text == "WINNER!" else text, names

    def event(self, entry, game):
        burned = [game.names[j] for j, o in enumerate(self.out) if o == self.round - 1] if self.last_rise else []
        if burned:
            return "bust", "BURNED: " + " and ".join(burned)
        return ("big", "ROCKET!") if entry["total"] >= 120 else None

    def to_dict(self, game):
        cur, n = game.cur, len(self.h)
        h, darts = (self.h, self.final) if game.finished else self.play(cur, game.labels)
        rise = self.rise(self.round)
        return {"kind": self.kind, "round": self.round, "lava": self.lava, "next": rise,
                "until": sum(not self.thrown[j] for j in self._alive()), "crystal": self.crystal,
                "crystal_bonus": self.CRYSTAL, "darts": darts, "won": n > 1,
                "end_text": f"You lasted {self.out[0]} round{'s' if self.out[0] != 1 else ''} and climbed {self.h[0]} m" if n == 1 and self.out[0] else None,
                "players": [{"h": h[j], "out": self.out[j], "safe": h[j] > self.lava + rise} for j in range(n)]}
