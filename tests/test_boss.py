"""Boss Fight: python tests/test_boss.py"""
import copy, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dartcounter.boss import BLOCKS, FLAT, LEVELS, NUMBERS, BossFight
from dartcounter.game import Game, points_from_label


def _game(n=1, level="normal"):
    g = Game()
    g.configure("boss", True, "ABCD"[:n], {"level": level})
    b = g.special
    b.weak, b.block, b.attack = [5, 20, 1], [17, 3], {"name": "Stomp", "hearts": 1, "rage": False}
    return g


def _throw(g, *labels, pull=True):
    for lab in labels:
        g.add_dart(lab, points_from_label(lab))
    if pull and g.turn:
        g.end_turn()


def test_damage_weak_spot_and_block():
    g = _game()
    full, hearts = g.special.hp, g.special.hearts
    _throw(g, "T20", "3", "Miss", pull=False)
    d = g.to_dict()["special"]
    assert [x["dmg"] for x in d["darts"]] == [2 * (60 + FLAT), 3 + FLAT, 0]
    assert d["darts"][0]["weak"] and d["darts"][1]["block"] and d["blocked"]
    assert g.special.hp == full                         # nothing is settled before the turn is over
    g.end_turn()
    assert g.special.hp == full - d["turn_damage"] and g.special.hearts == hearts and g.scores == [d["turn_damage"]]


def test_an_attack_that_is_not_blocked_costs_hearts_and_a_bull_heals():
    g = _game(2)
    n = g.special.hearts
    _throw(g, "9", "9", "9")
    assert g.special.hearts == n - 1 and g.special.last["hurt"] == 1 and g.cur == 1
    g.special.block, g.special.attack = [17, 3], {"name": "Meteor", "hearts": 2, "rage": False}
    _throw(g, "9", "Bull 50", "9", pull=False)
    d = g.to_dict()["special"]
    assert d["hearts"] == n and not d["blocked"]
    for good in ("3", "D9"):                                                # one blue hit is enough, and so is any double
        g.set_dart(2, good)
        assert g.to_dict()["special"]["blocked"]


def test_a_furious_attack_needs_a_treble():
    g = _game(2)
    g.special.attack = {"name": "Stomp", "hearts": 1, "rage": True}
    _throw(g, "3", "D3", "9", pull=False)
    assert not g.to_dict()["special"]["blocked"]
    g.set_dart(2, "T9")
    d = g.to_dict()["special"]
    assert d["blocked"] and [x["block"] for x in d["darts"]] == [False, False, True]
    g.special.hp = 30                                                       # a bar breaks: furious on the turn after it
    g.end_turn()
    assert g.special.phase == 2 and g.special.last["stunned"] and g.special.attack["rage"]
    seen = [True]
    for _ in range(60):
        g.special.hearts, g.special.hp = 7, g.special.hp_max
        g.special.turns = g.special.began + 1        # (a very long fight gets harder until it is over, and then nothing changes any more)
        _throw(g, "Miss", "Miss", "Miss")
        seen.append(g.special.attack["rage"])
    assert 1 <= sum(seen) <= 15 and not any(a and b for a, b in zip(seen, seen[1:]))       # rare, and never two in a row


def test_the_last_bar_always_costs_two_hearts():
    from dartcounter.boss import ATTACKS
    assert {h for p in (1, 2) for _, h in ATTACKS[p]} == {1} and {h for _, h in ATTACKS[3]} == {2}


def test_correction_gives_the_same_as_throwing_it_right():
    a = _game(); b = copy.deepcopy(a)
    _throw(a, "Miss", "T5", "17", pull=False)
    a.set_dart(0, "D20"); a.set_dart(2, "25")
    _throw(b, "D20", "T5", "25", pull=False)
    assert a.to_dict()["special"] == b.to_dict()["special"]


def test_a_new_health_bar_stuns_and_adapts():
    for turns, tougher in ((0, True), (8, False)):
        g = _game()
        s = g.special
        s.turns, s.hp, old = turns, 30, s.power
        _throw(g, "20", "9", pull=False)
        d = g.to_dict()["special"]
        assert d["phase"] == 2 and d["stunned"] and d["darts"][0]["broke"] and d["hp"] == d["hp_max"] - 9 - FLAT
        g.end_turn()
        assert (s.power > old) == tougher and s.last["hurt"] == 0


def test_win_loss_and_taking_them_back():
    g = _game(2)
    g.special.phase, g.special.hp = 3, 60
    _throw(g, "9", "T20", pull=False)
    assert g.finished and g.event["kind"] == "win" and g.winners() == [0, 1]
    assert json.dumps(g.to_dict()) and g.to_dict()["special"]["won"] is True and g.turn_limit >= 0
    g.set_dart(1, "Miss")
    assert not g.finished and g.to_dict()["special"]["won"] is None
    g = _game()
    g.special.hearts = 1
    _throw(g, "9", "9", pull=False)
    assert not g.finished and g.to_dict()["special"]["darts"][0]["dmg"] == 2 * (9 + FLAT)      # the last heart
    _throw(g, "Miss", pull=False)
    d = g.to_dict()
    assert g.finished and g.event["kind"] == "lose" and d["special"]["won"] is False and d["special"]["hearts"] == 0
    g.set_dart(2, "3")                                  # it was a block after all
    assert not g.finished and g.to_dict()["special"]["blocked"]
    g.end_turn()
    assert g.special.hearts == 1 and not g.finished
    g.reset(rematch=True)
    assert g.special.won is None and g.scores == [0]


def test_orange_and_blue_never_overlap():
    for level in LEVELS:
        b = BossFight(3, {"level": level}, seed=2)
        for k in range(900):
            b.power, b.phase = .4 + k % 27 / 10, 1 + k % 3
            b.new_turn(0)
            assert len(b.weak) == 3 and not set(b.weak) & set(b.block) and set(b.block) <= set(NUMBERS)
            assert any(len(b.block) in wide for _, wide in BLOCKS)
    for bad in (None, {}, {"level": "x"}, {"level": ["easy"]}):
        assert BossFight(1, bad).level == "normal"


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
