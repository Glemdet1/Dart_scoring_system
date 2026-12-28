"""The leaderboards: the 10 best results of every game where that makes sense, in a small file next to the calibration.

Every way to play a game has its own board (301 with a double out, Shanghai to 20, Random Target with 5 rounds ...). What is
not good enough for the top 10 is not kept. A game's results carry the game's id: when a dart is corrected after the
end, take_back() puts the board back as it was before that game."""
import copy
import json
import os
import time

KEEP = 10
LENGTHS = (5, 8, 10, 15)

# columns: (what a row holds, how the screen shows it, heading)
_WON = [("darts", "number", "Darts"), ("avg", "number", "Average")]
_TIMED = [("darts", "number", "Darts"), ("time", "time", "Time")]


def _points(heading):
    return [("score", "number", heading)]


def _fewest_darts(r):          # what is best: a sorting key where the lowest wins
    return r["darts"], -r["avg"]


def _fastest(r):
    return r["darts"], r["time"]


def _most(r):
    return -r["score"]


# key: (game in the menu, its name, how it is played, columns, what is best)
BOARDS = {f"{start}-{out}": ("x01", str(start), out.capitalize() + " out", _WON, _fewest_darts)
          for start in (301, 501, 701) for out in ("double", "straight")}
BOARDS.update({
    "cricket": ("cricket", "Cricket", "", [_WON[0], ("avg", "number", "Marks per turn")], _fewest_darts),
    "clock": ("clock", "Around the clock", "", _TIMED, _fastest),
    "doubles": ("doubles", "Doubles", "", _TIMED, _fastest),
    "finish": ("finish", "Finish trainer", "", [("score", "of10", "Finished"), _WON[0]], lambda r: (-r["score"], r["darts"])),
    "nine": ("nine", "9-dart high score", "", _points("Points"), _most),
    "shanghai-7": ("shanghai", "Shanghai", "1 to 7", _points("Points"), _most),
    "shanghai-20": ("shanghai", "Shanghai", "1 to 20", _points("Points"), _most),
    "halve": ("halve", "Halve-It", "", _points("Points"), _most),
    "overload": ("overload", "Overload", "", _points("Points"), _most),
    "lava": ("lava", "The Floor is Lava", "", _points("Metres"), _most)})
for _key, _name in (("chain", "Chain Reaction"), ("target", "Random Target"), ("chaos", "Chaos Cards")):
    BOARDS.update({f"{_key}-{n}": (_key, _name, f"{n} rounds", _points("Points"), _most) for n in LENGTHS})


def key_of(game):
    """The board this game belongs to, or None (Battleships, Boss Fight, Killer ... have none)."""
    m, s = game.mode, game.special
    if m.isdigit():
        m += "-double" if game.double_out else "-straight"
    elif m == "shanghai":
        m += f"-{len(s.targets)}"
    elif m in ("chain", "target", "chaos"):
        m += f"-{s.rounds}"
    return m if m in BOARDS else None


def results(game):
    """The rows of a finished game. In a race only the winner has a result, otherwise everybody."""
    race = game.mode.isdigit() or game.mode in ("cricket", "clock", "doubles")
    out = []
    for i in [game.winner] if race else range(len(game.names)):
        if game.bot and i == game.bot.player:
            continue
        h = game.history[i]
        row = {"name": game.names[i], "score": game.scores[i]}
        if race:           # (every turn counts as three darts, except the one that finished)
            row["darts"] = 3 * (len(h) - 1) + len(h[-1]["darts"])
        elif game.mode == "finish":       # (so does every try that failed)
            row["darts"] = sum(len(e["darts"]) if e["total"] else 3 for e in h)
        if game.mode in ("clock", "doubles"):
            row["time"] = round(game.time_used(i))
        elif race:
            row["avg"] = game.average(i)
        if race or row["score"] > 0:
            out.append(row)
    return out


class Leaderboards:
    def __init__(self, path):
        self.path, self.boards, self._before = path, {}, None
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return
        if isinstance(data, list):                  # an older version kept only the Overload scores
            data = {"overload": data}
        for key, rows in data.items() if isinstance(data, dict) else ():
            if key in BOARDS and isinstance(rows, list):
                good = [r for r in rows if self._fits(key, r)]
                self.boards[key] = sorted(good, key=BOARDS[key][4])[:KEEP]

    @staticmethod
    def _fits(key, r):
        return isinstance(r, dict) and isinstance(r.get("name"), str) and \
            all(isinstance(r.get(c[0]), (int, float)) for c in BOARDS[key][3])

    def put(self, game):
        """Add the results of a finished game. The best 10 stay, an older result before an equal new one."""
        key = key_of(game)
        if not key:
            return
        old = self.boards.get(key, [])
        self._before = (game.game_id, key, copy.deepcopy(old))
        fields = ["name"] + [c[0] for c in BOARDS[key][3]]
        new = [dict({f: r[f] for f in fields}, game=game.game_id, when=int(time.time())) for r in results(game)]
        self.boards[key] = sorted(old + new, key=BOARDS[key][4])[:KEEP]
        if self.boards[key] != old:
            self._write()

    def take_back(self, game_id):
        if self._before and self._before[0] == game_id:
            _, key, old = self._before
            self._before = None
            if self.boards.get(key, []) != old:
                self.boards[key] = old
                self._write()

    def remove(self, key, game_id, name):
        """Take one result off a board (somebody was just trying things out)."""
        def keep(r):
            return not (r.get("game") == game_id and r["name"] == name)
        if key in self.boards:
            self.boards[key] = [r for r in self.boards[key] if keep(r)]
            if self._before and self._before[1] == key:
                self._before = (*self._before[:2], [r for r in self._before[2] if keep(r)])
            self._write()

    def view(self, key):
        if key not in BOARDS:
            return None
        game, name, how, cols, _ = BOARDS[key]
        return {"key": key, "game": game, "name": name, "how": how,
                "cols": [list(c) for c in cols], "rows": [dict(r) for r in self.boards.get(key, [])]}

    def all(self):
        return [self.view(k) for k in BOARDS]

    def _write(self):
        try:
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.boards, f)
            os.replace(self.path + ".tmp", self.path)
        except OSError:
            pass
