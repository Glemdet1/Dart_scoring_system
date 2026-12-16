#!/usr/bin/env python3
"""
Dartboard calibration and overlay check.

Step 1 of the dart scorer: you click known points on the board once, the
program computes how your camera sees the board (a homography), saves it to
calibration.json, and then draws the scoring rings and numbers over the live
image so you can check that they line up. Hovering the mouse over the board
shows the score of that spot (e.g. T20, D16, 25, Bull 50).

Usage (Windows, in a terminal):
    pip install opencv-python numpy
    python dartboard_calibrate.py                  # USB camera 0
    python dartboard_calibrate.py --source 1       # a different camera
    python dartboard_calibrate.py --source clip.mp4   # test on a video file
    python dartboard_calibrate.py --recalibrate    # ignore saved calibration
"""
import argparse
import json
import math
import os
import sys
import threading
import time

import cv2
import numpy as np

WIN = "Dart calibration"
CALIB_FILE = "calibration.json"

# Standard dartboard, clockwise from the top. Radii in mm.
NUMBERS = [20, 1, 18, 4, 13, 6, 10, 15, 2, 17, 3, 19, 7, 16, 8, 11, 14, 9, 12, 5]
R_BULL_IN, R_BULL_OUT = 6.35, 15.9
R_TRIPLE_IN, R_TRIPLE_OUT = 99.0, 107.0
R_DOUBLE_IN, R_DOUBLE_OUT = 162.0, 170.0


def board_point(angle_deg, r):
    """Point on the flat board (mm). Origin = bull, x right, y down, 20 at top.
    Angle is measured clockwise from the top."""
    t = math.radians(angle_deg)
    return (r * math.sin(t), -r * math.cos(t))


def score_from_board(x, y):
    """Return (label, points) for a point in board coordinates (mm)."""
    r = math.hypot(x, y)
    if r <= R_BULL_IN:
        return "Bull 50", 50
    if r <= R_BULL_OUT:
        return "25", 25
    if r > R_DOUBLE_OUT:
        return "Miss", 0
    ang = math.degrees(math.atan2(x, -y)) % 360
    n = NUMBERS[int(((ang + 9) % 360) // 18)]
    if R_TRIPLE_IN < r <= R_TRIPLE_OUT:
        return f"T{n}", 3 * n
    if R_DOUBLE_IN < r:
        return f"D{n}", 2 * n
    return f"{n}", n


# ---- calibration targets ---------------------------------------------------
# The four wires between segments that are 90 degrees apart.
BOUNDARIES = [("20 and 1", 9), ("6 and 10", 99), ("3 and 19", 189), ("11 and 14", 279)]


def build_steps():
    steps = []
    for r, what in [(R_DOUBLE_OUT, "OUTER edge of the DOUBLE ring"),
                    (R_TRIPLE_OUT, "OUTER edge of the TRIPLE ring")]:
        for name, ang in BOUNDARIES:
            steps.append((f"{what}, on the wire between {name}", board_point(ang, r)))
    steps.append(("exact CENTER of the bullseye", (0.0, 0.0)))
    return steps


STEPS = build_steps()


def compute_homography(img_pts, board_pts):
    src = np.array(img_pts, dtype=np.float32)
    dst = np.array(board_pts, dtype=np.float32)
    H, _ = cv2.findHomography(src, dst, 0)
    if H is None:
        return None, None
    back = cv2.perspectiveTransform(src.reshape(-1, 1, 2), H).reshape(-1, 2)
    err = float(np.mean(np.linalg.norm(back - dst, axis=1)))
    return H, err


# ---- video source ----------------------------------------------------------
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


# ---- drawing helpers -------------------------------------------------------
def put_text(img, text, org, scale=0.6, color=(255, 255, 255), thick=1):
    x, y = org
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1), (0, -2), (0, 2), (-2, 0), (2, 0)):
        cv2.putText(img, text, (x + dx, y + dy), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thick, cv2.LINE_AA)
    cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def draw_loupe(img, pos, size=40, zoom=6):
    h, w = img.shape[:2]
    x = int(min(max(pos[0], 0), w - 1))
    y = int(min(max(pos[1], 0), h - 1))
    half = size // 2
    padded = cv2.copyMakeBorder(img, half, half, half, half, cv2.BORDER_CONSTANT)
    crop = padded[y:y + size, x:x + size]
    big = cv2.resize(crop, (size * zoom, size * zoom), interpolation=cv2.INTER_CUBIC)
    c = size * zoom // 2
    cv2.line(big, (c, 0), (c, c - 8), (0, 255, 255), 1)
    cv2.line(big, (c, c + 8), (c, size * zoom), (0, 255, 255), 1)
    cv2.line(big, (0, c), (c - 8, c), (0, 255, 255), 1)
    cv2.line(big, (c + 8, c), (size * zoom, c), (0, 255, 255), 1)
    cv2.rectangle(big, (0, 0), (size * zoom - 1, size * zoom - 1), (255, 255, 255), 2)
    bh, bw = big.shape[:2]
    ox = w - bw - 10 if x < w // 2 else 10
    img[10:10 + bh, ox:ox + bw] = big


