"""Corrections by hand, wins that are taken back, and buttons at awkward moments.   python tests/test_corrections.py"""
import copy, json, os, random, sys, tempfile, threading, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dartcounter import app
from dartcounter.board import FIELDS, NUMBERS, points_from_label
from dartcounter.checkouts import checkouts
from dartcounter.game import Game
from dartcounter.leaderboard import Leaderboards
from dartcounter.modes import MODES
from dartcounter.server import ScoreServer, handle_action
from test_double import H, Table, picture

LABELS = list(FIELDS) + ["Miss"]


class _Debug:
    def __init__(self): self.lines = []
    def log(self, m): self.lines.append(m)
    def snap(self, *a): pass


def _press(r, frame=picture(), **a):
    d = _Debug(); handle_action(a, r.sc, r.game, frame, d)
    return d.lines


def _throw(g, *labels, pull=True):
    for lab in labels: g.add_dart(lab, points_from_label(lab))
    if pull and g.turn and not g.finished: g.end_turn()


# ---- the camera's side
A, B, C, D = (560, 330, False), (650, 340, False), (720, 330, False), (600, 300, False)


def test_a_winning_dart_corrected_after_the_darts_are_out():
    """The win is taken back, and the next darts belong to the next player."""
    for before in ([], ["Miss", "Miss"]):
        r = Table(); r.show(); r.game.scores = [40, 501]
        for k, lab in enumerate(before): r.sc.set_dart(k, lab)
        r.show(D); r.sc.set_dart(len(before), "D20")
        assert r.game.finished
        r.show(); r.sc.set_dart(len(before), "20")
        assert not r.game.finished and r.game.cur == 0
        r.show(); assert r.game.labels == before + ["20"]      # (nothing moved: the turn can still be corrected)
        r.show(A); r.show(A, B); r.show(A, B, C)
        assert r.game.cur == 1 and len(r.game.turn) == 3 and r.game.scores[0] == 20, (r.game.cur, r.game.turn)


def test_darts_thrown_after_a_wrong_win_count_when_it_is_taken_back():
    r = Table(); r.show(); r.game.scores = [40, 501]
    r.show(D); r.sc.set_dart(0, "D20"); assert r.game.finished
    r.show(D, C); assert r.game.finished and len(r.game.final_turn) == 1
    r.sc.set_dart(0, "1"); r.show(D, C)
    assert not r.game.finished and len(r.game.turn) == 2 and r.game.labels[0] == "1"


def test_a_dart_that_bounced_out_does_not_end_the_turn():
    """"Miss" was pressed for it, and the board is empty because no dart is in it yet."""
    r = Table(); r.show(); _press(r, type="miss"); r.show()
    assert r.game.cur == 0 and r.game.labels == ["Miss"]
    r.show(A); r.show(A, B); assert len(r.game.turn) == 3
    r.show(); assert r.game.cur == 1


def test_a_button_pressed_twice():
    """New game, then again (or a tap on who starts) within a second: the darts still in the board are not counted."""
    new = dict(type="new", mode="501", names=["A", "B"])
    for first, second in ((new, new), (dict(new, start="bull"), dict(type="starter", index=1))):
        r = Table(); r.show(); r.show(D); _press(r, **first)
        for _ in range(2): r.sc.process(picture(D), r.t); r.t += 0.1
        _press(r, **second); r.show(D)
        assert not r.game.turn, r.game.turn
        r.show(); r.show(A); assert len(r.game.turn) == 1
    r = Table(); r.show(); r.game.scores = [40, 501]; r.show(D); r.sc.set_dart(0, "D20")
    _press(r, type="rematch"); _press(r, type="rematch")
    assert r.game.starter == 1 and not r.game.finished      # (not back to the first player)


def test_a_new_calibration_asks_for_a_new_empty_picture():
    r = Table(); r.show(); r.show(D); r.sc.set_calibration(H, (720, 1280, 3))
    assert r.sc.need_empty and len(r.sc.darts) == len(r.game.turn) == 1


def test_the_buttons_work_without_a_camera_picture():
    r = Table()
    _press(r, None, type="miss"); _press(r, None, type="set", index=1, label="T20"); assert r.game.labels == ["Miss", "T20"]
    _press(r, None, type="undo"); _press(r, None, type="next"); assert r.game.cur == 1
    assert "no camera picture" in _press(r, None, type="reference")[0] and r.sc.need_empty


# ---- the games
ROUNDS = ["overload", "finish", "nine", "shanghai", "halve", "boss", "lava", "chain", "target", "chaos", "cheers"]


def test_a_last_turn_with_two_darts_can_be_corrected():
    """The game ended because the darts were pulled out, not with a dart. The result must be the same as if the dart had been
    read right at once, and the game stands on the leaderboard once."""
    done = set()
    for mode in ROUNDS:
        for seed in range(6):
            rng = random.Random(seed); g = Game(mode, True, ["Ann", "Bo"], {"len": 5, "level": "hard"})
            while True:
                darts = [rng.choice(["Miss", "1", "5", "20", "T20"]) for _ in range(2)]
                was = copy.deepcopy(g); _throw(g, *darts)
                if g.finished: break
            if g._won_by_dart: continue
            with tempfile.TemporaryDirectory() as tmp:
                g = copy.deepcopy(was); g.leaderboards = Leaderboards(os.path.join(tmp, "h.json"))
                _throw(g, *darts); turns = sum(map(len, g.history))
                assert g.set_dart(0, "T19"), mode
                right = copy.deepcopy(was); _throw(right, "T19", darts[1])
                assert (g.scores, g.finished, g.cur) == (right.scores, right.finished, right.cur), (mode, seed)
                assert sum(map(len, g.history)) == turns, (mode, seed)
                for rows in g.leaderboards.boards.values(): assert len(rows) <= 2, mode
                if g.finished:          # (a boss fight can go on after all)
                    assert g.winners() == right.winners(); done.add(mode)
                    g.undo(); assert not g.finished and g.turn and not any(g.leaderboards.boards.values()), (mode, g.turn)
    assert done >= set(ROUNDS) - {"boss"}, done


