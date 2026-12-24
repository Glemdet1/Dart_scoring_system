"""Camera or video file as a source of pictures."""
import sys
import threading
import time

import cv2


class Source:
    """A camera (read by a background thread, so the picture never lags behind) or a video file."""

    def __init__(self, src, max_width, cap_size):
        self.src, self.max_width, self.cap_size = src, max_width, cap_size
        self.is_file = not str(src).isdigit()
        self.cap = cv2.VideoCapture(src) if self.is_file else self._open_camera()
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.fps = fps if 1 <= fps <= 120 else 30.0
        self.last_full = None        # the picture of the last read() at full size, if that is bigger than max_width
        self.latest, self.lock, self.new = None, threading.Lock(), threading.Event()
        self.stop, self.thread = False, None
        if not self.is_file and self.cap.isOpened():
            self.thread = threading.Thread(target=self._reader, daemon=True)
            self.thread.start()

    def _open_camera(self):
        idx = int(self.src)
        cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW) if sys.platform.startswith("win") else cv2.VideoCapture(idx)
        # MJPG keeps a full-HD USB camera at 30 fps (uncompressed video is far slower)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        if self.cap_size:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.cap_size[0])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.cap_size[1])
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def _reader(self):
        last_ok = time.time()
        while not self.stop:
            ok, f = self.cap.read()
            if ok:
                last_ok = time.time()
                with self.lock:
                    self.latest = f
                self.new.set()
                continue
            time.sleep(0.01)
            if time.time() - last_ok > 3:      # unplugged? open it again (the game goes on when it is back)
                self.cap.release()
                time.sleep(1)
                if not self.stop:
                    self.cap = self._open_camera()
                last_ok = time.time()

    def opened(self):
        return self.cap.isOpened()

    def size(self):
        """The size of the camera's own pictures: '2560x1440'."""
        return f"{int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}"

    def read(self):
        """The next picture, at most max_width wide. None at the end of the video, or if the camera gives nothing for 2 s."""
        if self.is_file:
            ok, f = self.cap.read()
            if not ok:
                return None
        else:
            if not self.new.wait(2.0):
                return None
            with self.lock:
                f = self.latest
            self.new.clear()
        h, w = f.shape[:2]
        if w <= self.max_width:
            self.last_full = None
            return f
        self.last_full = f
        return cv2.resize(f, (self.max_width, int(h * self.max_width / w)), interpolation=cv2.INTER_AREA)

    def release(self):
        self.stop = True
        if self.thread:
            self.thread.join(5.0)
        self.cap.release()