def draw_overlay(img, H):
    Hinv = np.linalg.inv(H)

    def proj(pts):
        a = np.array(pts, dtype=np.float32).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(a, Hinv).reshape(-1, 2)

    rings = [(R_BULL_IN, (0, 0, 255)), (R_BULL_OUT, (0, 255, 0)),
             (R_TRIPLE_IN, (255, 200, 0)), (R_TRIPLE_OUT, (255, 200, 0)),
             (R_DOUBLE_IN, (0, 200, 255)), (R_DOUBLE_OUT, (0, 200, 255))]
    for r, col in rings:
        pts = proj([board_point(a, r) for a in np.linspace(0, 360, 181)])
        cv2.polylines(img, [pts.astype(np.int32)], True, col, 1, cv2.LINE_AA)
    for k in range(20):
        a = 9 + 18 * k
        p = proj([board_point(a, R_BULL_OUT), board_point(a, R_DOUBLE_OUT)]).astype(np.int32)
        cv2.line(img, tuple(p[0]), tuple(p[1]), (255, 0, 255), 1, cv2.LINE_AA)
    for k, n in enumerate(NUMBERS):
        p = proj([board_point(18 * k, 188)])[0]
        (tw, th), _ = cv2.getTextSize(str(n), cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        put_text(img, str(n), (int(p[0] - tw / 2), int(p[1] + th / 2)), 0.5, (0, 255, 255))


# ---- app -------------------------------------------------------------------
class App:
    def __init__(self):
        self.mouse = (0, 0)
        self.points = []
        self.click_pending = None

    def on_mouse(self, event, x, y, flags, param):
        self.mouse = (x, y)
        if event == cv2.EVENT_LBUTTONDOWN:
            self.click_pending = (x, y)


def load_calibration(shape):
    if not os.path.exists(CALIB_FILE):
        return None
    try:
        with open(CALIB_FILE) as f:
            d = json.load(f)
        if d["frame_size"] != [shape[1], shape[0]]:
            print("Saved calibration was made at a different resolution, recalibrate.")
            return None
        return np.array(d["H"], dtype=np.float64), d.get("mean_error_mm")
    except Exception as e:  # noqa: BLE001
        print("Could not load calibration:", e)
        return None


def save_calibration(H, err, img_pts, shape, source):
    with open(CALIB_FILE, "w") as f:
        json.dump({"frame_size": [shape[1], shape[0]], "H": H.tolist(),
                   "image_points": [list(map(float, p)) for p in img_pts],
                   "mean_error_mm": err, "source": str(source)}, f, indent=2)
    print(f"Saved {CALIB_FILE} (mean error {err:.2f} mm)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="camera index or video file")
    ap.add_argument("--max-width", type=int, default=1280, help="processing width")
    ap.add_argument("--capture-size", default="1920x1080", help="camera resolution, or 'default'")
    ap.add_argument("--recalibrate", action="store_true")
    args = ap.parse_args()

    cap_size = None
    if args.capture_size != "default":
        cap_size = tuple(int(v) for v in args.capture_size.lower().split("x"))
    src = Source(args.source, args.max_width, cap_size)
    if not src.opened():
        print("Could not open the video source. Try --source 1, or close other apps using the camera.")
        return 1

    app = App()
    cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)
    cv2.setMouseCallback(WIN, app.on_mouse)

    state, H, err, frozen, msg = "live", None, None, None, ""
    first = src.read()
    if first is None:
        print("No frames from the source.")
        return 1
    shape = first.shape
    if not args.recalibrate:
        loaded = load_calibration(shape)
        if loaded:
            H, err = loaded
            state = "verify"

    while True:
        if state in ("live", "verify"):
            frame = src.read()
            if frame is None:
                break
            show = frame.copy()
            if state == "live":
                put_text(show, "Make sure the whole board is visible (empty board is best).", (15, 30))
                put_text(show, "SPACE = freeze this frame and start calibration   Q = quit", (15, 58))
                if src.is_file:
                    put_text(show, "A / D = jump 2 s back / forward", (15, 86))
            else:
                draw_overlay(show, H)
                lab, pts = score_from_board(*cv2.perspectiveTransform(
                    np.array([[app.mouse]], dtype=np.float32), H)[0][0])
                put_text(show, f"{lab} = {pts}", (app.mouse[0] + 15, app.mouse[1] - 10), 0.8, (0, 255, 0), 2)
                put_text(show, f"Overlay check. Mean calibration error: {err:.2f} mm", (15, 30))
                if err is not None and err > 4:
                    put_text(show, "Error is high - try C and click more carefully", (15, 58), 0.6, (0, 0, 255))
                put_text(show, "C = recalibrate   Q = quit", (15, 86))
            cv2.imshow(WIN, show)
            key = cv2.waitKey(int(1000 / src.fps) if src.is_file else 1) & 0xFF
            if key in (ord("q"), 27):
                break
            if state == "live":
                if key == ord(" "):
                    frozen, app.points, state = frame.copy(), [], "click"
                elif key == ord("a"):
                    src.seek(-2)
                elif key == ord("d"):
                    src.seek(2)
            elif key == ord("c"):
                state = "live"
        else:  # click
            show = frozen.copy()
            for i, p in enumerate(app.points):
                cv2.circle(show, p, 4, (0, 255, 0), -1, cv2.LINE_AA)
                put_text(show, str(i + 1), (p[0] + 6, p[1] - 6), 0.5, (0, 255, 0))
            i = len(app.points)
            put_text(show, f"Point {i + 1} of {len(STEPS)}: click the {STEPS[i][0]}", (15, 30), 0.65, (0, 255, 255))
            put_text(show, "Left click = place   Z = undo   R = restart   ESC = back", (15, 58))
            draw_loupe(show, app.mouse)
            cv2.imshow(WIN, show)
            key = cv2.waitKey(15) & 0xFF
            if app.click_pending:
                app.points.append(app.click_pending)
                app.click_pending = None
                if len(app.points) == len(STEPS):
                    H, err = compute_homography(app.points, [s[1] for s in STEPS])
                    if H is None:
                        print("Calibration failed, try again.")
                        app.points = []
                    else:
                        save_calibration(H, err, app.points, shape, args.source)
                        state = "verify"
            if key == ord("z") and app.points:
                app.points.pop()
            elif key == ord("r"):
                app.points = []
            elif key == 27:
                state = "live"

    src.release()
    cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
