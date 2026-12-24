"""Battleships: python tests/test_ships.py"""
import copy, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dartcounter.game import Game, points_from_label
from dartcounter.server import handle_action
from dartcounter.ships import NUMBERS, Battleships


def _game(a=(20, 5, 7), b=(1, 19, 4), options=None):
    g = Game()
    g.configure("ships", True, ["Ann", "Bo"], options)
    if a:
        assert g.hide_ships(0, list(a)) and g.hide_ships(1, list(b))
    return g


def _throw(g, *labels, pull=True):
    for lab in labels:
        g.add_dart(lab, points_from_label(lab))
    if pull and g.turn:
        g.end_turn()


def _sp(g):
    return json.loads(json.dumps(g.to_dict()))["special"]


def test_nobody_can_throw_or_see_anything_while_the_ships_are_hidden():
    g = _game(a=None)
    g.start_event()
    assert g.event["text"] == "HIDE YOUR SHIPS" and g.turn_limit == 0 and not g.to_dict()["complete"]
    g.add_dart("T20", 60)
    assert not g.turn and not g.set_dart(0, "20") and not g.turn
    g.undo(); g.end_turn()
    for bad in (None, [], [1, 2], [1, 1, 2], [1, 2, 21], [1, 2, "3"], [1, 2, True], [1, 2, 3, 4], {"a": 1}):
        assert not g.hide_ships(0, bad)
    for who in (-1, 2, "0", None):
        assert not g.hide_ships(who, [1, 2, 3])
    assert g.hide_ships(0, [17, 13, 11]) and g.hide_ships(0, [17, 13, 12])        # (moved)
    d = _sp(g)
    assert [s["ready"] for s in d["seas"]] == [True, False] and d["hiding"] and d["darts"] == []
    assert g.hide_ships(1, [1, 2, 3]) and g.event["text"] == "GAME ON" and g.turn_limit == 3
    assert not g.hide_ships(0, [1, 2, 3])                                         # too late


def test_the_ships_stay_secret_until_they_are_found():
    g = _game()
    for s in _sp(g)["seas"]:
        assert s == {"ready": True, "open": [], "sunk": [], "left": 3, "rest": []}
    _throw(g, "1", "2", pull=False)
    s = _sp(g)["seas"][1]
    assert s["open"] == [1, 2] and s["sunk"] == [1] and s["left"] == 2 and s["rest"] == []


def test_single_double_treble():
    g = _game()
    _throw(g, "T20", "D3", "19", pull=False)
    d = _sp(g)["darts"]
    assert d[0]["opened"] == [20, 5, 1] and d[0]["sunk"] == [1]
    assert d[1]["opened"] == [3, 19] and d[1]["sunk"] == [19]                     # clockwise
    assert d[2] == {"label": "19", "aim": [19], "opened": [], "sunk": []}         # already water
    g = _game()
    _throw(g, "19", "D3", "T3", pull=False)
    d = _sp(g)["darts"]
    assert d[1]["opened"] == [3, 17]                    # 19 is open already, so the double takes the other side
    assert d[2]["aim"] == [3, 17, 19] and d[2]["opened"] == []
    assert Battleships(2)._aim("D5", [], []) == [5, 20] and Battleships(2)._aim("T20", [], []) == [20, 5, 1]


def test_bulls_open_random_closed_numbers_and_repeat():
    g = _game()
    order = [k for k in g.special.stray[1] if k != 6]
    _throw(g, "6", "25", "Miss", pull=False)
    d = _sp(g)["darts"]
    assert d[1]["opened"] == order[:1] and d[2]["aim"] == []
    g.set_dart(1, "Bull 50")
    assert _sp(g)["darts"][1]["opened"] == order[:2]
    g.set_dart(1, "25")
    assert _sp(g)["darts"][1]["opened"] == order[:1]


