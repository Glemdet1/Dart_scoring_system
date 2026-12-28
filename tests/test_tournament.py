"""Tournaments: the plan, the tables, and a whole one through the program.   python tests/test_tournament.py"""
import os, random, sys
from itertools import combinations
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dartcounter import Game
from dartcounter.tournament import Tournament, round_robin
from tests.test_legs import OTHER, SPOT, Match

NAMES = ["Anna", "Bo", "Carl", "Dina", "Emil", "Freja", "Gus", "Hans"]


def play_all(t, rng):
    """Play it to the end by chance: the losers' numbers."""
    out = []
    while t.now is not None:
        a, b = t.players; won = [2, rng.randrange(2)]; assert a != b and None not in (a, b)
        if rng.random() < .5: won.reverse()
        out.append((t.matches[t.now]["stage"], a, b, b if won[0] > won[1] else a))
        t.result(won, [(501, 20), (400, 21)]); t.to_dict()
    return out


def test_round_robin():
    for n in range(2, 9):
        plan = round_robin(range(n))
        assert sorted(tuple(sorted(m)) for m in plan) == list(combinations(range(n), 2))


def test_every_size_has_a_winner():
    for seed in range(20):
        for n in range(3, 9):
            for kind in ("group", "knockout"):
                rng = random.Random(seed); t = Tournament(NAMES[:n], kind, rng); done = play_all(t, rng)
                assert t.winner is not None and done[-1][0] == "Final" and t.winner != done[-1][3]
                if t.kind == "knockout":       # one match less than players, and everybody but the winner loses once
                    assert n > 3 and len(done) == n - 1 and sorted(m[3] for m in done) == [p for p in range(n) if p != t.winner]
                else:
                    sizes = [len(g) for g in t.groups]
                    assert sum(sizes) == n and len(done) == sum(k * (k - 1) // 2 for k in sizes) + (1 if n < 6 else 3)
                    first = [t.table(g)[k]["player"] for g in range(len(t.groups)) for k in (0, 1)]
                    assert {p for s, a, b, _ in done if not s.startswith("Group") for p in (a, b)} == set(first)


def test_the_table():
    t = Tournament(NAMES[:3], "group", random.Random(1))
    for _ in range(3):
        a, b = t.players
        t.result([2, 0] if a < b else [0, 2], [(501, 15), (300, 15)] if a < b else [(300, 15), (501, 15)])
    rows = t.table(0)
    assert [(r["player"], r["won"], r["legs"], r["avg"]) for r in rows] == [(0, 2, [4, 0], 100.2), (1, 1, [2, 2], 80.1), (2, 0, [0, 4], 60.0)]
    assert t.is_final and t.players == [0, 1]
    # equal wins: the legs decide
    t = Tournament(NAMES[:3], "group", random.Random(1)); beats = {(0, 1): [2, 0], (1, 2): [2, 1], (0, 2): [1, 2]}
    assert t.to_dict()["matches"][-1]["open"] == ["1st of the group", "2nd of the group"]
    while not t.is_final:
        a, b = t.players; t.result(beats[a, b] if a < b else beats[b, a][::-1], [(1, 3), (1, 3)])
    assert [r["player"] for r in t.table(0)] == [0, 2, 1]


def test_through_the_program():
    r = Match(); g = r.game
    r.press("new", tournament=True, mode="501", names=NAMES[:4], options={"legs": 1, "format": "knockout", "bot": 3, "start": "order"})
    whole = g.match_id
    assert g.hold and len(g.names) == 2 and g.bot is None and g.to_dict()["tour"]["stage"] == "Semi-final"
    r.show(OTHER, seconds=4); assert not g.turn             # nobody plays yet
    for a in (dict(kind="set", index=0, label="T20"), dict(kind="miss"), dict(kind="undo"), dict(kind="next"), dict(kind="rematch")):
        r.press(**a); assert not g.turn and not any(g.history) and g.hold
    r.press("match"); r.press("match"); assert not g.hold
    r.show(OTHER, seconds=3); assert not g.turn             # that dart has to come out first
    r.show(seconds=2); r.win(); assert g.goes_on and "match" in g.event["who"]
    r.press("set", index=0, label="20"); assert not g.finished; r.press("set", index=0, label="D20")
    r.show(SPOT, seconds=12); assert not g.hold             # the darts are still in the board
    r.show(seconds=12); assert g.hold and not g.finished and g.tour.now == 1 and g.match_id == whole
    r.press("match"); r.win(); r.press("rematch"); r.press("rematch"); assert g.hold and g.tour.is_final
    finalists = list(g.names); r.press("match"); r.show(seconds=2); r.win(); r.show(seconds=12)
    d = g.to_dict()["tour"]
    assert g.hold and g.finished and d["now"] is None and d["names"][d["winner"]] == finalists[0] and g.event["who"] == finalists[0]
    before = list(g.legs); r.press("undo"); r.press("match"); r.show(seconds=20); assert g.hold and g.legs == before and g.finished
    r.press("rematch"); assert g.hold and not g.finished and g.tour.now == 0 and g.match_id != whole and len(g.tour.names) == 4
    r.press("new", mode="501", names=["A", "B"]); assert g.tour is None and not g.hold and g.to_dict()["tour"] is None


def test_who_starts_and_wrong_numbers():
    r = Match(); g = r.game
    r.press("new", tournament=True, mode="301", names=NAMES[:3], options={"legs": 2, "format": "knockout", "start": "bull"})
    assert g.tour.kind == "group" and not g.bull; r.press("match"); assert g.bull and g.to_win == 2
    for names in (NAMES[:2], NAMES + ["Ida"]):
        try: Game().tournament("501", True, names); raise SystemExit("this should not work")
        except ValueError: pass


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
