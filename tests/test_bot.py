"""The bot of 301, 501 and 701: its averages, and the camera while it throws.   python tests/test_bot.py"""
import os, random, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
from dartcounter import Game, Scorer
from dartcounter.bot import LEVELS, aim, level_average
from dartcounter.leaderboard import Leaderboards
from dartcounter.server import handle_action

H = np.array([[1, 0, -640], [0, 1, -360], [0, 0, 1]], dtype=np.float64)


class Log:
    log = snap = staticmethod(lambda *a, **k: None)


def picture(*darts):
    im = np.full((720, 1280, 3), 120, np.uint8)
    for x, y in darts:
        cv2.rectangle(im, (x - 14, y - 105), (x + 14, y - 68), (15, 15, 15), -1)
        cv2.line(im, (x, y - 68), (x, y), (15, 15, 15), 9)
    return im


class Table:
    def __init__(self, level=5, start="order", follow=0, names=("Me",), mode="501"):
        self.game = Game(); self.t = 1.0
        self.sc = Scorer(H, (720, 1280, 3), self.game, log=lambda m: None); self.sc.set_empty(picture())
        self.press("new", mode=mode, names=list(names), start=start, options={"bot": level, "follow": follow})
        self.game.bot.rng.seed(4)

    def press(self, kind, **a):
        handle_action(dict(a, type=kind), self.sc, self.game, None, Log)

    def show(self, *darts, seconds=3.0):
        im = picture(*darts)
        for _ in range(int(seconds * 10)):
            self.sc.process(im, self.t); self.sc.play(self.t); self.t += 0.1

    def until(self, what, *darts):
        for _ in range(300):
            if what(): return
            self.show(*darts, seconds=0.1)
        raise AssertionError("it never happened")


def leg(level, rng, mode="501", you=None):
    """A leg of the bot (against somebody who scores `you` every turn): its average."""
    g = Game(mode, True, ["Me"], {"bot": level, "follow": int(you is not None)}); g.bot.rng = rng
    while not g.finished and len(g.history[1]) < 400:
        if not g.bot_up:
            g.scores[0] = 10000; g.add_dart("Miss", you or 0); g.end_turn()
            continue
        while g.bot_up and not g.finished and len(g.turn) < 3 and not g.live()[1]:
            label, pts, _ = g.bot.throw(g); g.add_dart(label, pts)
        if not g.finished:
            g.end_turn()
    return g.average(1)


def test_every_level_has_its_average():
    rng = random.Random(1)
    for level in range(1, LEVELS + 1):
        want, got = level_average(level), np.mean([leg(level, rng) for _ in range(250)])
        assert abs(got - want) < 0.06 * want, (level, want, got)


def test_it_follows_a_bad_player_but_never_gets_better_than_its_level():
    rng = random.Random(2)
    bad, good = (np.mean([leg(6, rng, you=you) for _ in range(150)]) for you in (22, 90))
    assert 20 < bad < 30, bad
    assert abs(good - 45) < 3, good


def test_what_it_aims_at():
    assert aim(501, 3, True) == "T20" and aim(40, 1, True) == "D20" and aim(50, 1, True) == "Bull 50"
    for score in range(1, 502):
        for darts in (1, 2, 3):
            for double in (True, False):
                assert aim(score, darts, double)


def test_a_game_with_the_camera():
    r = Table(); g = r.game
    assert g.names == ["Me", "Bot level 5"] and g.cur == 0
    r.show(seconds=20)
    assert g.cur == 0 and not g.turn                # it waits for you
    r.show((640, 300)); r.show((640, 300), (700, 330)); assert len(g.turn) == 2 and g.cur == 0
    r.until(lambda: g.cur == 1); assert not g.turn
    r.until(lambda: g.turn); assert g.bot_up and all(r.sc.positions())
    r.show(seconds=8)
    assert g.cur == 0 and not g.turn and len(g.history[1]) == 1 and len(g.history[1][0]["darts"]) == 3


def test_your_dart_does_not_count_for_the_bot():
    """You throw your next dart while the bot is still at it: it is yours, and counts once."""
    r = Table(); g = r.game
    r.show((640, 300)); r.until(lambda: g.bot_up)
    r.show((700, 330), seconds=3)
    assert g.bot_up and g.bot.spots and all(k in g.bot.spots for k in range(len(g.turn)))
    r.show((700, 330), seconds=10)
    assert g.cur == 0 and len(g.turn) == 1 and len(g.history[1]) == 1
    # with "Next turn" your darts stay in the board: they are not counted again
    r.press("next"); assert g.bot_up
    r.show((700, 330), seconds=15); assert g.cur == 0 and not g.turn and r.sc.wait_clear
    r.show(seconds=2); r.show((640, 300)); assert len(g.turn) == 1


def test_buttons_while_it_throws():
    r = Table(); g = r.game
    r.press("next"); assert g.bot_up
    r.until(lambda: g.turn); before = list(g.turn)
    for a in (dict(kind="undo"), dict(kind="miss"), dict(kind="set", index=0, label="T20"), dict(kind="set", index=len(before), label="T20")):
        r.press(**a); assert g.turn == before
    r.press("next"); assert g.cur == 0 and not g.turn and len(g.history[1]) == 1


def test_throwing_for_the_bull():
    r = Table(start="bull"); g = r.game
    r.until(lambda: len(g.turn) == 2, (640, 340)); assert g.bull and all(r.sc.positions())
    r.press("set", index=0, label="Bull 50"); assert g.turn[0][0] == "Bull 50"
    r.press("set", index=1, label="Bull 50"); assert g.turn[1][0] != "Bull 50"
    r.show((640, 340), seconds=5); assert g.bull                      # (time to correct)
    r.show(seconds=2.5); assert not g.bull and g.cur == 0
    r.show((640, 300)); assert len(g.turn) == 1


def test_a_win_that_was_taken_back():
    r = Table(); g = r.game
    g.scores[0] = 40
    r.show((640, 194 + 15)); r.press("set", index=0, label="D20"); assert g.finished and g.winner == 0
    r.show(seconds=2); r.press("set", index=0, label="20"); assert not g.finished and g.cur == 0
    r.show(seconds=20); assert g.cur == 0 and g.scores[0] == 20 and len(g.history[1]) == 1


def test_it_wins_and_stays_off_the_leaderboard():
    with tempfile.TemporaryDirectory() as d:
        r = Table(level=10); g = r.game; g.leaderboards = Leaderboards(os.path.join(d, "h.json"))
        r.press("next"); g.scores[1] = 2
        for _ in range(60):
            r.show(seconds=12)
            if g.finished: break
            r.press("next")
        assert g.finished and g.winner == 1 and g.event["kind"] == "lose"
        assert g.leaderboards.view("501-double")["rows"] == [] and g.to_dict(r.sc.positions())["turn"][0]
        r.press("undo"); r.press("set", index=0, label="1"); assert g.finished
        r.press("rematch"); assert g.cur == 1 and g.bot.level == 10
        r.show(seconds=15); assert g.cur == 0 and len(g.history[1]) == 1


def test_only_where_it_can_play():
    assert Game("cricket", True, ["A"], {"bot": 3}).bot is None and Game("overload", True, ["A"], {"bot": 3}).bot is None
    assert Game("501", True, ["A"]).bot is None and Game("501", True, ["A"], {"bot": "x"}).bot is None
    assert Game("301", True, list("ABCD"), {"bot": 99}).names == ["A", "B", "C", "Bot level 10"]


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
