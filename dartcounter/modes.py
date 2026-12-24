"""The games that are not X01 or Cricket: Overload and the training games here, and the list of all of them (MODES).
What they have in common is in rules.py."""
import random

from .board import NUMBERS, field
from .boss import BossFight
from .chain import ChainReaction
from .chaos import ChaosCards
from .checkouts import checkouts
from .cheers import Cheers
from .classic import HalveIt, Killer, Shanghai
from .lava import LavaRun
from .rules import Rules, option
from .ships import Battleships
from .target import NineDarts, RandomTarget
from .wizard import WizardDuel

def neighbours(n):
    k = NUMBERS.index(n)
    return NUMBERS[k - 1], NUMBERS[(k + 1) % 20]


# ---- Overload --------------------------------------------------------------
# id: (name, what it does, rarity, how many times it can be taken)
PERKS = {
    "heavy":    ("Heavy darts", "+25 on every hit", "common", 9),
    "splash":   ("Splash", "Hits also score both neighbours", "common", 5),
    "treble":   ("Treble trouble", "Trebles score x3 more", "common", 5),
    "double":   ("Double down", "Doubles score x4 more", "common", 5),
    "third":    ("Big finish", "Your third dart scores x3", "common", 4),
    "engine":   ("Combo engine", "Every hit gives +1 extra combo", "common", 5),
    "even":     ("Even steven", "Even numbers score x2", "common", 4),
    "odd":      ("Odd job", "Odd numbers score x2", "common", 4),
    "underdog": ("Underdog", "1 to 9 score x4", "common", 4),
    "shield":   ("Shield", "A miss no longer cuts your combo", "common", 1),
    "magnet":   ("Magnet", "Next to the hot number is hot too", "rare", 1),
    "hothands": ("Hot hands", "The hot number pays double again", "rare", 4),
    "echo":     ("Echo", "Same number twice in a row: x4", "rare", 3),
    "jackpot":  ("Jackpot", "1 in 4 hits pays x5", "rare", 3),
    "snowball": ("Snowball", "Dart 2 scores x2, dart 3 scores x3", "rare", 2),
    "bullrush": ("Bull rush", "Bulls score x8", "rare", 3),
    "greed":    ("Greed", "Everything x2, but a miss kills your combo", "epic", 3),
    "overdrive": ("Overdrive", "Everything x2", "epic", 4),
}
WEIGHT = {"common": 10, "rare": 5, "epic": 2}
ZONES = ("left", "right", "bottom")      # the board's three thirds, one power-up on each
_ZONE_OF = {n: "right" if k <= 6 else "bottom" if k <= 13 else "left" for k, n in enumerate(NUMBERS)}


