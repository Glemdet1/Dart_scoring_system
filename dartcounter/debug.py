"""Debug pictures and log file."""
import os, time

import cv2



class DebugSaver:
    """Writes debug/log.txt and a picture each time a dart is counted or the board empties,
    so that a wrong reading can be sent in and reproduced exactly."""

    def __init__(self, folder):
        self.folder, self.n = folder, 0
        if folder:
            os.makedirs(folder, exist_ok=True)
            self._tidy(folder)
            self.logfile = open(os.path.join(folder, "log.txt"), "a", encoding="utf-8")
            self.logfile.write(f"\n=== started {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")

    @staticmethod
    def _tidy(folder, keep_days=3, keep_log_bytes=300000):
        """Delete debug pictures older than a few days and trim the log, so the folder stays small."""
        try:
            limit = time.time() - keep_days * 86400
            for f in os.listdir(folder):
                p = os.path.join(folder, f)
                if f.lower().endswith(".jpg") and os.path.getmtime(p) < limit:
                    os.remove(p)
            lp = os.path.join(folder, "log.txt")
            if os.path.exists(lp) and os.path.getsize(lp) > keep_log_bytes:
                with open(lp, "rb") as fh:
                    fh.seek(-keep_log_bytes // 2, os.SEEK_END)
                    tail = fh.read()
                with open(lp, "wb") as fh:
                    fh.write(tail)
        except OSError:
            pass

    def log(self, msg):
        print(msg)
        if self.folder:
            self.logfile.write(msg + "\n")
            self.logfile.flush()

    def snap(self, tag, frame, t, full=None):
        if not self.folder:
            return
        self.n += 1
        name = f"{time.strftime('%H%M%S')}_{self.n:03d}_{tag}.jpg"
        cv2.imwrite(os.path.join(self.folder, name), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        if full is not None and tag in ("edit", "manual", "empty", "dart"):    # full camera resolution, to measure tips exactly
            cv2.imwrite(os.path.join(self.folder, name.replace(".jpg", "_full.jpg")), full,
                        [cv2.IMWRITE_JPEG_QUALITY, 92])
        self.log(f"          saved {name}")

    def save_empty(self, frame):
        if self.folder:
            cv2.imwrite(os.path.join(self.folder, "empty_board.png"), frame)


