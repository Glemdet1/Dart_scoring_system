"""Chain Reaction, Random Target, Chaos Cards and 9-dart high score: python tests/test_party3.py"""
import copy, json, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dartcounter.chaos import CARDS
from dartcounter.game import Game, points_from_label
from dartcounter.modes import NUMBERS

LABELS = [m + str(n) for n in NUMBERS for m in ("", "D", "T")] + ["25", "Bull 50", "Miss"]


def _game(kind, n=2, **o):
    g = Game(); g.configure(kind, True, ["Ann", "Bo", "Cy", "Di"][:n], o)
    return g


def _throw(g, *labels, pull=False):
    for lab in labels: g.add_dart(lab, points_from_label(lab))
    if pull and not g.finished: g.end_turn()


def _sp(g): return json.loads(json.dumps(g.to_dict()))["special"]


# ---- Chain Reaction
def _chain(charge, n=2, **o):
    g = _game("chain", n, **o); g.special.charge = list(charge); g.special.lucky = [0, 1, 2, 3, 4]
    return g


def test_chain_one_explosion_and_a_long_chain():
    c = [0] * 20
    g = _chain(c); _throw(g, "20", "D20"); s = _sp(g)
    assert [d["count"] for d in s["darts"]] == [0, 1] and s["darts"][1]["pts"] == 10 and s["charge"][0] == 0 and s["charge"][1] == 1 == s["charge"][19]
    c[0:5] = [2] * 5                                    # 20 1 18 4 13 are nearly full
    g = _chain(c); _throw(g, "20"); s = _sp(g)
    assert s["darts"][0]["waves"][:3] == [[20], [1], [18]] and s["darts"][0]["count"] >= 5
    n = s["darts"][0]["count"]
    assert s["darts"][0]["pts"] == sum(10 * min(10, k) for k in range(1, n + 1)) == s["players"][0]["pts"] and s["players"][0]["best"] == n


def test_chain_bulls_and_the_whole_board():
    g = _chain([0] * 20); _throw(g, "25", "Bull 50")
    s = _sp(g); assert s["charge"] == [2] * 5 + [1] * 15 and not s["darts"][0]["waves"]
    g = _chain([2] * 20); _throw(g, "Bull 50"); s = _sp(g)
    assert len(s["darts"][0]["waves"][0]) == 20 and s["darts"][0]["count"] >= 20 and max(s["charge"]) < 3
    r = random.Random(2)
    for _ in range(300):                                # always comes to rest
        g = _chain([r.randrange(3) for _ in range(20)]); _throw(g, *[r.choice(LABELS) for _ in range(3)])
        assert max(_sp(g)["charge"]) < 3 and min(_sp(g)["charge"]) >= 0


def test_chain_rounds_end_and_tie():
    g = _chain([0] * 20, len="2")
    for _ in range(3): _throw(g, "Miss", "Miss", "Miss", pull=True); g.special.charge = [0] * 20
    assert not g.finished
    _throw(g, "T20", "Miss", "Miss")
    s = _sp(g)
    assert g.finished and g.winner == 1 and s["darts"][0]["count"] == 1 and s["start"] == [0] * 20
    g.set_dart(0, "Miss"); assert g.finished and g.event["text"] == "IT'S A TIE!"


# ---- Random Target
def _target(what, n=1, **o):
    g = _game("target", n, **o); g.special.targets = [what] * g.special.rounds; return g


def test_target_points():
    for what, labels, pts in (("20", ("20", "D20", "T20"), [10, 20, 80]), ("20", ("20", "Miss", "5"), [10, 0, 0]), ("D", ("D3", "3", "Bull 50"), [30, 0, 30]),
                              ("T", ("T1", "T20", "T7"), [50, 50, 100]), ("Bull", ("25", "Bull 50", "20"), [50, 50, 0])):
        g = _target(what, 2); _throw(g, *labels); s = _sp(g); assert s["darts"] == pts and s["total"] == sum(pts), (what, labels, s["darts"])
    from dartcounter.target import color_of
    assert [color_of(l) for l in ("20", "D20", "T1", "1", "25", "Bull 50", "Miss")] == ["black", "red", "green", "white", "green", "red", None]
    g = _target("Colors", 2); _throw(g, "20", "20", "T20"); assert _sp(g)["darts"] == [20, 0, 20] and _sp(g)["colors"] == ["black", "red"]
    g.set_dart(1, "25"); assert _sp(g)["darts"] == [20, 20, 60] and _sp(g)["colors"] == ["green", "black", "red"]; g.end_turn(); assert g.scores == [100, 0]


def test_target_list():
    for seed in range(200):
        from dartcounter.target import RandomTarget
        t = RandomTarget(2, {"len": 15}, seed).targets; assert len(t) == 15 and all(a != b for a, b in zip(t, t[1:])) and all(x in ("D", "T", "Bull", "Colors") or 1 <= int(x) <= 20 for x in t)
    g = _game("target", 2, len="5"); first = _sp(g)["target"]; _throw(g, "1", "1", "1", pull=True); assert _sp(g)["target"] == first and _sp(g)["round"] == 1      # the same one for everybody
    _throw(g, "1", "1", "1", pull=True); assert _sp(g)["round"] == 2 and "targets" not in _sp(g)