class Overload(Rules):
    """8 rounds of 3 darts, highest score wins. Points = field x 10 x combo x power-ups.
    The combo grows with every hit, and a miss halves it. One number is hot each turn (x4). The first dart of
    every turn also picks a power-up: the one on the third of the board it lands in (a bull takes all three)."""
    kind = "overload"
    ROUNDS = 8
    HOT = 4

    def __init__(self, n, options=None, seed=None):
        self.rng = random.Random(seed)
        self.players = [{"score": 0, "combo": 0, "perks": {}} for _ in range(n)]
        self.hot, self.offer, self.seed = 20, [], 0
        self.new_turn(0)

    @property
    def points(self):
        return [p["score"] for p in self.players]

    def new_turn(self, i):
        self.hot = self.rng.choice([n for n in range(1, 21) if n != self.hot])
        self.seed = self.rng.randrange(1 << 30)
        have = self.players[i]["perks"]
        pool = [p for p in PERKS if have.get(p, 0) < PERKS[p][3]]
        self.offer = []
        while pool and len(self.offer) < 3:
            p = self.rng.choices(pool, [WEIGHT[PERKS[q][2]] for q in pool])[0]
            pool.remove(p)
            self.offer.append(p)

    @staticmethod
    def multiplier(combo):
        return 1 + combo / 4

    def _hot_numbers(self, perks):
        return {self.hot, *neighbours(self.hot)} if perks.get("magnet") else {self.hot}

    def play(self, i, labels, last_round):
        """Player i throws these darts: (the player's new state, what every dart did)."""
        p = self.players[i]
        st = {"score": p["score"], "combo": p["combo"], "perks": dict(p["perks"])}
        out, prev = [], None
        for k, lab in enumerate(labels):
            f, perks, tags = field(lab), st["perks"], []
            if f is None:
                before = st["combo"]
                st["combo"] = 0 if perks.get("greed") else before if perks.get("shield") else before // 2
                pts = 0
                if before:
                    tags.append("Combo lost" if not st["combo"] else "Shield" if perks.get("shield") else "Combo halved")
            else:
                n, m = f
                bull = n == 25
                hot = n in self._hot_numbers(perks)
                st["combo"] += (2 * m if bull else m) + perks.get("engine", 0) + (3 if hot else 0)
                base = n * m
                if not bull:
                    base += perks.get("splash", 0) * sum(neighbours(n))
                base += 25 * perks.get("heavy", 0)
                x = 1

                def boost(on, factor, name):
                    nonlocal x
                    if on:
                        x *= factor
                        tags.append(f"{name} x{factor}")
                boost(hot, self.HOT * (1 + perks.get("hothands", 0)), "Hot")
                boost(m == 3 and perks.get("treble"), 1 + 2 * perks.get("treble", 0), "Treble")
                boost(m == 2 and not bull and perks.get("double"), 1 + 3 * perks.get("double", 0), "Double")
                boost(bull and perks.get("bullrush"), 8 * perks.get("bullrush", 0), "Bull rush")
                boost(not bull and n % 2 == 0 and perks.get("even"), 1 + perks.get("even", 0), "Even")
                boost(not bull and n % 2 == 1 and perks.get("odd"), 1 + perks.get("odd", 0), "Odd")
                boost(n < 10 and perks.get("underdog"), 1 + 3 * perks.get("underdog", 0), "Underdog")
                boost(prev == n and perks.get("echo"), 1 + 3 * perks.get("echo", 0), "Echo")
                boost(k == 2 and perks.get("third"), 1 + 2 * perks.get("third", 0), "Finish")
                boost(k > 0 and perks.get("snowball"), 1 + k * perks.get("snowball", 0), "Snowball")
                boost(perks.get("jackpot") and random.Random(self.seed * 4 + k).random() < .25,
                      5 * perks.get("jackpot", 0), "JACKPOT")
                boost(perks.get("greed"), 2 ** perks.get("greed", 0), "Greed")
                boost(perks.get("overdrive"), 2 ** perks.get("overdrive", 0), "Overdrive")
                boost(last_round, 2, "Last round")
                pts = int(round(base * 10 * x * self.multiplier(st["combo"])))
            st["score"] += pts
            prev = f[0] if f else None
            got = []
            if k == 0 and f is not None:      # the first dart also picks the power-up (it works from dart 2 on)
                got = list(self.offer) if f[0] == 25 else [p for p, z in zip(self.offer, ZONES) if z == _ZONE_OF[f[0]]]
                for g in got:
                    perks[g] = perks.get(g, 0) + 1
            out.append({"label": lab, "pts": pts, "combo": st["combo"], "tags": tags, "got": got,
                        "hot": f is not None and any(t.startswith("Hot") for t in tags),
                        "jackpot": any(t.startswith("JACKPOT") for t in tags)})
        return st, out

    def _last_round(self, game, i):
        return len(game.history[i]) >= self.ROUNDS - 1

    def done(self, game):
        return len(game.turn) >= 3 and self.last_turn(game, self.ROUNDS)

    def before_end(self, game):
        self.final = self.play(game.cur, game.labels, self._last_round(game, game.cur))[1]

    def end_turn(self, game):
        i, labels, over = game.cur, game.labels, self.last_turn(game, self.ROUNDS)
        old = self.players[i]["score"]
        self.players[i], _ = self.play(i, labels, self._last_round(game, i))
        gained = self.players[i]["score"] - old
        return {"darts": labels, "total": gained, "bust": False, "text": f"{gained:,}"}, self.best()[0] if over else None

    def event(self, entry, game):
        """A big shout for the best turn of the game so far."""
        best = max((e["total"] for h in game.history for e in h), default=0)
        t = entry["total"]
        if t < 10000 or t <= best:
            return None
        return "big", "OVERLOAD!!!" if t >= 1000000 else "INSANE!" if t >= 100000 else "MASSIVE!"

    def to_dict(self, game):
        cur = game.cur
        live, darts = (self.players[cur], self.final) if game.finished else self.play(cur, game.labels, self._last_round(game, cur))
        players = [live if j == cur else p for j, p in enumerate(self.players)]
        top = max(p["score"] for p in players)
        return {
            "kind": self.kind, "round": min(self.ROUNDS, len(game.history[cur]) + (0 if game.finished else 1)),
            "rounds": self.ROUNDS, "last_round": self._last_round(game, cur) and not game.finished,
            "hot": sorted(self._hot_numbers(live["perks"])) if not game.finished else [], "hot_main": self.hot,
            "offer": [dict(self._perk(p), zone=z) for p, z in zip(self.offer, ZONES)] if not game.finished else [],
            "picked": darts[0]["got"] if darts else None,
            "darts": darts, "turn_points": sum(d["pts"] for d in darts),
            "players": [{"score": p["score"], "mult": round(self.multiplier(p["combo"]), 2), "leader": top > 0 and p["score"] == top,
                         "perks": [dict(self._perk(q), level=v) for q, v in p["perks"].items()]} for p in players],
        }

    @staticmethod
    def _perk(p):
        name, text, rarity, _ = PERKS[p]
        return {"id": p, "name": name, "text": text, "rarity": rarity}