def test_correction_gives_the_same_as_throwing_it_right():
    a = _game(b=(12, 3, 4)); b = copy.deepcopy(a)        # (the wrong darts T1 and 17 show no ship)
    _throw(a, "T1", "7", "17", pull=False); a.set_dart(0, "D9"); a.set_dart(2, "25")
    _throw(b, "D9", "7", "25", pull=False)
    assert _sp(a) == _sp(b)
    a.end_turn(); b.end_turn()
    assert _sp(a) == _sp(b) and a.cur == 1


def test_turns_hit_the_other_players_water():
    g = _game()
    _throw(g, "20", "5", "Miss")
    _throw(g, "20", "5", "Miss", pull=False)
    s = _sp(g)["seas"]
    assert s[1]["sunk"] == [] and s[0]["sunk"] == [20, 5] and g.special.target(1) == 0
    g.end_turn()
    assert g.scores == [0, 2] and g.event["text"] == "2 SHIPS SUNK!" and g.history[0][0]["text"] == "no ship"


def test_the_last_ship_ends_the_game_at_once_and_can_be_taken_back():
    g = _game()
    _throw(g, "T1", "4", "Miss")
    assert g.scores[0] == 2
    _throw(g, "Miss", "Miss", "Miss")
    _throw(g, "2", "19", pull=False)
    d = _sp(g)
    assert g.finished and g.winner == 0 and g.event["kind"] == "win" and d["seas"][1]["left"] == 0
    assert d["seas"][0]["rest"] == [20, 5, 7] and d["darts"][1]["sunk"] == [19]
    g.set_dart(1, "3")                                  # it was a 3 after all
    d = _sp(g)
    assert not g.finished and d["seas"][0]["rest"] == [] and d["seas"][1]["left"] == 1
    g.end_turn(); g.reset(rematch=True)
    assert g.special.hiding and g.cur == 1 and g.turn_limit == 0


def test_a_ship_seen_by_mistake_moves():
    places = set()
    for _ in range(400):
        g = _game()
        _throw(g, "T20", pull=False)                    # shows the ship under 1
        assert _sp(g)["darts"][0]["sunk"] == [1]
        g.set_dart(0, "20")                             # but it was a single 20
        d, fleet = _sp(g), g.special.ships[1]
        assert d["seas"][1]["open"] == [20] and d["seas"][1]["sunk"] == [] and d["seas"][1]["left"] == 3
        assert len(set(fleet)) == 3 and {19, 4} <= set(fleet) and 20 not in fleet and "moved" not in json.dumps(d)
        places |= set(fleet) - {19, 4}
        assert g.special.ships[0] == [20, 5, 7]
    assert places == set(NUMBERS) - {20, 19, 4}         # anywhere that is closed, also the old place


def test_a_real_hit_is_never_lost():
    for _ in range(60):
        g = _game()
        _throw(g, "T20", "Miss", pull=False)
        g.set_dart(0, "20"); g.set_dart(0, "D7"); g.set_dart(0, "T20")       # wrong taps, put right in the end
        assert _sp(g)["darts"][0]["sunk"] == [1] and sorted(g.special.ships[1]) == [1, 4, 19]
        g.undo(); g.undo(); g.set_dart(0, "1")          # taken away and added again by hand
        assert _sp(g)["darts"][0]["sunk"] == [1]
        g.set_dart(0, "1"); g.set_dart(1, "Miss"); g.set_dart(1, "4"); g.set_dart(0, "T18")     # still hit by another number of the dart
        assert sorted(_sp(g)["seas"][1]["sunk"]) == [1, 4] and sorted(g.special.ships[1]) == [1, 4, 19]


def test_knowing_the_old_place_does_not_help():
    hits = 0
    for _ in range(600):
        g = _game()
        _throw(g, "T20", pull=False); g.set_dart(0, "20")
        _throw(g, "1", pull=False)                      # aims at the number where the ship was seen
        hits += len(_sp(g)["darts"][1]["sunk"])
        g.end_turn(); assert not g.special.seen and g.special.home is None
    assert 10 < hits < 70                               # 1 in 17, like any other closed number


