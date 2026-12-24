"""Boss Fight: 1 to 4 players together against Magmor, a magma golem.

Every turn some numbers glow orange (its weak spot: double damage) and some glow blue: hit those to block the attack
it is about to make: one hit is enough, and so is any double. A bull gives a heart back.
The attack lands when the turn is over.
Magmor has three health bars. When one is empty a piece of it breaks off, and it is too stunned to attack that turn.
Then it is furious: that attack takes one heart and only a treble (any treble) blocks it. It can happen again later.
On the last bar all other attacks take two hearts, so there they have to be blocked.
It learns: the faster a bar is emptied, the tougher the next one is. So beginners and good players both get a fight."""
import random

from .board import NUMBERS, field
from .rules import Rules

NAME = "Magmor"
PHASES = 3

# (attack, hearts it takes) in each phase
ATTACKS = {1: [("Stomp", 1), ("Rock throw", 1)],
           2: [("Fire breath", 1), ("Lava wave", 1), ("Rock throw", 1)],
           3: [("Meteor", 2), ("Eruption", 2), ("Fire breath", 2)]}
# how strong Magmor is: how many numbers are blue (one hit on them blocks the attack)
BLOCKS = [(.58, [7, 6]), (.9, [5, 4]), (1.1, [4, 3]), (1.4, [3, 2]), (99, [2, 1])]
RAGE = {1: 0, 2: .1, 3: .1}        # how often it is furious in each phase, apart from right after losing a bar
LEVELS = {"easy": .52, "normal": 1.0, "hard": 1.5}      # how strong it is at the start
HEARTS = {"easy": (4, 5, 7, 9), "normal": (3, 3, 4, 5), "hard": (3, 3, 4, 5)}      # for 1, 2, 3 and 4 players
HEALTH = 420            # one health bar for each player, at strength 1
WEAK = 3                # the weak spot is this many numbers wide ...
WEAK_X = 2              # ... and gives this many times the damage
FLAT = 20               # damage every hit does on top of its points
PACE = 2.8              # rounds for one health bar: faster than this makes Magmor stronger, slower weaker
LATE = 12               # from this round on, attacks take one heart more every round


