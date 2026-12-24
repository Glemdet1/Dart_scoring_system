"""What the games have in common that are not X01 or Cricket (modes.py lists them all)."""


def option(options, key, default, low, high):
    """A number that was chosen in the menu, kept between low and high."""
    try:
        return min(high, max(low, int((options or {}).get(key, default))))
    except (TypeError, ValueError, OverflowError):
        return default


def rounds_of(options):
    return option(options, "len", 8, 1, 20)


class Rules:
    """A game keeps what is settled (finished turns). The darts of the turn in progress live in the Game, and everything
    about them is worked out again from their labels each time: a dart that is corrected by hand simply gives a new
    result, and nothing has to be undone. A game never keeps a reference to the Game, which copies it to be able to take
    a win back. The players are numbers, 0 to 3. Every game has at least end_turn, done and to_dict."""
    kind = ""
    points = ()             # everybody's score
    final = None            # what the darts of the last turn did, kept for the screen when the game is over
    hiding = False          # True while the players must do something before the first dart (Battleships) ...
    start_text = "GAME ON"  # ... which is shouted instead of this

    def new_turn(self, i):
        """Player i is next. (Can come twice before the first dart, when the players choose who starts.)"""

    def limit(self, game):
        """How many darts this turn has."""
        return 3

    def done(self, game):
        """Is the game over with the darts that are in the board now?"""
        raise NotImplementedError

    def before_end(self, game):
        """The turn is about to be settled."""

    def end_turn(self, game):
        """Settle the turn: (history entry, the winner's number or None while the game goes on)."""
        raise NotImplementedError

    def to_dict(self, game):
        """What the scoreboard shows."""
        raise NotImplementedError

    def is_out(self, i):
        """Players who are out of the game are skipped."""
        return False

    def corrected(self, game, before, was_over):
        """A dart of this turn was corrected by hand. before: the labels until now, was_over: the game had ended."""

    def last_turn(self, game, rounds):
        """Is this the last turn of a game with this many turns for everybody?"""
        return all(len(h) + (j == game.cur) >= rounds for j, h in enumerate(game.history))

    def score(self, i):
        return self.points[i]

    def best(self):
        """Everybody with the top score."""
        return [j for j, p in enumerate(self.points) if p == max(self.points)]

    def winners(self, game):
        return self.best()

    def event(self, entry, game):
        """A shout for the turn that was just settled: (kind, text), or None."""
        return None

    def end_event(self, game):
        """The shout at the end of the game: (kind, text, small text)."""
        w = self.winners(game)
        return ("win", "GAME OVER!" if len(game.names) == 1 else "IT'S A TIE!" if len(w) > 1 else "WINNER!",
                " and ".join(game.names[j] for j in w))