def test_a_win_that_is_taken_back_shouts_nothing():
    g = Game("301", True, ["A", "B"]); g.coin_flip(); i = g.cur; g.scores[i] = 40; coin = g.event["id"]
    _throw(g, "D20"); assert g.finished and g.event["kind"] == "win"
    g.set_dart(0, "20"); assert not g.finished and "kind" not in g.event and g.event["id"] != coin


def test_only_real_fields_can_be_entered():
    g = Game("501", True, ["A"])
    for lab in ("T99", "0", "21", "", "T25", "bull", None): assert not g.set_dart(0, lab)
    assert not g.turn and not g.set_dart(5, "20")


def test_cricket_marks_and_suggestions():
    g = Game("cricket", True, ["A", "B"]); _throw(g, "T20", "T20", "T20")
    assert g.average(0) == 9 and g.scores[0] == 120
    assert checkouts(20, 3, False)[0] == ["20"] and checkouts(1, 1, False) == [["1"]] and checkouts(180, 3, False) == [["T20", "T20", "T20"]]
    assert checkouts(20, 3)[0] == ["D10"] and not checkouts(169, 3) and not checkouts(1, 3)
    for out in (True, False):
        for x in range(1, 181):
            for darts in (1, 2, 3):
                ways = checkouts(x, darts, out)
                assert all(sum(points_from_label("Bull 50" if l == "Bull" else l) for l in w) == x and len(w) <= darts for w in ways), (x, ways)
                assert len({tuple(sorted(w[:-1])) + (w[-1],) for w in ways}) == len(ways)


def test_clock_and_ties():
    g = Game("clock", True, ["A", "B"]); g.add_dart("5", 5); assert g.clock["since"]
    g.undo(); assert g.clock["since"] is None and g.time_used(0) == 0
    g = Game("nine", True, ["A", "B"])
    for _ in range(6): _throw(g, "20", "20", "20")
    d = g.to_dict(); assert d["winners"] == [0, 1] and d["winner_name"] == "A and B"


def test_small_rules_of_the_party_games():
    g = Game("chaos", True, ["A", "B"], {"len": 5}); g.special.deck[0] = "lowest"
    _throw(g, "1", "1"); assert g.special.thrown[0] == 62                    # (the dart that was not thrown is a miss: 60)
    for how in ({}, {"i": 1}):
        g = Game("chain", True, ["A", "B"]); low = sum(g.special.charge)
        if how: assert g.choose_starter(1)
        assert sum(g.special.charge) == low                                 # (nobody has thrown: the numbers charge once)
    six = lambda f: MODES["practice"](1, {"finish": f, "darts": 6}).finish
    assert six(350) == 350 and six(339) == 338 and six(501) == 350 and MODES["practice"](1, {"finish": 169, "darts": 3}).finish == 167


def test_a_ship_that_was_hit_stays_hit():
    """However the darts of the turn are corrected: when the right ones are there in the end, the ships are too."""
    for seed in range(150):
        g = Game("ships", True, ["Ann", "Bo"], {"ships": 3}); g.special.rng = random.Random(seed)
        g.hide_ships(0, [2, 7, 14]); g.hide_ships(1, [17, 5, 1])
        for right, wrong in ((["19", "D3"], [(0, "Miss"), (0, "19")]), (["T20"], [(0, "Miss"), (0, "T20")]),
                             (["17", "3"], [(0, "3"), (0, "Miss"), (1, "Miss"), (1, "T3"), (1, "Miss"), (0, "17"), (1, "3")])):
            a, b = copy.deepcopy(g), copy.deepcopy(g)
            _throw(a, *right, pull=False); _throw(b, *right, pull=False)
            for k, lab in wrong: b.set_dart(k, lab)
            _throw(a); _throw(b)
            sunk = lambda x: [(q["open"], q["sunk"]) for q in x.to_dict()["special"]["seas"]]
            assert sunk(a) == sunk(b), (seed, right, wrong)


# ---- the web server
def test_only_our_own_pages_can_press_buttons():
    got = []; s = ScoreServer(dict, got.append, 0); url = f"http://127.0.0.1:{s.httpd.server_address[1]}/api/action"

    def post(body, kind):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": kind}), timeout=5).status
        except urllib.error.HTTPError as e:
            return e.code
    try:
        assert post(b'{"type": "undo"}', "application/json") == 200 and got == [{"type": "undo"}]
        assert post(b'{"type": "undo"}', "text/plain") == 415
        for bad in (b"[1]", b"{", b'{"len": Infinity}'): assert post(bad, "application/json") == 400
        assert len(got) == 1
    finally:
        s.stop()


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