class BossFight(Rules):
    kind = "boss"

    def __init__(self, n, options=None, seed=None):
        level = (options or {}).get("level")
        self.level = level if isinstance(level, str) and level in LEVELS else "normal"
        self.rng = random.Random(seed)
        self.n = n
        self.phase, self.power = 1, LEVELS[self.level]
        self.hp = self.hp_max = self.health(self.power)
        self.began = 0               # finished turns when this health bar started
        self.hearts = self.hearts_max = HEARTS[self.level][min(n, 4) - 1]
        self.points = [0] * n        # damage done
        self.turns = 0               # finished turns
        self.last = None             # what the boss did after the last turn, for the screen
        self.won = None
        self.weak, self.block, self.attack = [], [], None
        self.new_turn(0)

    # -- the boss
    def health(self, power):
        return int(round(HEALTH * power * self.n, -1))

    def new_turn(self, i):
        old = self.attack and self.attack["name"]
        name, hearts = self.rng.choice([a for a in ATTACKS[self.phase] if a[0] != old])
        wide = self.rng.choice(next(b for top, b in BLOCKS if self.power <= top))
        fresh = self.phase > 1 and self.turns == self.began             # it has just lost a bar
        rage = fresh or (self.rng.random() < RAGE[self.phase] and not (self.attack or {}).get("rage"))
        hearts = (1 if rage else hearts) + max(0, self.turns // self.n + 1 - LATE)
        a = self.rng.randrange(20)
        self.weak = [NUMBERS[(a + k) % 20] for k in range(WEAK)]
        b = a + WEAK + self.rng.randrange(1, 20 - WEAK - wide)       # (at least one number between the two)
        self.block = [NUMBERS[(b + k) % 20] for k in range(wide)]
        self.attack = {"name": name, "hearts": hearts, "rage": rage}

    # -- the turn
    def play(self, labels):
        s = {"hp": self.hp, "hp_max": self.hp_max, "phase": self.phase, "power": self.power, "began": self.began,
             "hearts": self.hearts, "blocked": False, "stunned": False, "darts": [], "dmg": 0}
        for lab in labels:
            f = field(lab)
            d = {"label": lab, "dmg": 0, "weak": False, "block": False, "heal": 0, "broke": False}
            s["darts"].append(d)
            if f is None or s["hp"] <= 0:
                continue
            n, m = f
            d["weak"] = n in self.weak
            d["dmg"] = min(s["hp"], (FLAT + n * m) * (WEAK_X if d["weak"] else 1) * (2 if s["hearts"] == 1 else 1))     # (last stand)
            hit = m == 3 if self.attack["rage"] else n in self.block or (m == 2 and n != 25)
            d["block"] = hit and not s["blocked"] and not s["stunned"]
            s["blocked"] = s["blocked"] or d["block"]
            if n == 25 and s["hearts"] < self.hearts_max:
                d["heal"] = 1
                s["hearts"] += 1
            s["hp"] -= d["dmg"]
            s["dmg"] += d["dmg"]
            if s["hp"] <= 0:
                s["stunned"] = True
                if s["phase"] < PHASES:        # the next health bar, tougher or weaker by how fast this one went
                    d["broke"] = True
                    rounds = max(1, self.turns + 1 - s["began"]) / self.n
                    s["power"] = max(.4, min(3.0, s["power"] * max(.6, min(1.7, PACE / rounds))))
                    s["phase"], s["began"] = s["phase"] + 1, self.turns + 1
                    s["hp"] = s["hp_max"] = self.health(s["power"])
        s["hurt"] = 0 if s["blocked"] or s["stunned"] else min(s["hearts"], self.attack["hearts"])
        s["after"] = s["hearts"] - s["hurt"]
        return s

    def _now(self, game):
        return self.play(game.labels)

    def limit(self, game):
        return len(game.turn) if game.turn and self._now(game)["hp"] <= 0 else 3

    def done(self, game):
        r = self._now(game)
        return r["hp"] <= 0 or (len(game.turn) >= 3 and r["after"] <= 0)

    def before_end(self, game):
        self.final = self._now(game)

    def end_turn(self, game):
        r = self._now(game)
        self.turns += 1
        self.points[game.cur] += r["dmg"]
        self.last = {"turn": self.turns, "name": self.attack["name"], "hurt": r["hurt"], "blocked": r["blocked"],
                     "stunned": r["stunned"]}
        for k in ("hp", "hp_max", "phase", "power", "began"):
            setattr(self, k, r[k])
        self.hearts = r["after"]
        winner = None
        if self.hp <= 0 or self.hearts <= 0:
            self.won = self.hp <= 0
            winner = self.best()[0]
        return {"darts": game.labels, "total": r["dmg"], "bust": False, "text": f"{r['dmg']} damage"}, winner

    def winners(self, game):
        return list(range(self.n))         # won or lost, always together

    def end_event(self, game):
        if self.won:
            return "win", f"{NAME.upper()} IS DEFEATED!", f"Most damage: {game.names[self.best()[0]]}" if self.n > 1 else game.names[0]
        return "lose", "YOU GOT BURNED", self._end_text()

    def _end_text(self):
        left = PHASES - self.phase
        return f"{NAME} is defeated!" if self.won else \
            f"{NAME} wins with {self.hp} health left" + (f" and {left} more bar{'s' * (left > 1)}" if left else "")

    def to_dict(self, game):
        over = self.won is not None
        r = self.final if over else self._now(game)
        return {
            "kind": self.kind,
            "round": (self.turns - over) // self.n + 1,
            "hp": r["hp"], "hp_max": r["hp_max"], "phase": r["phase"], "phases": PHASES,
            "hearts": self.hearts if over else r["hearts"], "hearts_max": self.hearts_max,
            "weak": self.weak, "block": self.block, "attack": self.attack, "blocked": r["blocked"],
            "stunned": r["stunned"], "stand": not over and r["hearts"] == 1, "darts": r["darts"],
            "turn_damage": r["dmg"], "last": self.last,
            "players": [{"damage": d + (r["dmg"] if j == game.cur and not over else 0)} for j, d in enumerate(self.points)],
            "won": self.won, "end_text": self._end_text() if over else None,
        }