def test_nine_darts():
    g = _game("nine", 1)
    for labels in (("T20", "T20", "T20"), ("20", "Miss", "Bull 50")): _throw(g, *labels, pull=True)
    assert g.scores == [250] and _sp(g)["players"][0]["thrown"] == 6 and not g.finished
    _throw(g, "1", "1"); assert _sp(g)["players"][0] == {"score": 252, "thrown": 8}; _throw(g, "D3"); assert g.finished and g.scores == [258] and _sp(g)["players"][0]["thrown"] == 9 and _sp(g)["end_text"] == "258 points with 9 darts"
    assert _sp(_game("nine", 2)).get("end_text") is None


# ---- Chaos Cards
def _chaos(card, n=2, rnd=2, rounds=8):
    g = _game("chaos", n, len=str(rounds)); g.special.deck = [card] * rounds; g.special.round = rnd
    return g


def _pts(card, *labels, n=1, rnd=2, rounds=8):
    g = _chaos(card, n, rnd, rounds); _throw(g, *labels); return _sp(g)["darts"]


def test_chaos_cards_that_change_the_darts():
    assert _pts("hand", "T20", "5") == [180, 15]
    assert _pts("upside", "20", "T3", "6") == [3, 60, 11] and _pts("mirror", "20", "1", "D3") == [20, 5, 6]
    assert _pts("small", "1", "T20", "25") == [20, 3, 25] and _pts("rings", "20", "D20", "25") == [0, 80, 50]
    assert _pts("singles", "20", "T20", "25") == [60, 0, 0] and _pts("bull", "25", "Bull 50", "7") == [150, 300, 7]
    assert _pts("even", "20", "T19", "Bull 50") == [40, -57, 100] and _pts("growing", "20", "20", "20") == [20, 40, 80]
    assert _pts("growing", "20", "20", "20", rnd=8) == [40, 80, 160]                      # the last round counts double
    g = _chaos("one"); assert g.turn_limit == 1; _throw(g, "T20", "20"); assert _sp(g)["darts"] == [300]
    g = _chaos("even"); _throw(g, "T19", pull=True); assert g.scores[0] == 0               # never below zero
    s = _sp(_chaos("upside")); assert s["numbers"]["20"] == 3 and s["numbers"]["6"] == 11
    s = _sp(_chaos("mirror")); assert sorted(s["numbers"].values()) == sorted(NUMBERS)


def test_chaos_robbery():
    g = _chaos("thief"); g.special.points = [50, 100]; assert _sp(g)["rob"] == 1
    _throw(g, "T20", "T20"); s = _sp(g); assert [p["pts"] for p in s["players"]] == [150, 0]          # no more than there is
    g.end_turn(); assert g.scores == [150, 0] and _sp(g)["rob"] == 0
    _throw(g, "20", pull=True); assert g.scores == [130, 20]


def test_chaos_cards_at_the_end_of_the_round():
    g = _chaos("lowest"); _throw(g, "1", "1", "1", pull=True); _throw(g, "2", "Miss", "2", pull=True)
    assert g.scores == [150, 0] and "Ann had the lowest turn: +150" == g.event["text"] and _sp(g)["round"] == 3
    g = _chaos("highest"); _throw(g, "20", pull=True); assert g.scores == [0, 0]
    _throw(g, "19", "T1", pull=True); assert g.scores == [0, 42]
    g = _chaos("swap", 3); g.special.points = [10, 200, 90]
    for _ in range(3): _throw(g, "Miss", pull=True)
    assert g.scores == [200, 10, 90] and g.event["text"] == "Ann and Bo swapped points"


def test_chaos_decks():
    for n in (1, 2, 4):
        for rounds in (1, 4, 8, 12, 20):
            for _ in range(60):
                d = _game("chaos", n, len=str(rounds)).special.deck
                assert len(d) == rounds and all(CARDS[c][2] <= n for c in d) and all(a != b for a, b in zip(d, d[1:])) and d[0] not in ("thief", "swap")


# ---- all three
def _play(kind, seed):
    r = random.Random(seed); n = r.randrange(1, 5); g = _game(kind, n, len=str(r.choice((1, 2, 6)))); g.special.rng.seed(seed); steps = 0
    while not g.finished:
        steps += 1; assert steps < 2000
        what = r.random()
        if what < .72: _throw(g, r.choice(LABELS))
        elif what < .82: g.set_dart(r.randrange(4), r.choice(LABELS))
        elif what < .86: g.undo()
        elif len(g.turn) >= r.choice((1, 3)): g.end_turn()
        s = _sp(g); assert len(s["players"]) == n
    assert g.scores[g.winner] == max(g.scores) and [p.get("pts", p.get("bank")) for p in s["players"]] == g.scores
    before = _sp(g); k = len(before["darts"]) - 1; lab = before["darts"][k]["label"] if kind == "chain" else None
    if lab:                                             # a wrong tap after the end, put right again, changes nothing
        score = list(g.scores); g.set_dart(k, "Miss" if lab != "Miss" else "7"); g.set_dart(k, lab)
        assert g.finished and g.scores == score, (kind, seed)
    g.reset(rematch=True); assert g.scores == [0] * n and not g.finished


def test_random_games():
    for kind in ("chain", "target", "chaos"):
        for seed in range(150): _play(kind, seed)


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
