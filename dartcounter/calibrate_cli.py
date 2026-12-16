"""Old calibration tool in an OpenCV window (the browser page /calibrate does the same)."""
import argparse, sys

import cv2
import numpy as np

from .board import STEPS, compute_homography, draw_loupe, draw_overlay, put_text, score_from_board
from .calibration import load_calibration, save_calibration
from .camera import Source


WIN = "Dart calibration"


class App:
    def __init__(self):
        self.mouse = (0, 0)
        self.points = []
        self.click_pending = None

    def on_mouse(self, event, x, y, flags, param):
        self.mouse = (x, y)
        if event == cv2.EVENT_LBUTTONDOWN:
            self.click_pending = (x, y)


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

