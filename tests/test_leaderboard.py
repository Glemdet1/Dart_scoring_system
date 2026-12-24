"""Leaderboards: python tests/test_leaderboard.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from dartcounter import game as game_mod
from dartcounter.game import Game, points_from_label
from dartcounter.leaderboard import BOARDS, Leaderboards, key_of
from dartcounter.modes import MODES


class _Time:
    """A clock for the tests: time stands still until it is told to go on."""
    now = 1000.0

    def time(self):
        return self.now


def _new(mode, names=("A", "B"), folder=None, options=None, out=True):
    g = Game(mode, out, list(names), options)
    if folder:
        g.leaderboards = Leaderboards(os.path.join(folder, "h.json"))
    return g


def _throw(g, *labels, pull=True):
    for lab in labels:
        g.add_dart(lab, points_from_label(lab))
    if pull and g.turn and not g.finished:
        g.end_turn()


def test_the_winner_of_501_gets_darts_and_average():
    with tempfile.TemporaryDirectory() as d:
        g = _new("501", folder=d)
        _throw(g, "T20", "T20", "T20"); _throw(g, "20")
        _throw(g, "T20", "T20", "T20"); _throw(g, "20")
        assert g.to_dict()["leaderboard"] is None                                   # not while the game goes on
        _throw(g, "T20", "T19", "D12")
        b = g.to_dict()["leaderboard"]
        assert (b["key"], b["name"], b["how"]) == ("501-double", "501", "Double out")
        assert [(r["name"], r["darts"], r["avg"]) for r in b["rows"]] == [("A", 9, 167.0)] and b["rows"][0]["game"] == g.game_id
        assert Leaderboards(os.path.join(d, "h.json")).view("501-double")["rows"] == b["rows"]
        assert json.dumps(g.leaderboards.all()) and not g.leaderboards.view("501-straight")["rows"]


def test_only_the_ten_best_stay_and_a_correction_brings_the_old_board_back():
    with tempfile.TemporaryDirectory() as d:
        g = _new("halve", ("A",), folder=d)
        lb = g.leaderboards
        lb.boards["halve"] = [{"name": f"P{k}", "score": 1000 - 50 * k, "game": str(k), "when": 1} for k in range(10)]
        before = json.dumps(lb.boards)
        g.scores, g.game_id = [820], "x"
        g.history = [[{"darts": ["1"]}]]; lb.put(g)
        rows = lb.view("halve")["rows"]
        assert len(rows) == 10 and [r["name"] for r in rows][3:6] == ["P3", "A", "P4"] and rows[-1]["score"] == 600      # P9 is out
        lb.take_back("other"); assert len(lb.view("halve")["rows"]) == 10 and "A" in [r["name"] for r in lb.view("halve")["rows"]]
        lb.take_back("x"); assert json.dumps(lb.boards) == before
        g.scores = [500]; lb.put(g); assert json.dumps(lb.boards) == before          # not good enough: not kept
        g.scores = [550]; lb.put(g); assert json.dumps(lb.boards) == before          # equal to the last one: the older stays
        lb.remove("halve", "3", "P3"); assert len(lb.view("halve")["rows"]) == 9
        lb.take_back("x"); assert "P3" not in [r["name"] for r in lb.view("halve")["rows"]]


def test_around_the_clock_counts_darts_and_the_time_of_each_player():
    t, real = _Time(), game_mod.time
    game_mod.time = t
    try:
        with tempfile.TemporaryDirectory() as d:
            g = _new("clock", folder=d)
            t.now += 500                                                            # nobody has thrown yet
            assert g.time_used(0) == 0

            def turn(secs, *labels, pull=True):
                for k, lab in enumerate(labels):
                    t.now += secs
                    _throw(g, lab, pull=False)
                if pull:
                    t.now += 5
                    g.end_turn()
            turn(2, "T1", "T4", "T7")           # A: 0 (the first dart starts the clock) + 2 + 2 + 5 = 9, at 10
            turn(3, "Miss", "Miss", "Miss")     # B: 14
            assert (g.time_used(0), g.time_used(1)) == (9, 14)
            t.now += 4
            assert g.time_used(0) == 13 and g.time_used(1) == 14                    # it runs for A only
            turn(2, "T10", "T13", "T16")        # A: 9 + 4 + 6 + 5 = 24, at 19
            turn(3, "1", "2", "3")              # B: 28
            turn(2, "19", "20", "Bull 50", pull=False)
            r = g.to_dict()["leaderboard"]["rows"]
            assert g.finished and [(x["name"], x["darts"], x["time"]) for x in r] == [("A", 9, 30)]
            t.now += 300                                                            # looking at the result costs nothing
            g.set_dart(2, "Miss"); assert not g.finished and g.to_dict()["leaderboard"] is None
            assert not g.leaderboards.view("clock")["rows"]
            g.set_dart(2, "25"); assert g.finished and g.to_dict()["leaderboard"]["rows"][0]["time"] == 30
    finally:
        game_mod.time = real


def test_which_games_have_a_board():
    none = {"practice", "killer", "wizard", "boss", "ships", "cheers"}
    for m in MODES:
        assert (key_of(_new(m)) is None) == (m in none), m
    assert key_of(_new("cricket")) == "cricket" and key_of(_new("301", out=False)) == "301-straight" and key_of(_new("170")) is None
    assert key_of(_new("shanghai", options={"rounds": "20"})) == "shanghai-20" and key_of(_new("target", options={"len": "15"})) == "target-15"
    assert all(k in BOARDS for k in ("chain-5", "chain-8", "chaos-10", "overload", "lava"))


def test_every_game_with_points_puts_everybody_on_the_board():
    with tempfile.TemporaryDirectory() as d:
        for m in ("shanghai", "halve", "overload", "lava", "chain", "target", "nine", "chaos", "finish"):
            g = _new(m, folder=d)
            for k in range(200):
                if g.finished:
                    break
                n = str(1 + k // 2 % 20)
                _throw(g, *[n if len(g.turn) + j < g.turn_limit else "Miss" for j in range(min(3, g.turn_limit))], pull=False)
                if not g.finished and g.turn:
                    g.end_turn()
            b = g.to_dict()["leaderboard"]
            assert g.finished and b["rows"] == sorted(b["rows"], key=BOARDS[b["key"]][4]), m
            assert len(b["rows"]) == sum(s > 0 for s in g.scores), (m, g.scores, b["rows"])


def test_a_broken_or_old_file_is_no_problem():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "h.json")
        for text, n in (("{", 0), ("[]", 0), ('{"overload": 5, "x": []}', 0), ('{"overload": [{"name": "A"}, {"name": "B", "score": 7}, 3]}', 1),
                        ('[{"game": "1", "name": "A", "score": 900}]', 1)):
            open(p, "w").write(text)
            assert len(Leaderboards(p).view("overload")["rows"]) == n, text


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
