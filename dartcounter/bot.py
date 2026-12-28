"""The bot: a player for 301, 501 and 701 with ten levels, for when you are alone. It aims like a player does (treble 20, then the
finish that the scoreboard shows) and misses by chance, more on a low level. Its darts are real points on the board."""
import bisect
import random

from .board import DRAWN, FIELDS, NUMBERS, R_BULL_IN, R_BULL_OUT, board_point, points_from_label, score_from_board
from .checkouts import LIKED, checkouts

LEVELS = 10
# average per turn: (how far its darts land from where it aims, as a standard deviation in mm; its bad luck: how often a dart is
# thrown twice and the worse one counts, which puts a beginner in the 1, 5 and 12 and not all over the wall; the mm for the dart
# that can win). Found by playing thousands of legs of 501: tests/test_bot.py checks the averages.
SKILL = {10: (78.0, 1.12, 20.7), 15: (70.0, 0.78, 18.3), 20: (62.0, 0.55, 16.5), 25: (54.0, 0.37, 12.5), 30: (48.0, 0.15, 11.6),
         35: (40.0, 0.0, 10.5), 40: (28.1, 0.0, 11.8), 45: (22.3, 0.0, 12.5), 50: (19.0, 0.0, 11.8), 55: (16.5, 0.0, 12.8),
         60: (14.8, 0.0, 12.3), 65: (13.3, 0.0, 11.3)}


def level_average(level):
    return 15 + 5 * level          # level 1: 20 points per turn, level 2: 25 ... level 10: 65


def skill(average):
    """The three numbers of SKILL for any average."""
    known = sorted(SKILL)
    average = min(known[-1], max(known[0], average))
    k = max(1, bisect.bisect_left(known, average))
    a, b = known[k - 1], known[k]
    w = (average - a) / (b - a)
    return tuple(x + (y - x) * w for x, y in zip(SKILL[a], SKILL[b]))


def aim(score, darts, double_out):
    """The field to aim at with this score and this many darts left in the turn."""
    ways = checkouts(score, darts, double_out, 1)
    if ways:
        return "Bull 50" if ways[0][0] == "Bull" else ways[0][0]
    if score > 61:
        return "T20"
    # it cannot finish in this turn any more: leave a good double
    left = [(LIKED[f"D{(score - n) // 2}"], n) for n in range(1, 21) if 2 <= score - n <= 40 and (score - n) % 2 == 0]
    return str(min(left)[1]) if left else "20" if score > 21 else "1"


def middle(label):
    """The middle of a field (mm)."""
    n, mult = FIELDS[label]
    if n == 25:
        return (0.0, 0.0) if mult == 2 else board_point(0, (R_BULL_IN + R_BULL_OUT) / 2)
    r = {1: 134.5, 2: (DRAWN[2] + DRAWN[3]) / 2, 3: (DRAWN[0] + DRAWN[1]) / 2}[mult]
    return board_point(NUMBERS.index(n) * 18, r)


class Bot:
    def __init__(self, player, level, follow, rng=None):
        self.player, self.level, self.follow = player, level, follow
        self.rng = rng or random.Random()
        self.reset()

    def reset(self):
        self.spots = {}            # where its darts of this turn are: number of the dart -> (x, y) in mm
        self.due = None            # when it does the next thing (see Scorer.play_bot)

    def average(self, game):
        """What it plays at now. When it follows you, it gets worse with you, but never better than its level."""
        top = level_average(self.level)
        if not self.follow:
            return top
        thrown = [game.thrown(i) for i in range(len(game.names)) if i != self.player]
        yours = [(3 * points / darts, darts / 3) for points, darts in thrown if darts]
        if not yours:
            return top
        avg, turns = max(yours)
        avg = (avg * turns + top * 2) / (turns + 2)          # (one bad turn does not say much yet)
        return min(top, max(min(SKILL), top - 0.9 * (top - avg)))

    def throw(self, game):
        """One dart: (label, points, where it lands)."""
        mm, luck, last = skill(self.average(game))
        target = "Bull 50"
        if not game.bull:
            score = game.live()[0]
            target = aim(score, 3 - len(game.turn), game.double_out)
            if points_from_label(target) == score:
                mm, luck = last, 0
        dart = self._land(target, mm)
        while luck > 0:
            if self.rng.random() < luck:
                dart = min(dart, self._land(target, mm), key=lambda d: d[1])
            luck -= 1
        return dart

    def _land(self, target, mm):
        x, y = middle(target)
        x, y = self.rng.gauss(x, mm), self.rng.gauss(y, mm)
        return (*score_from_board(x, y, DRAWN), (x, y))
