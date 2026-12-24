"""Messages: in the command window, or for the Windows app in dartcounter.log."""


class Log:
    saves_pictures = False           # (debug.py does)

    def log(self, msg):
        try:
            print(msg)
        except OSError:              # (the disk is full: the game goes on)
            pass

    def snap(self, tag, frame, full=None):
        """A dart was counted, corrected, or the board is empty: a moment to save the picture."""
