"""Camera or video file as a frame source."""
import sys, threading, time

import cv2



class Source:
    """Camera (read by a background thread so the picture never lags) or video file."""

    def __init__(self, src, max_width, cap_size, loop=True):
        self.loop = loop
        self.is_file = not str(src).isdigit()
        self.stop = False
        if self.is_file:
            self.cap = cv2.VideoCapture(src)
        else:
            idx = int(src)
            if sys.platform.startswith("win"):
                self.cap = cv2.VideoCapture(idx, cv2.CAP_DSHOW)
            else:
                self.cap = cv2.VideoCapture(idx)
            # MJPG keeps a full-HD USB camera at 30 fps (uncompressed video is far slower)
            self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            if cap_size:
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, cap_size[0])
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, cap_size[1])
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.max_width = max_width
        self.last_full = None
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        if self.fps > 120 or self.fps < 1:
            self.fps = 30.0
        self.latest, self.lock, self.new = None, threading.Lock(), threading.Event()
        if not self.is_file and self.cap.isOpened():
            self.thread = threading.Thread(target=self._reader, daemon=True)
            self.thread.start()

    def _reader(self):
        while not self.stop:
            ok, f = self.cap.read()
            if not ok:
                time.sleep(0.01)
                continue
            with self.lock:
                self.latest = f
            self.new.set()

    def opened(self):
        return self.cap.isOpened()

    def read(self):
        if self.is_file:
            ok, f = self.cap.read()
            if not ok and self.loop:  # loop the video
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, f = self.cap.read()
            if not ok:
                return None
        else:
            if not self.new.wait(2.0):
                return None
            with self.lock:
                f = self.latest
            self.new.clear()
            if f is None:
                return None
        h, w = f.shape[:2]
        self.last_full = f if w > self.max_width else None
        if w > self.max_width:
            s = self.max_width / w
            f = cv2.resize(f, (self.max_width, int(h * s)), interpolation=cv2.INTER_AREA)
        return f

    def seek(self, seconds):
        if self.is_file:
            t = self.cap.get(cv2.CAP_PROP_POS_MSEC) + seconds * 1000
            self.cap.set(cv2.CAP_PROP_POS_MSEC, max(0, t))

    def release(self):
        self.stop = True
        if not self.is_file and getattr(self, 'thread', None):
            self.thread.join(1.0)
        self.cap.release()


