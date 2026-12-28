"""A tournament of 501 (or 301, 701) for 3 to 8 players: who plays whom, the tables and the winner.

Knockout: lose a match and you are out. With 5 to 7 players some go straight to the next round.
Group: everybody plays everybody, and the best two play the final. From 6 players on there are two groups, and the best two of
each play semi-finals.

A match is between two "places": ("player", 3), ("winner", 0) = of match 0, or ("group", 1, 0) = the best of the second group.
A place gets its player when the matches before it have been played."""
import random

MIN_PLAYERS, MAX_PLAYERS = 3, 8
SEEDS = {4: (0, 3, 1, 2), 8: (0, 7, 3, 4, 1, 6, 2, 5)}      # places in the bracket: the ones who skip a round are spread out
ROUNDS = {4: "Quarter-final", 2: "Semi-final", 1: "Final"}


def round_robin(players):
    """Everybody against everybody, so that nobody has to wait long: [(a, b), ...]."""
    ring = list(players) + [None] * (len(players) % 2)
    out = []
    for r in range(len(ring) - 1):
        for k in range(len(ring) // 2):
            a, b = ring[k], ring[-1 - k]
            if a is not None and b is not None:
                out.append((a, b) if (r + k) % 2 == 0 else (b, a))      # (the first one starts, if nothing else decides that)
        ring = [ring[0], ring[-1]] + ring[1:-1]
    return out


class Tournament:
    def __init__(self, names, kind="group", rng=random):
        if not MIN_PLAYERS <= len(names) <= MAX_PLAYERS:
            raise ValueError(f"a tournament needs {MIN_PLAYERS} to {MAX_PLAYERS} players")
        self.names = list(names)
        self.kind = "knockout" if kind == "knockout" and len(names) > 3 else "group"
        self.groups, self.matches = [], []         # a match: {"stage", "places": (a, b), "won": legs of both, "thrown": points and darts}
        draw = list(range(len(names)))
        rng.shuffle(draw)
        if self.kind == "knockout":
            size = 4 if len(draw) == 4 else 8
            self._bracket([("player", draw[k]) if k < len(draw) else None for k in SEEDS[size]])
            return
        self.groups = [draw] if len(draw) < 6 else [sorted(draw[0::2]), sorted(draw[1::2])]
        plans = [round_robin(g) for g in self.groups]
        for k in range(max(map(len, plans))):       # (the two groups take turns)
            for g, plan in enumerate(plans):
                if k < len(plan):
                    self._add("Group" if len(plans) == 1 else f"Group {'AB'[g]}", *[("player", p) for p in plan[k]])
        self._bracket([("group", 0, 0), ("group", 0, 1)] if len(plans) == 1 else
                      [("group", 0, 0), ("group", 1, 1), ("group", 1, 0), ("group", 0, 1)])

    def _add(self, stage, a, b):
        self.matches.append({"stage": stage, "places": (a, b), "won": None, "thrown": None})
        return "winner", len(self.matches) - 1

    def _bracket(self, places):
        """The rounds from here to the final. None: nobody, so the other one skips this round."""
        while len(places) > 1:
            pairs = list(zip(places[0::2], places[1::2]))
            places = [a if b is None else b if a is None else self._add(ROUNDS[len(pairs)], a, b) for a, b in pairs]

    # -- who is where
    def player(self, place):
        """The number of the player in this place, or None as long as it is open."""
        if place[0] == "player":
            return place[1]
        if place[0] == "winner":
            m = self.matches[place[1]]
            return None if not m["won"] else self.player(m["places"][m["won"][1] > m["won"][0]])
        members = self.groups[place[1]]
        if any(not m["won"] for m in self.matches if self._in_group(m, members)):
            return None
        return self.table(place[1])[place[2]]["player"]

    @staticmethod
    def _in_group(match, members):
        return all(p[0] == "player" and p[1] in members for p in match["places"])

    def table(self, group):
        """The players of a group, the best first: most matches won, then legs won minus lost, legs won, and the average."""
        rows = {p: {"player": p, "played": 0, "won": 0, "legs": [0, 0], "avg": None, "points": 0, "darts": 0} for p in self.groups[group]}
        for m in self.matches:
            if m["won"] and self._in_group(m, rows):
                for side, (_, p) in enumerate(m["places"]):
                    r, mine, other = rows[p], m["won"][side], m["won"][1 - side]
                    r["played"] += 1
                    r["won"] += mine > other
                    r["legs"] = [r["legs"][0] + mine, r["legs"][1] + other]
                    r["points"] += m["thrown"][side][0]
                    r["darts"] += m["thrown"][side][1]
        for r in rows.values():
            points, darts = r.pop("points"), r.pop("darts")
            r["avg"] = round(3 * points / darts, 1) if darts else None
        return sorted(rows.values(), key=lambda r: (-r["won"], r["legs"][1] - r["legs"][0], -r["legs"][0], -(r["avg"] or 0)))

    # -- the match that is played now
    @property
    def now(self):
        """The number of the next match (or the one being played), None when the tournament is over."""
        return next((k for k, m in enumerate(self.matches) if not m["won"]), None)

    @property
    def players(self):
        """The two players of that match."""
        return [self.player(p) for p in self.matches[self.now]["places"]]

    @property
    def is_final(self):
        return self.now == len(self.matches) - 1

    @property
    def winner(self):
        return self.player(("winner", len(self.matches) - 1))

    def result(self, won, thrown):
        """That match is over: the legs of both players, and their points and darts."""
        self.matches[self.now].update(won=list(won), thrown=[list(t) for t in thrown])

    def _called(self, place):
        """What an open place is called."""
        if place[0] == "group":
            return ("1st" if place[2] == 0 else "2nd") + (f" of group {'AB'[place[1]]}" if len(self.groups) > 1 else " of the group")
        m = self.matches[place[1]]
        same = [k for k, x in enumerate(self.matches) if x["stage"] == m["stage"]]
        return f"Winner of {m['stage'].lower()}" + (f" {same.index(place[1]) + 1}" if len(same) > 1 else "")

    def to_dict(self):
        return {"kind": self.kind, "names": self.names, "now": self.now, "winner": self.winner,
                "stage": None if self.now is None else self.matches[self.now]["stage"],
                "groups": [self.table(g) for g in range(len(self.groups))],
                "matches": [{"stage": m["stage"], "won": m["won"], "players": [self.player(p) for p in m["places"]],
                             "open": [None if self.player(p) is not None else self._called(p) for p in m["places"]]}
                            for m in self.matches]}
