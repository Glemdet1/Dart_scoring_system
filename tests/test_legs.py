"""Matches of more than one leg: who starts, who wins, and the camera between two legs.   python tests/test_legs.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dartcounter import Game
from dartcounter.leaderboard import Leaderboards
from tests.test_bot import Table

SPOT, OTHER = (640, 300), (700, 330)


class Match(Table):
    """Two players, or you against the bot (level > 0)."""
    def __init__(self, legs=2, level=0, names=("Me", "You"), **k):
        super().__init__(level or 5, names=names if not level else ("Me",), **k)
        self.press("new", mode="501", names=list(names if not level else ("Me",)), options={"bot": level, "legs": legs})

    def win(self):
        """The player whose turn it is wins this leg with a dart that is in the board."""
        g = self.game; g.scores[g.cur] = 40
        self.show(SPOT); assert len(g.turn or g.final_turn) == 1
        self.press("set", index=0, label="D20"); assert g.finished


def test_a_match():
    r = Match(); g = r.game; match, leg = g.match_id, g.game_id
    r.win(); d = g.to_dict()
    assert g.leg_over and d["legs"] == {"to": 2, "won": [1, 0], "number": 1, "more": True} and "leg" in g.event["who"]
    r.show(SPOT, seconds=20); assert g.finished             # the darts are still in the board
    r.show(seconds=5); assert g.finished                    # (time to correct)
    r.show(seconds=5)
    assert not g.finished and g.cur == 1 and g.scores == [501, 501] and g.match_id == match and g.game_id != leg
    assert g.to_dict()["legs"]["number"] == 2 and g.event["text"] == "LEG 2" and not g.turn
    r.win(); assert g.legs == [1, 1]
    r.show(seconds=12); assert g.cur == 0 and not g.finished
    r.win(); assert g.legs == [2, 1] and g.finished and not g.leg_over and "match" in g.event["who"]
    r.show(seconds=30); assert g.finished                   # the match is over: nothing starts by itself
    r.press("rematch"); assert g.legs == [0, 0] and g.cur == 1 and g.match_id != match and g.to_win == 2


def test_the_button_and_an_early_dart():
    r = Match(3); g = r.game
    r.win(); r.press("rematch"); r.press("rematch")         # (tapped twice)
    assert g.legs == [1, 0] and not g.finished and g.cur == 1
    r.show(SPOT, seconds=4); assert not g.turn              # the dart of the last leg does not count
    r.show(seconds=2); r.win(); r.show(seconds=2); assert g.leg_over
    r.show(OTHER); assert not g.finished and g.cur == 0 and len(g.turn) == 1      # somebody throws already: it counts, once
    r.show(OTHER, SPOT); assert len(g.turn) == 2


def test_a_leg_that_was_taken_back():
    r = Match(); g = r.game
    r.win(); r.press("set", index=0, label="20"); assert g.legs == [0, 0] and not g.finished and g.scores[0] == 40
    r.press("set", index=0, label="D20"); assert g.legs == [1, 0]
    r.show(seconds=5); r.press("set", index=0, label="D20")               # every correction gives more time
    r.show(seconds=5); assert g.finished
    r.press("set", index=0, label="20"); r.show(seconds=20); assert g.legs == [0, 0] and g.scores[0] in (20, 40)
    r.show(OTHER); assert g.cur == 1 and len(g.turn) == 1 and g.scores[0] == 20


def test_against_the_bot():
    r = Match(2, level=5); g = r.game
    r.win(); r.until(lambda: not g.finished); assert g.legs == [1, 0] and g.bot_up and not g.turn
    g.scores[1] = 2
    for _ in range(60):                                     # the bot wins: there is nothing to pull out
        r.show(seconds=12)
        if g.legs[1]: break
        if not g.bot_up: r.press("next")
    assert g.legs == [1, 1]
    r.until(lambda: not g.finished); r.show(seconds=20); assert g.cur == 0 and not g.turn


def test_averages():
    """The screen and the bot look at the whole match, the leaderboard at the leg."""
    with tempfile.TemporaryDirectory() as d:
        g = Game("301", True, ["Me"], {"bot": 9, "follow": 1, "legs": 2}); g.leaderboards = Leaderboards(os.path.join(d, "h.json"))
        def turn(*darts):
            for lab, pts in darts: g.add_dart(lab, pts)
            if not g.finished: g.end_turn()
        for darts in [[("T20", 60)] * 3, [("Miss", 0)] * 3, [("T20", 60), ("19", 19), ("D1", 2)], [("Miss", 0)] * 3, [("D20", 40)]]: turn(*darts)
        assert g.leg_over and g.average(0) == g.to_dict()["players"][0]["avg"] == 129.0 and g.thrown(0) == (301, 7)
        g.next_leg(); assert g.average(0) is None and g.to_dict()["players"][0]["avg"] == 129.0 and g.bot_up
        level = g.bot.average(g); turn(*[("Miss", 0)] * 3)
        for _ in range(8): turn(*[("1", 1)] * 3); turn(*[("Miss", 0)] * 3)
        assert g.average(0) == 3.0 and g.to_dict()["players"][0]["avg"] == round(3 * 325 / 31, 1) and g.bot.average(g) < level
        assert g.leaderboards.view("301-double")["rows"][0]["avg"] == 129.0


def test_one_leg_is_as_before():
    for o in (None, {}, {"legs": 1}, {"legs": "x"}, {"legs": -3}):
        g = Game("501", True, ["A", "B"], o); g.scores[0] = 2; g.add_dart("D1", 2)
        assert g.finished and not g.leg_over and g.to_dict()["legs"] is None and g.event["who"] == "A"
    assert Game("501", True, ["A"], {"legs": 99}).to_win == 20
    for mode in ("cricket", "overload", "nine"):
        assert Game(mode, True, ["A", "B"], {"legs": 3}).to_dict()["legs"] is None


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
