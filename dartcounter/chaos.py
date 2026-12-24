"""Chaos Cards, a party game for 1 to 4 players: you score what you throw, but every round a new card changes the rules.

What a card does to single darts is in _dart. Some cards look at the whole round when everybody has thrown (_close): lowest
turn wins, highest turn wins, and first and last swap points. The last round always counts double."""
import random

from .board import NUMBERS, field
from .rules import Rules, rounds_of

# id: (name, what it means, the fewest players it needs)
CARDS = {
    "hand":    ("Wrong hand", "Throw with your other hand. Everything counts x3.", 1),
    "upside":  ("Upside down", "The board is turned upside down. The 20 is where the 3 was.", 1),
    "mirror":  ("Mirror", "Left and right have swapped places.", 1),
    "thief":   ("Robbery", "Your points are stolen from the leader. The leader scores as usual.", 2),
    "lowest":  ("Lowest wins", "Only the lowest turn of the round scores: 150 points. A miss counts as 60.", 2),
    "highest": ("Winner takes it", "The highest turn of the round gets everybody's points.", 2),
    "swap":    ("Trading places", "After this round, first and last place swap points.", 2),
    "small":   ("Small is big", "1 is worth 20, 2 is worth 19, and so on down to 20, which is worth 1.", 1),
    "rings":   ("Rings only", "Only doubles, trebles and bulls count, but they count twice.", 1),
    "singles": ("No rings", "Only singles count, and they count x3. Rings give nothing.", 1),
    "bull":    ("Bull party", "The outer bull is worth 150 and the inner bull 300.", 1),
    "one":     ("One shot", "You get only one dart. It counts x5.", 1),
    "even":    ("Even numbers", "Even numbers and bulls count x2. Odd numbers are taken off your score.", 1),
    "growing": ("Heating up", "Your first dart counts x1, the second x2 and the third x4.", 1),
}


