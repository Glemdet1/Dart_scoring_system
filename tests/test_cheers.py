"""Cheers, the drinking game: python tests/test_cheers.py"""
import copy, json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dartcounter.game import Game, points_from_label
from dartcounter.leaderboard import key_of
from dartcounter.modes import NUMBERS

LABELS = [m + str(n) for n in NUMBERS for m in ("", "D", "T")] + ["25", "Bull 50", "Miss"]


def _game(n=2, **k):
    g = Game(); g.configure("cheers", True, ["Ann", "Bo", "Cy", "Di"][:n], {"len": k.pop("len", 8)})
    for a, b in k.items(): setattr(g.special, a, b)
    return g


def _throw(g, *labels, pull=False):
    for lab in labels: g.add_dart(lab, points_from_label(lab))
    if pull and not g.finished: g.end_turn()


def _sp(g): return json.loads(json.dumps(g.to_dict()))["special"]


def test_beat_the_score_and_the_glass_grows():
    g = _game()
    assert (_sp(g)["target"], _sp(g)["way"], _sp(g)["glass"]) == (26, "higher", 1)
    _throw(g, "20", "5"); assert _sp(g)["state"] == "open"
    _throw(g, "1"); assert _sp(g)["state"] == "drink"                      # 26 is not more than 26
    g.set_dart(2, "2"); assert _sp(g)["state"] == "safe"                   # corrected: 27 is
    g.end_turn(); s = _sp(g)
    assert (s["target"], s["glass"], g.scores, g.cur) == (27, 2, [0, 0], 1)
    for _ in range(9): g.special.way, g.special.target = "higher", 5; _throw(g, "6", "1", "1", pull=True)
    assert g.special.glass == 5                                            # and never holds more than 5


def test_not_beaten_you_drink_it_all():
    g = _game(glass=4, target=50)
    _throw(g, "20", "20", "5"); s = _sp(g)
    assert s["state"] == "drink" and s["players"] == [{"sips": 4, "more": 4}, {"sips": 0, "more": 0}] and g.scores == [0, 0]
    g.end_turn(); s = _sp(g)
    assert g.scores == [4, 0] and s["glass"] == 1 and s["target"] == 45 and g.event["text"] == "Cheers, Ann!"


def test_lower():
    g = _game(way="lower", target=40, glass=3)
    _throw(g, "20", "5"); assert _sp(g)["state"] == "open"
    _throw(g, "Miss"); s = _sp(g)                                          # a miss counts as 25 and costs a sip
    assert s["total"] == 50 and s["state"] == "drink" and s["players"][0]["sips"] == 1 + 3
    g.set_dart(2, "1"); assert _sp(g)["state"] == "safe" and _sp(g)["total"] == 26
    g = _game(way="lower", target=40); _throw(g, "20", "20"); assert _sp(g)["state"] == "drink"      # it can only get worse
    g = _game(way="lower", target=40); _throw(g, "1", pull=True)           # darts not thrown are misses, but cost no sips
    assert g.scores == [1, 0] and g.special.target == 51
    ways = {t: {g.special._next_way(t) for _ in range(60)} for t in range(181)}
    assert all(w == ({"higher", "lower"} if 20 <= t <= 60 else {"higher"}) for t, w in ways.items())


def test_who_gets_the_sips():
    g = _game(4, sips=[0, 3, 1, 1], target=0)
    _throw(g, "D1", "T2", "Miss"); s = _sp(g)
    assert [d["to"] for d in s["darts"]] == [[2], [3], [0]] and [p["sips"] for p in s["players"]] == [1, 3, 2, 3]
    g = _game(3, target=0); _throw(g, "25", "Bull 50", "5"); assert [p["sips"] for p in _sp(g)["players"]] == [0, 3, 3]


def test_the_end_and_a_corrected_last_dart():
    g = _game(len=1, target=0); g.special.rng.random = lambda: .99
    _throw(g, "5", "5", "5", pull=True); assert not g.finished
    g.special.way = "higher"
    _throw(g, "20", "1", "1")
    assert g.finished and g.event["text"] == "IT'S A TIE!" and g.winners() == [0, 1] and _sp(g)["state"] == "safe"
    g.set_dart(2, "D3"); assert g.finished and g.winner == 1 and g.event["text"] == "WINNER!" and g.scores == [1, 0]
    g.set_dart(0, "Miss"); assert g.scores == [1, 3] and g.winner == 0 and _sp(g)["state"] == "drink"      # 0 + 1 + 6 is not more than 15
    assert key_of(g) is None


def test_random_games():
    r = random.Random(5)
    for k in range(200):
        g = _game(2 + k % 3, len=r.choice((5, 8)))
        while not g.finished:
            before = list(g.scores)
            for _ in range(r.choice((1, 3, 3, 3))):
                if g.finished: break
                lab = r.choice(LABELS); g.add_dart(lab, points_from_label(lab)); s = _sp(g)
                assert s["state"] in ("open", "safe", "drink") and 1 <= s["glass"] <= 5
            if not g.finished:
                live = [p["sips"] for p in _sp(g)["players"]]; twin = copy.deepcopy(g)
                g.end_turn(); assert len(twin.turn) < 3 or g.scores == live
                assert all(b >= a for a, b in zip(before, g.scores))
        assert g.winners() == [j for j, x in enumerate(g.scores) if x == min(g.scores)]


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