# ---- training --------------------------------------------------------------
class _Targets(Rules):
    """Hit the targets in order. The first to finish wins; alone, you count your darts."""

    def __init__(self, n, options=None, seed=None):
        self.points, self.thrown = [0] * n, [0] * n       # (points: the targets a player has hit)

    def step(self, label, at):
        """How many targets further this dart brings a player who is at target number `at`."""
        raise NotImplementedError

    def play(self, i, labels):
        """(the number of the player's target after these darts, the targets that every dart hit)"""
        at, res = self.points[i], []
        for lab in labels:
            res.append(self.step(lab, at) if at < len(self.targets) else 0)
            at += res[-1]
        return at, res

    def limit(self, game):
        return len(game.turn) if self.done(game) else 3

    def done(self, game):
        return self.play(game.cur, game.labels)[0] >= len(self.targets)

    def before_end(self, game):
        self.final = self.play(game.cur, game.labels)[1]

    def end_turn(self, game):
        i, labels, over = game.cur, game.labels, self.done(game)
        self.points[i], res = self.play(i, labels)
        self.thrown[i] += len(labels) if over else 3
        n = sum(r > 0 for r in res)
        return {"darts": labels, "total": n, "bust": False, "text": f"{n} hit"}, i if over else None

    def event(self, entry, game):
        return ("big", "3 out of 3!") if entry["total"] == 3 else None

    def to_dict(self, game):
        cur, live = game.cur, not game.finished
        at, res = self.play(cur, game.labels) if live else (self.points[cur], self.final)
        ats = [at if j == cur else a for j, a in enumerate(self.points)]
        return {"kind": self.kind, "targets": self.targets, "results": res,
                "players": [{"at": a, "target": self.targets[a] if a < len(self.targets) else None,
                             "thrown": self.thrown[j] + (len(game.turn) if j == cur and live else 0)}
                            for j, a in enumerate(ats)]}


class Clock(_Targets):
    """1 to 20 and a bull. Any part of the number counts, a double skips one number and a treble two (never the bull at
    the end)."""
    kind = "clock"
    targets = [str(k) for k in range(1, 21)] + ["Bull"]

    def step(self, label, at):
        n, m = field(label) or (0, 0)
        if n != (at + 1 if at < 20 else 25):
            return 0
        return max(1, min(m, 20 - at))


class Doubles(_Targets):
    """Every double, and the inner bull."""
    kind = "doubles"
    targets = [f"D{k}" for k in range(1, 21)] + ["Bull 50"]

    def step(self, label, at):
        return int(label == self.targets[at])


def _count_down(left, labels):
    """These darts at this score: (what is left, 'won' with a double at the end, 'bust', or None: go on)."""
    for lab in labels:
        n, m = field(lab) or (0, 0)
        left -= n * m
        if left == 0 and m == 2:
            return 0, "won"
        if left < 2:
            return left, "bust"
    return left, None


class FinishTrainer(Rules):
    """10 random finishes, a double at the end, one turn for each. Everyone gets the same numbers."""
    kind = "finish"
    TRIES = 10

    def __init__(self, n, options=None, seed=None):
        rng = random.Random(seed)
        self.numbers = []
        while len(self.numbers) < self.TRIES:
            k = len(self.numbers)
            x = rng.randint(2, 40) if k < 3 else rng.randint(41, 80) if k < 7 else rng.randint(81, 120)
            if x not in self.numbers and checkouts(x, 3):
                self.numbers.append(x)
        self.points = [0] * n              # finished tries

    def _start(self, game, i):
        return self.numbers[min(len(game.history[i]), self.TRIES - 1)]

    def _now(self, game):
        return _count_down(self._start(game, game.cur), game.labels)

    def limit(self, game):
        return len(game.turn) if self._now(game)[1] else 3

    def done(self, game):
        return len(game.turn) >= self.limit(game) and self.last_turn(game, self.TRIES)

    def before_end(self, game):
        self.final = self._start(game, game.cur), self._now(game)

    def end_turn(self, game):
        won, over = self._now(game)[1] == "won", self.last_turn(game, self.TRIES)
        self.points[game.cur] += won
        return {"darts": game.labels, "total": int(won), "bust": False,
                "text": "finished!" if won else "not finished"}, self.best()[0] if over else None

    def event(self, entry, game):
        return ("big", "FINISHED!") if entry["total"] else None

    def to_dict(self, game):
        cur, live = game.cur, not game.finished
        start, (left, res) = (self._start(game, cur), self._now(game)) if live else self.final
        return {"kind": self.kind, "start": start, "left": left, "result": res,
                "ways": checkouts(left, 3 - len(game.turn)) if live and not res else [],
                "try": len(game.history[cur]) + live, "tries": self.TRIES,
                "players": [{"won": w + (j == cur and res == "won" and live), "tried": len(game.history[j])}
                            for j, w in enumerate(self.points)]}