class ChaosCards(Rules):
    kind = "chaos"
    LOW, MISS = 150, 60

    def __init__(self, n, options=None, seed=None):
        self.rng = random.Random(seed)
        self.rounds = rounds_of(options)
        self.points = [0] * n
        self.round = 1
        self.thrown = [None] * n           # what everybody threw in this round (None: not yet)
        self.news = ""                     # what the last card did when its round was over
        deck, before = [], None
        while len(deck) < self.rounds:     # no card twice until all have been used, and never twice in a row
            pack = [c for c, v in CARDS.items() if v[2] <= n]
            self.rng.shuffle(pack)
            if pack[0] == before:
                pack.append(pack.pop(0))
            deck += pack
            before = pack[-1]
        self.deck = deck[:self.rounds]
        if self.deck[0] in ("thief", "swap"):               # nobody leads yet: play it later
            j = next((j for j, c in enumerate(self.deck) if c not in ("thief", "swap")), None)
            if j is None:
                self.deck[0] = "upside"
            else:
                self.deck[0], self.deck[j] = self.deck[j], self.deck[0]

    @property
    def card(self):
        return self.deck[min(self.round, self.rounds) - 1]

    def limit(self, game):
        return 1 if self.card == "one" else 3

    def counts_as(self, n):
        """The number a field counts as, for the cards that move the numbers around."""
        k = NUMBERS.index(n)
        return NUMBERS[(k + 10) % 20] if self.card == "upside" else NUMBERS[-k % 20] if self.card == "mirror" else 21 - n if self.card == "small" else n

    def _dart(self, k, label):
        f, c = field(label), self.card
        if not f:
            return self.MISS if c == "lowest" else 0
        n, m = f
        if n == 25:
            p = {1: 150, 2: 300}[m] if c == "bull" else 25 * m
        else:
            p = self.counts_as(n) * m
        ring = n == 25 or m > 1
        if c == "hand":
            p *= 3
        elif c == "rings":
            p = p * 2 if ring else 0
        elif c == "singles":
            p = 0 if ring else p * 3
        elif c == "one":
            p *= 5
        elif c == "even":
            p = -p if n % 2 and n != 25 else p * 2
        elif c == "growing":
            p *= (1, 2, 4)[min(k, 2)]
        return p * (2 if self.round == self.rounds and c != "lowest" else 1)

    def leader(self):
        """Whom the thief steals from: the one player ahead of all others."""
        top = max(self.points)
        return self.points.index(top) if top > 0 and self.points.count(top) == 1 else None

    def play(self, i, labels):
        """(everybody's points after these darts, the points of every dart, the turn)"""
        pts = list(self.points)
        darts = [self._dart(k, lab) for k, lab in enumerate(labels)]
        total = sum(darts)
        if self.card in ("lowest", "highest"):
            return pts, darts, total                        # settled when the round is over
        lead = self.leader() if self.card == "thief" else None
        if lead is not None and lead != i:
            total = min(total, pts[lead])
            pts[lead] -= total
        pts[i] = max(0, pts[i] + total)
        return pts, darts, total

    def _close(self, pts, thrown):
        """The end of a round: what the card still does. Returns (points, text)."""
        c, twice = self.card, 2 if self.round == self.rounds else 1
        if c == "lowest":
            w = [j for j, t in enumerate(thrown) if t == min(thrown)]
            for j in w:
                pts[j] += self.LOW * twice
            return pts, ("lowest", w, self.LOW * twice)
        if c == "highest":
            w, pot = [j for j, t in enumerate(thrown) if t == max(thrown)], sum(thrown)
            for j in w:
                pts[j] += pot // len(w)
            return pts, ("highest", w, pot // len(w)) if pot else None
        if c == "swap":
            a, b = pts.index(max(pts)), pts.index(min(pts))
            if pts[a] != pts[b]:
                pts[a], pts[b] = pts[b], pts[a]
                return pts, ("swap", [b, a], 0)
        return pts, None

    def _settle(self, i, labels):
        pts, _, total = self.play(i, labels)
        thrown, news = list(self.thrown), None
        thrown[i] = total
        end = all(t is not None for t in thrown)
        if end:
            pts, news = self._close(pts, thrown)
        return pts, thrown, end, news, total

    def done(self, game):
        return self.round >= self.rounds and len(game.turn) >= self.limit(game) and all(t is not None for j, t in enumerate(self.thrown) if j != game.cur)

    def before_end(self, game):
        while self.card == "lowest" and len(game.turn) < 3:       # pulled out early: the missing darts are misses, which count here
            game.turn.append(("Miss", 0))
        self.final = self.card, self.play(game.cur, game.labels)

    def end_turn(self, game):
        i, labels = game.cur, game.labels
        self.points, self.thrown, end, news, total = self._settle(i, labels)
        self.news = ""
        if news:
            who = " and ".join(game.names[j] for j in news[1])
            self.news = {"lowest": f"{who} had the lowest turn: +{news[2]}", "highest": f"{who} take{'s' * (len(news[1]) == 1)} the round: +{news[2]}",
                         "swap": f"{who} swapped points"}[news[0]]
        over = end and self.round >= self.rounds
        if end and not over:
            self.round += 1
            self.thrown = [None] * len(self.points)
        return {"darts": labels, "total": total, "bust": False, "text": f"{total:+d}"}, self.best()[0] if over else None

    def end_event(self, game):
        return ("win", "GAME OVER!", f"{self.points[0]} points") if len(self.points) == 1 else super().end_event(game)

    def event(self, entry, game):
        return ("big", self.news) if self.news else None

    def to_dict(self, game):
        i, n, over = game.cur, len(self.points), game.finished
        c, (pts, darts, total) = self.final if over else (self.card, self.play(i, game.labels))
        name, text, _ = CARDS[c]
        lead = self.leader() if c == "thief" and not over else None
        return {"kind": self.kind, "round": self.round, "rounds": self.rounds, "double": self.round == self.rounds,
                "card": {"id": c, "name": name, "text": text}, "numbers": {k: self.counts_as(k) for k in NUMBERS} if c in ("upside", "mirror", "small") else None,
                "rob": lead if lead != i else None, "darts": darts, "total": total, "news": self.news,
                "end_text": f"{self.points[0]} points after {self.rounds} cards" if n == 1 and over else None,
                "players": [{"pts": (self.points if over else pts)[j], "thrown": total if j == i and game.turn and not over else self.thrown[j]} for j in range(n)]}
