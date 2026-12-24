"""Wizard Duel, a party game: every dart casts a spell, and the last wizard standing wins.

The quarter of the board decides the spell, and what the dart scores is its power:
  fire (top)       damage, and the rival burns: a little more damage when their turn ends
  ice (bottom)     damage, and the rival's next first dart has half power
  storm (right)    strikes every rival, straight through shields
  nature (left)    heals you; what you do not need becomes shield
Any double also gives a shield, and a bull drops a comet on every rival. Fire and ice go at the strongest rival.
From round 8 the blood moon doubles all damage (x3 from round 12), so that no duel goes on for ever. Alone you fight a computer
wizard that throws about as well as you do; its spells come at the end of your turn."""
import copy
import random

from .board import NUMBERS, field, points_from_label
from .rules import Rules

ELEMENT = {n: ("fire" if k <= 2 or k >= 18 else "storm" if k <= 7 else "ice" if k <= 12 else "nature")
           for k, n in enumerate(NUMBERS)}


class WizardDuel(Rules):
    kind = "wizard"
    HP = {1: 300, 2: 320, 3: 290, 4: 280}      # by the number of players
    BURN = 6                # extra damage per fire spell, at the end of the burning wizard's turn
    DOUBLE_SHIELD = 20
    MAX_SHIELD = 60
    COMET = {1: 40, 2: 75}  # the outer and the inner bull
    BLOOD = 8               # the round in which the blood moon rises: damage x2, and x3 four rounds later
    SECOND_SHIELD = 30      # for everyone who does not start
    CPU = "Dark Wizard"

    def __init__(self, n, options=None, seed=None):
        self.n, self.solo = n, n == 1
        self.count = 2 if self.solo else n
        self.hpmax = self.HP[n]
        self.w = [{"hp": self.hpmax, "shield": 0, "burn": 0, "frozen": False} for _ in range(self.count)]
        self.turns = [0] * n
        self.thrown = 0             # points thrown alone: the computer wizard follows your level
        self.target, self.seed = 1 % self.count, 0
        self.last = None            # what happened when the last turn ended: {"id", "burn", "reply"}
        self.rng = random.Random(seed)

    # -- helpers
    @property
    def points(self):
        return [v["hp"] for v in self.w]

    def is_out(self, i):
        return self.w[i]["hp"] <= 0

    def _strongest_rival(self, w, i):
        order = [(i + k) % self.count for k in range(1, self.count)]
        alive = [j for j in order if w[j]["hp"] > 0]
        return max(alive, key=lambda j: w[j]["hp"]) if alive else None      # (a tie: the next one in turn)

    def _round(self):
        return min((t for j, t in enumerate(self.turns) if not self.is_out(j)), default=0) + 1

    def _blood(self, i):
        """What all damage is multiplied by."""
        late = self.turns[i % self.n] + 1 - self.BLOOD
        return 1 if late < 0 else 2 + late // 4

    def new_turn(self, i):
        if not any(self.turns):
            for j, v in enumerate(self.w):
                v["shield"] = 0 if j == i else self.SECOND_SHIELD
        self.target = self._strongest_rival(self.w, i)
        self.seed = self.rng.randrange(1 << 30)

    # -- spells
    def play(self, w, i, labels, blood, target):
        """Wizard i throws these darts: (every wizard's new state, what each dart did, the target of the next one).
        Nothing is settled."""
        w, out = copy.deepcopy(w), []
        for k, lab in enumerate(labels):
            p = points_from_label(lab)
            c = {"label": lab, "el": "miss", "hits": [], "heal": 0, "shield": 0, "half": False, "power": 0, "ko": []}
            out.append(c)
            me = w[i]
            cold, me["frozen"] = me["frozen"], False       # the first dart breaks the ice
            if not p:
                continue
            n, mult = field(lab)
            bull = n == 25
            el = "comet" if bull else ELEMENT[n]
            c["el"], c["power"] = el, 3 if bull and mult == 2 else 2 if bull else mult
            if bull:
                p = self.COMET[mult]
            if cold:
                p, c["half"] = (p + 1) // 2, True
            if el == "nature":
                c["heal"] = min(p, self.hpmax - me["hp"])
                me["hp"] += c["heal"]
                c["shield"] += p - c["heal"]
            if mult == 2 and not bull:
                c["shield"] += self.DOUBLE_SHIELD
            c["shield"] = min(c["shield"], self.MAX_SHIELD - me["shield"])
            me["shield"] += c["shield"]
            if el == "nature":
                continue
            if target is None or w[target]["hp"] <= 0:
                target = self._strongest_rival(w, i)
            if target is None:
                continue
            for j in ([target] if el in ("fire", "ice") else [j for j in range(self.count) if j != i and w[j]["hp"] > 0]):
                v, d = w[j], p * blood
                block = 0 if el == "storm" else min(v["shield"], d)
                v["shield"] -= block
                hurt = min(v["hp"], d - block)
                v["hp"] -= hurt
                c["hits"].append({"to": j, "dmg": hurt, "block": block})
                if v["hp"] <= 0:
                    v.update(shield=0, burn=0, frozen=False)
                    c["ko"].append(j)
                elif el == "fire":
                    v["burn"] += self.BURN
                elif el == "ice":
                    v["frozen"] = True
        if target is None or w[target]["hp"] <= 0:
            target = self._strongest_rival(w, i)
        return w, out, target

    def _after(self, w, i):
        """The end of wizard i's turn: the fire on them burns out (it never knocks them out)."""
        me = w[i]
        d = min(me["burn"], max(0, me["hp"] - 1))
        me["hp"] -= d
        me["burn"], me["frozen"] = 0, False
        return d

    def _cpu_darts(self, labels):
        """The computer wizard's three darts, about as good as the player's average so far."""
        r = random.Random(self.seed)
        turns = self.turns[0] + 1
        level = max(18, min(85, 1.1 * (30 + self.thrown + sum(map(points_from_label, labels))) / (turns + 1))) / 3
        darts = []
        for _ in range(3):
            goal = level * r.uniform(.3, 1.7)
            some = [("Miss", 0)] if r.random() < .25 else []
            for _ in range(5):
                n, m = r.choice(NUMBERS), r.choice((1, 1, 1, 1, 2, 3))
                some.append((("", "D", "T")[m - 1] + str(n), n * m))
            darts.append(min(some, key=lambda x: abs(x[1] - goal))[0])
        return darts

    def _turn(self, i, labels):
        """The whole turn of player i with its end: (state, spells, burn damage, the computer's spells, its burn)."""
        w, casts, _ = self.play(self.w, i, labels, self._blood(i), self.target)
        if self._winner(w) is not None:
            return w, casts, 0, [], 0
        burn, reply, cpu_burn = self._after(w, i), [], 0
        if self.solo:
            w, reply, _ = self.play(w, 1, self._cpu_darts(labels), self._blood(0), 0)
            if self._winner(w) is None:
                cpu_burn = self._after(w, 1)
            else:       # it stops when you are down
                reply = reply[:next(k for k, c in enumerate(reply) if c["ko"]) + 1]
        return w, casts, burn, reply, cpu_burn

    @staticmethod
    def _winner(w):
        alive = [j for j, v in enumerate(w) if v["hp"] > 0]
        return alive[0] if len(alive) == 1 else None

    # -- what the Game asks for
    def _now(self, game):
        return self.play(self.w, game.cur, game.labels, self._blood(game.cur), self.target)

    def _won_now(self, game):
        return self._winner(self._now(game)[0]) is not None

    def limit(self, game):
        return len(game.turn) if self._won_now(game) else 3

    def done(self, game):
        # (alone: the computer's answer to these three darts can end the duel too)
        return self._won_now(game) or (self.solo and len(game.turn) >= 3 and self._winner(self._turn(0, game.labels)[0]) is not None)

    def before_end(self, game):
        self.final = self._now(game)[1], self._blood(game.cur)

    def end_turn(self, game):
        i, labels = game.cur, game.labels
        self.w, casts, burn, reply, cpu_burn = self._turn(i, labels)
        self.thrown += sum(map(points_from_label, labels))
        self.turns[i] += 1
        self.last = {"id": f"{i}-{self.turns[i]}", "who": i, "burn": burn, "reply": reply, "cpu_burn": cpu_burn}
        dmg = sum(h["dmg"] for c in casts for h in c["hits"])
        heal = sum(c["heal"] for c in casts)
        text = f"{dmg} damage" + (f", {heal} healed" if heal else "")
        return ({"darts": labels, "total": dmg, "bust": False, "text": text,
                 "ko": [j for c in casts for j in c["ko"]]}, self._winner(self.w))

    def winners(self, game):
        return [game.winner] if game.winner < self.n else []       # (nobody, when the computer won)

    def end_event(self, game):
        if game.winner >= self.n:
            return "lose", "", ""      # (no shout: the picture shows it once the last spells have landed)
        return "win", "VICTORY!", game.names[game.winner]

    def event(self, entry, game):
        if entry["ko"]:
            return "big", " AND ".join(game.names[j].upper() for j in entry["ko"]) + (" ARE" if len(entry["ko"]) > 1 else " IS") + " OUT!"
        return None

    def to_dict(self, game):
        cur, over = game.cur, game.finished
        w, casts, target = (self.w, self.final[0], None) if over else self._now(game)
        names = list(game.names) + ([self.CPU] if self.solo else [])
        return {"kind": self.kind, "round": max(self.turns) if over else self._round(), "blood": self.final[1] if over else self._blood(cur), "blood_round": self.BLOOD,
                "hpmax": self.hpmax, "solo": self.solo, "target": target, "casts": casts, "last": self.last,
                "half": self.w[cur]["frozen"] and not over,
                "dmg": sum(h["dmg"] for c in casts for h in c["hits"]), "heal": sum(c["heal"] for c in casts),
                "lost": over and game.winner >= self.n,
                "wizards": [dict(v, name=names[j], out=v["hp"] <= 0) for j, v in enumerate(w)]}
