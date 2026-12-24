"""Quick tests that need no camera or pictures.   Run from the project root:  python -m pytest tests  (or: python tests/test_basic.py)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
from dartcounter import Game, Scorer, board_point, score_from_board
from dartcounter.game import checkouts


def test_board_scores():
    assert score_from_board(0, 0) == ("Bull 50", 50)
    assert score_from_board(*board_point(0, 103))[0] == "T20"
    assert score_from_board(*board_point(0, 166))[0] == "D20"
    assert score_from_board(*board_point(0, 130)) == ("20", 20)
    assert score_from_board(*board_point(90, 130)) == ("6", 6)
    assert score_from_board(*board_point(180, 130)) == ("3", 3)
    assert score_from_board(*board_point(0, 200)) == ("Miss", 0)


def test_checkout():
    assert checkouts(170, 3)
    assert not checkouts(169, 3)


def test_game_501():
    g = Game("501", True, ["A", "B"])
    g.started = True
    for lab, pts in (("T20", 60), ("T20", 60), ("T20", 60)):
        g.add_dart(lab, pts)
    assert g.turn_total() == 180
    g.end_turn()
    assert g.scores[0] == 321
    assert g.cur == 1


def test_average_counts_only_thrown_darts_of_the_winning_turn():
    g = Game("301", True, ["A"])
    for turn in (("T20", "T20", "T20"), ("T20", "1", "20"), ("D20",)):
        for lab in turn:
            g.set_dart(len(g.turn), lab)
        g.end_turn()
    assert g.finished and g.average(0) == round(301 / 7 * 3, 1)


def _picture(*xs):
    """A grey board with upright 'darts' (tips around y = 300) at these x positions."""
    im = np.full((720, 1280, 3), 120, np.uint8)
    for x in xs:
        cv2.line(im, (x, 200), (x, 300), (20, 20, 20), 9)
    return im


class _Table:
    """A Scorer looking at made-up pictures."""

    def __init__(self):
        H = np.array([[1, 0, -640], [0, 1, -360], [0, 0, 1]], dtype=np.float64)
        self.game = Game("501", True, ["A", "B"])
        self.sc, self.t = Scorer(H, (720, 1280, 3), self.game, log=lambda m: None), 1.0
        self.sc.set_empty(_picture())

    def show(self, *xs):
        for _ in range(40):
            self.sc.process(_picture(*xs), self.t)
            self.t += 0.1


def test_undone_dart_is_not_counted_again():
    r = _Table()
    r.show(); r.show(600)
    assert len(r.game.turn) == 1
    r.sc.undo(); r.show(600)
    assert len(r.game.turn) == 0
    r.show(600, 700)                 # a new dart does count
    assert len(r.game.turn) == 1


def test_next_turn_ignores_darts_still_in_the_board():
    r = _Table()
    r.show(); r.show(600)
    r.sc.new_turn(); r.show(600)
    assert r.game.cur == 1 and not r.game.turn
    r.show(); r.show(600)            # board emptied, then the next player throws
    assert r.game.cur == 1 and len(r.game.turn) == 1


def test_next_turn_without_darts_passes_the_turn():
    r = _Table()
    r.sc.new_turn()
    assert r.game.cur == 1 and r.game.scores == [501, 501]


def test_dart_entered_by_hand_keeps_the_turn_until_the_darts_are_pulled():
    r = _Table()
    r.show()
    r.sc.set_dart(0, "20")           # the camera did not see this dart
    r.show()                         # the board still "looks empty": that dart is still in it
    assert r.game.turn == [("20", 20)] and r.game.cur == 0
    hand = np.full((720, 1280, 3), 120, np.uint8); cv2.rectangle(hand, (300, 100), (900, 600), (40, 40, 40), -1)
    r.show(); r.sc.process(hand, r.t); r.t += 0.1   # something moves in front of the board (darts pulled)
    r.show()
    assert not r.game.turn and r.game.cur == 1


def test_confirming_a_bust_turn_is_logged_and_forgotten_after_the_turn():
    from dartcounter.server import handle_action

    class _Dbg:
        lines = []
        def log(self, m): self.lines.append(m)
        def snap(self, *a): pass
    r, dbg = _Table(), _Dbg()
    r.game.scores = [2, 501]
    r.show(); r.show(600)            # a 1 (say) on 2 left: bust
    r.game.turn = [("1", 1)]
    handle_action({"type": "confirm"}, r.sc, r.game, _picture(600), dbg)
    assert r.sc.confirmed == ("1",) and any("CONFIRM: counted right ['1']" in m for m in dbg.lines)
    r.sc.new_turn()
    assert r.sc.confirmed is None


def test_bull_off_closest_starts():
    g = Game("501", True, ["A", "B", "C"])
    g.begin_bull()
    assert g.turn_limit == 3 and g.cur == 0
    pos = [board_point(0, 40), board_point(90, 12), board_point(180, 130)]   # B is closest (the 25)
    for (x, y) in pos:
        g.add_dart(*score_from_board(x, y))
    assert g.bull_result(pos) == {"starter": 1}
    assert g.scores == [501, 501, 501] and not g.finished
    g.end_turn(pos)                     # the darts are pulled out
    assert g.bull is None and g.cur == 1 and g.starter == 1 and g.turn == []
    g.add_dart("T20", 60)
    g.end_turn()
    assert g.scores == [501, 441, 501] and g.cur == 2
    g.reset(rematch=True)
    assert g.cur == 2                   # the next game: the next player starts


def test_bull_off_two_inner_bulls_throw_again():
    g = Game("cricket", True, ["A", "B", "C"])
    g.begin_bull()
    pos = [(1.0, 1.0), board_point(45, 30), (-2.0, 0.5)]
    for (x, y) in pos:
        g.add_dart(*score_from_board(x, y))
    assert g.bull_result(pos) == {"again": [0, 2]}
    g.end_turn(pos)
    assert g.bull == {"who": [0, 2], "round": 2} and g.cur == 0 and g.turn_limit == 2
    g.add_dart("25", 25)
    assert g.cur == 2
    g.set_dart(1, "Miss")               # corrected by hand: C missed
    assert g.bull_result() == {"starter": 0}
    g.end_turn()
    assert g.cur == 0 and g.bull is None and g.scores == [0, 0, 0]


def test_bull_off_hand_correction_moves_the_dart_to_the_field():
    g = Game("501", True, ["A", "B"])
    g.begin_bull()
    pos = [board_point(0, 9), board_point(0, 12)]       # both in the 25, A closer
    for (x, y) in pos:
        g.add_dart(*score_from_board(x, y))
    assert g.bull_result(pos) == {"starter": 0}
    g.set_dart(1, "Bull 50")            # B's was really in the inner bull
    assert g.bull_result(pos) == {"starter": 1}


def test_choose_starter_and_coin_flip():
    g = Game("501", True, ["A", "B"])
    g.begin_bull()
    g.add_dart("20", 20)
    assert g.choose_starter(1) and g.cur == 1 and g.bull is None and g.turn == []
    g.add_dart("T20", 60)
    assert not g.choose_starter(0)      # not once the game is under way
    seen = set()
    for _ in range(60):
        g.reset()
        g.coin_flip()
        assert g.event["kind"] == "coin" and g.cur == g.event["winner"] == g.starter
        seen.add(g.cur)
    assert seen == {0, 1}


def test_scorer_counts_one_bull_off_dart_per_player():
    r = _Table()
    r.game.names = ["A", "B", "C", "D"]
    r.game.reset()
    r.game.begin_bull()
    xs = (520, 580, 640, 700)
    for k in range(1, 5):
        r.show(*xs[:k])
    assert len(r.game.turn) == 4 and r.game.bull_result(r.sc.positions()) == {"starter": 2}
    r.show()                            # pulled out
    assert r.game.bull is None and r.game.turn == []


def _throw(g, *labels, pull=True):
    from dartcounter.game import points_from_label
    for lab in labels:
        g.add_dart(lab, points_from_label(lab))
    if pull and g.turn:
        g.end_turn()


def test_overload_combo_and_hot_number():
    g = Game("overload", True, ["A", "B"])
    sp = g.special
    sp.hot, sp.offer = 7, ["heavy", "shield", "treble"]       # left, right, bottom
    _throw(g, "20", pull=False)                                # 20 x10, combo 1 = x1.25, picks the right one
    d = g.to_dict()["special"]
    assert d["darts"][0]["pts"] == 250 and d["darts"][0]["got"] == ["shield"]
    assert d["players"][0]["perks"][0]["id"] == "shield"
    _throw(g, "T7", pull=False)                                # hot: x4 and +3 combo
    d = g.to_dict()["special"]
    assert d["darts"][1]["combo"] == 7 and d["darts"][1]["pts"] == round(21 * 10 * 4 * (1 + 7 / 4))
    _throw(g, "Miss")
    assert g.special.players[0]["combo"] == 7                  # the shield
    assert g.cur == 1 and g.scores[0] == 250 + 2310 and g.scores[1] == 0


def test_overload_miss_halves_the_combo_and_bull_takes_all_three():
    g = Game("overload", True, ["A"])
    g.special.players[0]["combo"], g.special.offer = 9, ["heavy", "even", "odd"]
    _throw(g, "Bull 50", "Miss", pull=False)
    d = g.to_dict()["special"]["darts"]
    assert d[0]["got"] == ["heavy", "even", "odd"] and d[0]["combo"] == 13 and d[1]["combo"] == 6


def test_overload_correction_gives_the_same_as_throwing_it_right():
    a, b = Game("overload", True, ["A"]), Game("overload", True, ["A"])
    for g in (a, b):
        g.special = type(g.special)(1, seed=5)
    _throw(a, "Miss", "T20", "5", pull=False)
    a.set_dart(0, "19"); a.set_dart(2, "D5")
    _throw(b, "19", "T20", "D5", pull=False)
    assert a.to_dict()["special"] == b.to_dict()["special"]


def test_overload_ends_after_8_rounds_and_can_be_corrected(tmp=None):
    import tempfile
    from dartcounter.leaderboard import Leaderboards
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "h.json")
        g = Game("overload", True, ["A", "B"])
        g.leaderboards = Leaderboards(path)
        for k in range(15):
            _throw(g, "20", "20", "20")
        assert not g.finished
        _throw(g, "Miss", "Miss", "Miss", pull=False)          # B's last darts: the game is over at once
        assert g.finished and g.winner == g.scores.index(max(g.scores)) and len(g.leaderboards.view("overload")["rows"]) == 2
        old = g.scores[1]
        g.set_dart(2, "T20")
        assert g.finished and g.scores[1] > old
        assert {r["score"] for r in Leaderboards(path).view("overload")["rows"]} == set(g.scores)
        json_ok = __import__("json").dumps(g.to_dict())
        assert json_ok
        g.reset(rematch=True)
        assert g.scores == [0, 0] and g.cur == 1 and not g.finished


def test_training_games():
    g = Game("clock", True, ["A"])
    _throw(g, "D1", "T5", "T3")                                # a double skips the 2, a treble the 4 and the 5
    assert g.scores == [5] and g.to_dict()["special"]["players"][0]["target"] == "6" and g.history[0][0]["total"] == 2
    for k in range(6, 19):
        _throw(g, str(k))
    _throw(g, "T19")                                           # the bull at the end is never skipped
    assert g.scores == [20] and g.to_dict()["special"]["players"][0]["target"] == "Bull" and not g.finished
    _throw(g, "Bull 50", pull=False)
    assert g.finished and g.winner == 0
    g = Game("doubles", True, ["A", "B"])
    _throw(g, "1", "D1", "D2")
    assert g.scores == [2, 0] and g.cur == 1
    g = Game("finish", True, ["A"])
    g.special.numbers = [40, 60] + g.special.numbers[2:]
    _throw(g, "D20", pull=False)
    assert g.turn_limit == 1 and g.to_dict()["special"]["result"] == "won"
    g.end_turn()
    _throw(g, "T20")                                           # 60 without a double: no finish
    assert g.scores == [1]
    for k in range(8):
        _throw(g, "Miss", "Miss", "Miss")
    assert g.finished and g.scores == [1]


def test_new_games_work_with_the_camera_and_the_bull_off():
    r = _Table()
    r.game.configure("overload", True, ["A", "B"])
    r.show(560); r.show(560, 640); r.show(560, 640, 720)
    assert len(r.game.turn) == 3
    r.show()
    assert r.game.cur == 1 and r.game.scores[0] > 0
    g = Game("overload", True, ["A", "B"])
    g.begin_bull()
    g.add_dart("20", 20); g.add_dart("Bull 50", 50)
    assert g.scores == [0, 0] and g.to_dict()["special"] is None
    g.end_turn([(0, -130), (0, 0)])
    assert g.cur == 1 and g.special.players[1]["score"] == 0


def test_only_plain_files_are_served():
    import tempfile
    from dartcounter.server import web_file
    with tempfile.TemporaryDirectory() as web:
        os.makedirs(os.path.join(web, "sounds"))
        for f in ("sounds/a.mp3", "secret.js", "sounds/x.json"):
            open(os.path.join(web, f), "w").close()
        assert web_file(web, "/sounds/a.mp3")
        for bad in ("/secret.js", "/sounds/../secret.js", "/sounds/x.json", "/static/a.mp3", "/sounds/..\\secret.js", "/sounds/"):
            assert web_file(web, bad) is None, bad


def test_a_page_can_ask_for_all_its_files_at_once():
    """(24 Dec) Only 5 requests could wait while the program was busy. The others were refused, and the page stayed empty."""
    import socket
    from dartcounter.server import _HTTPServer
    server, calls = _HTTPServer(("127.0.0.1", 0), None), []         # (it does not answer yet)
    try:
        for _ in range(40):
            calls.append(socket.create_connection(server.server_address, timeout=2))
    finally:
        for c in calls:
            c.close()
        server.server_close()
    assert len(calls) == 40


def test_practice_a_finish():
    g = Game("practice", True, ["A"], {"finish": 81, "darts": 6})
    _throw(g, "T19", "4", "Miss")                              # 20 left, 3 darts used
    d = g.to_dict()["special"]
    assert d["players"][0]["left"] == 20 and d["rest"] == 3 and d["players"][0]["tries"] == 0
    _throw(g, "Miss", "Miss", "Miss", pull=False)
    assert g.to_dict()["special"]["result"] == "out"
    g.end_turn()                                               # all 6 darts used: back to 81
    p = g.special.p[0]
    assert (p["left"], p["used"], p["tries"], p["won"]) == (81, 0, 1, 0)
    _throw(g, "T19", "D12", pull=False)
    assert g.turn_limit == 2 and g.to_dict()["special"]["result"] == "won"
    g.end_turn()
    assert (p["won"], p["tries"], p["best"], p["left"]) == (1, 2, 2, 81) and not g.finished
    _throw(g, "T20", "20", pull=False)                         # 1 left: bust, the turn's points come back
    assert g.to_dict()["special"]["result"] == "bust"
    g.end_turn()
    assert p["left"] == 81 and p["used"] == 3
    assert Game("practice", True, ["A"], {"finish": 169, "darts": 3}).special.finish == 167
    assert Game("practice", True, ["A"], {"finish": "x", "darts": None}).special.finish == 40
    g = Game("practice", True, ["A"], {"finish": 100, "darts": 3})
    _throw(g, "20", "20", "20")
    assert g.special.p[0]["left"] == 100 and g.special.p[0]["tries"] == 1
    g.reset(rematch=True)
    assert g.special.finish == 100


def test_shanghai():
    g = Game("shanghai", True, ["A", "B"], {"rounds": "7"})
    _throw(g, "1", "T1", "20")
    assert g.scores[0] == 4
    _throw(g, "1", "T1", "D1", pull=False)                     # single, double and treble: wins at once
    assert g.finished and g.winners() == [1] and g.event["text"] == "SHANGHAI!"
    g.set_dart(2, "D20")
    assert not g.finished
    g.end_turn()
    for k in range(2, 8):
        _throw(g, str(k), "Miss", "Miss"); _throw(g, "Miss", "Miss", "Miss")
    assert g.finished and g.winners() == [0] and g.scores == [4 + sum(range(2, 8)), 4]


def test_halve_it():
    g = Game("halve", True, ["A"])
    _throw(g, "15", "D15", "Miss")
    assert g.scores == [85]
    _throw(g, "15", "Miss", "Miss")
    assert g.scores == [42] and g.event["text"] == "HALVED!"
    _throw(g, "D3", "T20", "20")                               # any double
    assert g.scores == [48]
    for t in ("17", "18", "T5", "19", "20"):
        _throw(g, t, "Miss", "Miss")
    _throw(g, "25", "Bull 50", "Miss", pull=False)
    assert g.finished and g.scores == [48 + 17 + 18 + 15 + 19 + 20 + 75]


def test_killer():
    g = Game("killer", True, ["A", "B", "C"])
    g.special.numbers = [20, 5, 9]
    _throw(g, "5", "20", "D5")                                 # not a killer until the 20
    assert g.special.lives == [3, 1, 3] and g.special.killer == [True, False, False]
    _throw(g, "20", "Miss", "9")
    assert g.special.lives == [3, 1, 3] and g.cur == 2
    _throw(g, "Miss", "Miss", "Miss")
    _throw(g, "5", "Miss", "9")
    assert g.special.lives == [3, 0, 2] and g.cur == 2         # B is out and is skipped
    _throw(g, "Miss", "Miss", "Miss")
    assert g.cur == 0
    _throw(g, "D9", pull=False)
    assert g.finished and g.winners() == [0]
    g = Game("killer", True, ["A", "B"], {"hits": "double", "lives": "5"})
    g.special.numbers = [20, 5]
    _throw(g, "20", "D20", "D5")
    assert g.special.lives == [5, 4]


def test_the_floor_is_lava():
    g = Game("lava", True, ["A", "B"])
    g.special.crystal = 7
    _throw(g, "20", "D5", "7", pull=False)
    d = g.to_dict()["special"]
    assert [p["h"] for p in d["players"]] == [60 + 20 + 10 + 37, 50] and d["lava"] == 0
    g.end_turn()
    assert g.special.lava == 0                                 # rises when everyone has thrown
    g.special.crystal = 7
    _throw(g, "Miss", "Miss", "Miss")
    assert g.special.lava == 24 and g.special.round == 2 and not g.finished
    g.special.crystal = 7
    _throw(g, "20", "20", "20")
    g.special.crystal = 7
    _throw(g, "Miss", "Miss", "Miss", pull=False)
    assert g.finished and g.winners() == [0]
    g.set_dart(0, "T20")                                       # corrected: B is still in
    assert not g.finished and g.to_dict()["special"]["players"][1]["h"] == 110
    __import__("json").dumps(g.to_dict())
    g = Game("lava", True, ["A"])
    for _ in range(9):
        if not g.finished:
            _throw(g, "Miss", "Miss", "Miss")
    assert g.finished and g.event["kind"] == "lose" and g.special.out == [3]


def test_every_game_survives_random_darts_and_corrections():
    import json, random
    from dartcounter.modes import MODES
    rng = random.Random(3)
    labels = ["Miss", "25", "Bull 50"] + [p + str(n) for n in range(1, 21) for p in ("", "D", "T")]

    def picture(g):
        x = g.to_dict()["special"]
        if g.mode == "ships":         # a ship that a wrong dart has shown moves on purpose: only the opened numbers stay the same
            x = [s["open"] for s in x["seas"]]
        return json.dumps([x, None if g.mode == "ships" else g.scores])
    for mode in sorted(MODES) + ["501", "cricket"]:
        for n in (1, 2, 3, 4):
            g = Game(mode, True, ["A", "B", "C", "D"][:n], {})
            for _ in range(60):
                for k in range(g.turn_limit):
                    if k >= g.turn_limit or g.finished:
                        break
                    g.set_dart(len(g.turn), rng.choice(labels))
                    json.dumps(g.to_dict())
                if g.turn or g.finished:                       # a correction and back again gives the same picture
                    lab = (g.turn or g.final_turn)[0][0]
                    seen = picture(g)
                    g.set_dart(0, rng.choice(labels)); g.set_dart(0, lab)
                    if len(g.turn or g.final_turn) == 3:
                        assert picture(g) == seen, mode
                if g.finished:
                    # (alone against the computer wizard: nobody has won when it wins)
                    assert g.winners() or (mode == "wizard" and n == 1 and g.scores[0] == 0), mode
                    break
                g.end_turn()


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