def test_a_win_taken_back_hides_the_winners_ships_again():
    same = 0
    for _ in range(200):
        g = _game()
        _throw(g, "T1", "4", "19", pull=False)
        assert g.finished and _sp(g)["seas"][0]["rest"] == [20, 5, 7]
        g.set_dart(2, "7")
        assert not g.finished and _sp(g)["seas"][0]["rest"] == [] and len(set(g.special.ships[0])) == 3
        same += sorted(g.special.ships[0]) == [5, 7, 20]
        assert g.special.ships[1][1] != 7 and {1, 4} <= set(g.special.ships[1])
        g.set_dart(2, "19")
        assert g.finished and g.winner == 0
    assert same < 10


def test_random_games_with_many_corrections():
    import random
    r = random.Random(5)
    labels = [m + str(n) for n in NUMBERS for m in ("", "D", "T")] + ["25", "Bull 50", "Miss"]
    for _ in range(250):
        g = _game(r.sample(NUMBERS, 3), r.sample(NUMBERS, 3))
        for _ in range(400):
            what = r.random()
            if what < .5: _throw(g, r.choice(labels), pull=False)
            elif what < .75: g.set_dart(r.randrange(4), r.choice(labels))
            elif what < .85: g.undo()
            elif not g.finished and len(g.turn) == 3: g.end_turn()
            d = _sp(g)
            for j, s in enumerate(d["seas"]):
                fleet = g.special.ships[j]
                assert len(set(fleet)) == 3 and set(fleet) <= set(NUMBERS) and len(set(s["open"])) == len(s["open"])
                assert set(s["sunk"]) == set(fleet) & set(s["open"]) and s["left"] == 3 - len(s["sunk"])
                assert g.finished or s["rest"] == []
            assert g.finished == any(s["left"] == 0 for s in d["seas"])
            if g.finished and r.random() < .5: break


def test_every_way_to_start_and_the_number_of_ships():
    g = _game(a=None, options={"ships": "5"})
    assert g.special.count == 5 and not g.hide_ships(0, [1, 2, 3])
    for bad in ("x", None, [3], {}):
        assert _game(a=None, options={"ships": bad}).special.count == 3
    g.begin_bull()
    assert not g.hide_ships(0, [1, 2, 3, 4, 5])          # first the bull
    _throw(g, "Bull 50", "20")
    assert g.event["text"] == "HIDE YOUR SHIPS" and g.special.hiding
    g.coin_flip()
    assert g.hide_ships(1, [1, 2, 3, 4, 5]) and g.hide_ships(0, [1, 2, 3, 4, 5]) and g.turn_limit == 3
    solo = Game(); solo.configure("ships", True, ["A"])
    assert not solo.special.hiding
    for n in NUMBERS:
        _throw(solo, str(n), pull=False)
        if len(solo.turn) == 3: solo.end_turn()
    assert solo.finished


def test_the_button_presses():
    class Sc:
        tips, last_full, resets = [], None, 0
        def reset_darts(self): self.resets += 1
    class Log:
        lines = []
        def log(self, t): self.lines.append(t)
    g, sc, log = Game(), Sc(), Log()
    do = lambda **a: handle_action(a, sc, g, None, log)
    do(type="new", mode="ships", names=["Ann", "Bo"], options={"ships": "3"})
    assert g.event["text"] == "HIDE YOUR SHIPS"
    do(type="ships"); do(type="ships", player="x", spots=[1]); do(type="ships", player=0, spots=[20, 13, 11])
    assert sc.resets == 1 and not any("13" in l for l in log.lines[1:])            # the log does not give the spots away
    do(type="ships", player=1, spots=[1, 2, 3])
    assert sc.resets == 2 and g.turn_limit == 3
    do(type="new", mode="501", names=["Ann"]); do(type="ships", player=0, spots=[1, 2, 3])
    assert g.event["text"] == "GAME ON"


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
