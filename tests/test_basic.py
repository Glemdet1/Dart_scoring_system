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


def test_correcting_a_dart_from_the_scoreboard_saves_no_files():
    import tempfile
    from dartcounter.server import handle_action
    lines, here = [], os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            r = _Table()
            r.show(); r.show(600)
            handle_action({"type": "set", "index": 0, "label": "T20"}, r.sc, r.game, _picture(600), r.t, lines.append)
            assert r.game.turn == [("T20", 60)] and any("-> ['T20']" in m for m in lines)
            assert os.listdir(tmp) == []
        finally:
            os.chdir(here)


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
