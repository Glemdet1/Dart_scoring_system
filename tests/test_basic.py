"""Quick tests that need no camera or pictures.   Run from the project root:  python -m pytest tests  (or: python tests/test_basic.py)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dartcounter import Game, board_point, score_from_board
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


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