class Practice(Rules):
    """One finish, over and over: `finish` to check out on a double within `darts` darts (3, 6, 9 or 12). When they are
    used up the score starts again. It goes on until another game is chosen."""
    kind = "practice"

    def __init__(self, n, options=None, seed=None):
        self.darts = min((3, 6, 9, 12), key=lambda d: abs(d - option(options, "darts", 3, 3, 12)))
        self.finish = option(options, "finish", 40, 2, 501)
        while not self._possible(self.finish):           # 169, 168, 166 ... with 3 darts, 351 ... with 6
            self.finish -= 1
        self.p = [{"left": self.finish, "used": 0, "tries": 0, "won": 0, "best": None, "streak": 0} for _ in range(n)]

    def _possible(self, x):
        """Can x be finished with this many darts? (180 is the most that three darts can take off before the last three.)"""
        turns = self.darts // 3 - 1
        return any(checkouts(x - turns * t, 3) for t in ((0, 180, 177, 174, 171, 140, 100, 60) if turns else (0,)))

    def _allowed(self, i):
        return min(3, self.darts - self.p[i]["used"])

    def _now(self, game):
        return _count_down(self.p[game.cur]["left"], game.labels[:self._allowed(game.cur)])

    def limit(self, game):
        return len(game.turn) if self._now(game)[1] else self._allowed(game.cur)

    def done(self, game):
        return False

    def end_turn(self, game):
        p, (left, res) = self.p[game.cur], self._now(game)
        labels = game.labels
        used = p["used"] + (len(labels) if res == "won" else self._allowed(game.cur))
        if res == "won":
            p.update(won=p["won"] + 1, streak=p["streak"] + 1, best=min(used, p["best"] or used))
        elif used >= self.darts:
            p["streak"] = 0
        if res == "won" or used >= self.darts:
            p.update(left=self.finish, used=0, tries=p["tries"] + 1)
        else:                      # a bust gives the turn's points back, but its darts are used
            p.update(left=p["left"] if res == "bust" else left, used=used)
        return {"darts": labels, "total": int(res == "won"), "bust": False,
                "text": "finished!" if res == "won" else f"{p['left']} left"}, None

    def score(self, i):
        return self.p[i]["won"]

    def event(self, entry, game):
        return ("big", "FINISHED!") if entry["total"] else None

    def to_dict(self, game):
        cur, (left, res) = game.cur, self._now(game)
        used = self.p[cur]["used"] + (self._allowed(cur) if res == "bust" else len(game.turn))
        rest = max(0, self.darts - used)
        out = []
        for j, p in enumerate(self.p):
            won, over = j == cur and res == "won", j == cur and (res == "won" or not rest)
            out.append({"left": left if j == cur else p["left"], "won": p["won"] + won, "tries": p["tries"] + over,
                        "used": used if j == cur else p["used"], "streak": p["streak"] + 1 if won else 0 if over else p["streak"],
                        "best": min(used, p["best"] or used) if won else p["best"]})
        return {"kind": self.kind, "finish": self.finish, "darts": self.darts, "rest": rest, "result": res or (None if rest else "out"),
                "ways": [] if res or not rest else checkouts(left, min(3, rest)), "players": out}


# what the menu calls them: the game, made from the number of players and the settings chosen in the menu
MODES = {"overload": Overload, "finish": FinishTrainer, "clock": Clock, "doubles": Doubles, "practice": Practice,
         "shanghai": Shanghai, "halve": HalveIt, "killer": Killer, "wizard": WizardDuel, "boss": BossFight, "lava": LavaRun,
         "ships": Battleships, "chain": ChainReaction, "target": RandomTarget, "nine": NineDarts, "chaos": ChaosCards,
         "cheers": Cheers}
