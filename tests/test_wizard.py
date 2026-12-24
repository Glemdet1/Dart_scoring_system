"""Tests for Wizard Duel: python tests/test_wizard.py"""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dartcounter.game import Game, points_from_label
from dartcounter.wizard import ELEMENT, WizardDuel


def _throw(g, *labels, pull=True):
    for lab in labels:
        g.add_dart(lab, points_from_label(lab))
    if pull and g.turn:
        g.end_turn()


def _game(*names):
    g = Game("wizard", True, names)
    for v in g.special.w:
        v["shield"] = 0
    return g


def test_every_quarter_has_five_numbers():
    by = {}
    for n, e in ELEMENT.items():
        by.setdefault(e, set()).add(n)
    assert by == {"fire": {12, 5, 20, 1, 18}, "storm": {4, 13, 6, 10, 15}, "ice": {2, 17, 3, 19, 7}, "nature": {16, 8, 11, 14, 9}}


def test_fire_burns_and_ice_halves_the_next_dart():
    g = _game("A", "B")
    top = g.special.hpmax
    _throw(g, "T20", "19", "Miss")
    b = g.special.w[1]
    assert b["hp"] == top - 79 and b["burn"] == WizardDuel.BURN and b["frozen"] and g.cur == 1
    _throw(g, "20", "20", pull=False)                 # the frozen first dart: 10, then 20
    assert [c["hits"][0]["dmg"] for c in g.to_dict()["special"]["casts"]] == [10, 20]
    g.end_turn()
    assert g.special.w[0]["hp"] == top - 30
    assert g.special.w[1]["hp"] == top - 79 - WizardDuel.BURN and not g.special.w[1]["frozen"]


def test_nature_heals_and_the_rest_becomes_shield():
    g = _game("A", "B")
    g.special.w[0]["hp"] -= 10
    _throw(g, "16", "D8", "Miss")
    a = g.special.w[0]
    assert a["hp"] == g.special.hpmax and a["shield"] == 6 + 16 + 20


def test_storm_goes_through_shields_to_everyone_and_fire_does_not():
    g = _game("A", "B", "C")
    for v in g.special.w:
        v["shield"] = 30
    g.special.new_turn(0)          # (only sets the first shields again)
    top = g.special.hpmax
    _throw(g, "15", "20", "Miss")
    b, c = g.special.w[1:]
    assert b["hp"] == c["hp"] == top - 15 and sorted((b["shield"], c["shield"])) == [10, 30]


def test_the_strongest_rival_is_the_target():
    g = _game("A", "B", "C")
    g.special.w[1]["hp"] -= 50
    g.special.new_turn(0)
    assert g.to_dict()["special"]["target"] == 2
    _throw(g, "Bull 50")
    top = g.special.hpmax                             # (the comet is held back by the first shields, 30 each)
    assert [v["hp"] for v in g.special.w[1:]] == [top - 50 - 45, top - 45]


def test_out_players_are_skipped_and_the_last_one_wins():
    g = _game("A", "B", "C")
    g.special.w[1]["hp"] = 10
    g.special.w[1]["shield"] = 0
    g.special.target = 1
    _throw(g, "20")
    assert g.special.is_out(1) and g.cur == 2 and not g.finished
    assert g.event["kind"] == "big" and "B IS OUT" in g.event["text"]
    _throw(g, "Miss")
    assert g.cur == 0
    g.special.w[2].update(hp=5, shield=0)
    _throw(g, "20", pull=False)                       # over at once
    assert g.finished and g.winner == 0 and g.winners() == [0]
    g.set_dart(0, "Miss")                             # it was a misreading: the duel goes on
    assert not g.finished and g.special.w[2]["hp"] == 5
    json.dumps(g.to_dict())


def test_correction_gives_the_same_as_throwing_it_right():
    a = Game("wizard", True, ["A"])
    b = copy.deepcopy(a)
    _throw(a, "Miss", "T20", "5", pull=False)
    a.set_dart(0, "19"); a.set_dart(2, "D16")
    _throw(b, "19", "T20", "D16", pull=False)
    assert a.to_dict()["special"] == b.to_dict()["special"]
    a.end_turn(); b.end_turn()
    assert a.special.w == b.special.w and a.special.last == b.special.last and len(a.special.last["reply"]) == 3


def test_alone_the_computer_can_win():
    g = Game("wizard", True, ["A"])
    while not g.finished:
        _throw(g, "Miss", "Miss", "Miss", pull=False)
        if not g.finished:
            g.end_turn()
    assert g.winners() == [] and g.event["kind"] == "lose" and g.to_dict()["special"]["round"] == len(g.history[0]) and g.to_dict()["special"]["lost"]
    g.set_dart(2, "T20")                              # corrected: still works, whatever the computer answers
    json.dumps(g.to_dict())
    g.reset(rematch=True)
    assert not g.finished and g.special.w[0]["hp"] == g.special.hpmax


def test_the_blood_moon_ends_long_duels():
    g = _game("A", "B")
    rounds = 0
    while not g.finished:
        _throw(g, "20", "16", "20")
        rounds += 1
    assert rounds < 40


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
