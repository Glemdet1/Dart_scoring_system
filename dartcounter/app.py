"""Program start: command line, main loop."""
import argparse, os, sys, threading, time

import cv2
import numpy as np

from .config import WIN
from .calibration import load_calibration_file
from .camera import Source
from .config import CALIB_FILE, EMPTY_FILE
from .detector import load_helper
from .game import Game
from .hud import draw_hud
from .scorer import Scorer
from .server import CalibApi, ScoreServer, handle_action, local_ip


def main(argv=None, stop=None, on_ready=None):
    """Runs until the window is closed or `stop` (a threading.Event) is set. Returns 0, 1 (no camera),
    2 (camera gives no picture) or 3 (no web server). The desktop app (desktop.py) passes `stop` and
    `on_ready(port)`, called once the scoreboard can be opened; it keeps waiting for a lost camera."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0")
    ap.add_argument("--max-width", type=int, default=1280)
    ap.add_argument("--capture-size", default="1920x1080")
    ap.add_argument("--game", default="501", help="501, 301, ... or cricket (can be changed on the scoreboard page)")
    ap.add_argument("--port", type=int, default=8000, help="port of the web scoreboard")
    ap.add_argument("--no-pc-sound", action="store_true", help=argparse.SUPPRESS)   # old option, does nothing
    ap.add_argument("--no-debug", action="store_true", help=argparse.SUPPRESS)      # old option, does nothing
    ap.add_argument("--no-server", action="store_true", help="do not start the web scoreboard")
    ap.add_argument("--players", type=int, default=1, help="number of players (1v1 = 2)")
    ap.add_argument("--names", default="", help="names separated by commas, e.g. Alice,Bob")
    ap.add_argument("--straight-out", action="store_true", help="no double needed to finish")
    ap.add_argument("--auto-empty", action="store_true",
                    help="use the first 1.5 s of the source as the empty board (for test videos)")
    ap.add_argument("--no-gui", action="store_true", help="print results only (testing)")
    ap.add_argument("--empty-at", type=float, default=None,
                    help="use the picture at this many seconds as the empty board (test videos)")
    ap.add_argument("--loop", action="store_true",
                    help="start the video file again when it ends (testing; keeps the server running)")
    ap.add_argument("--helper", default="auto",
                    help="python file with an optional helper detector (see README). Default: the first of "
                         "extra_detector_yolo.py / extra_detector_onnx.py in the helpers folder that "
                         "exists and works; 'off' to switch it off")
    args = ap.parse_args(argv)

    H, size, calib_err = None, None, None
    if os.path.exists(CALIB_FILE):
        try:
            H, size, calib_err = load_calibration_file()
        except Exception as e:  # noqa: BLE001
            print(f"Could not read {CALIB_FILE} ({e}).")
            H = None
    else:
        print(f"{CALIB_FILE} not found.")
    cap_size = None if args.capture_size == "default" else \
        tuple(int(v) for v in args.capture_size.lower().split("x"))
    src = Source(args.source, args.max_width, cap_size, loop=args.loop)
    if not src.opened():
        print("Could not open the video source.")
        src.release()
        return 1
    first = src.read()
    if first is None:
        print("No frames from the source.")
        src.release()
        return 2
    if not src.is_file:
        print(f"Camera: {int(src.cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x"
              f"{int(src.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}")
    if H is not None and [first.shape[1], first.shape[0]] != size:
        print("The picture size differs from the calibration. Recalibrate with the same settings.")
        H = None
    if H is None and args.no_server:
        print("No usable calibration. Run dartboard_calibrate.py first (or start without --no-server "
              "and calibrate in the browser).")
        return 1

    names = [n.strip() for n in args.names.split(",") if n.strip()]
    count = max(args.players, len(names), 1)
    names += [f"Player {i + 1}" for i in range(len(names), count)]
    game = Game(args.game, not args.straight_out, names[:count])
    lock = threading.RLock()
    actions = []
    scorer_ref = {}
    log = print
    scorer = Scorer(H, first.shape, game, log=log)
    calib = CalibApi(scorer, lock, args.source, calib_err)
    calib.set_frame(first)
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "helpers")
    cands = ([] if args.helper.lower() == "off" else
             [os.path.join(here, n) for n in ("extra_detector_yolo.py", "extra_detector_onnx.py")]
             if args.helper == "auto" else [args.helper])
    for path in cands:
        if not os.path.exists(path):
            continue
        try:
            scorer.helper = load_helper(path)
            log(f"Helper detector on ({os.path.basename(path)})")
            break
        except Exception as e:
            log(f"Helper {os.path.basename(path)} not used ({e})")
    status = {"still": False, "fps": 0.0, "camera": True}
    phone_url = None

    def get_state():
        with lock:
            d = game.to_dict(scorer.positions())
            d["status"] = {"ready": scorer.calibrated and scorer.det.ref is not None, "still": status["still"],
                           "fps": round(status["fps"], 1), "clear": scorer.wait_clear,
                           "calibrated": scorer.calibrated, "camera": status["camera"]}
            d["calibrated"] = scorer.calibrated
            d["url"] = phone_url
            return d

    server, url = None, None
    if not args.no_server:
        try:
            server = ScoreServer(get_state, lambda a: actions.append(a), args.port, calib)
            ip = local_ip()
            url = f"http://{ip}:{args.port}"
            phone_url = None if ip.startswith("127.") else url     # shown on the scoreboard page
            print(f"Scoreboard: open {url} on the TV or a phone (on this pc: http://localhost:{args.port})")
            if H is None:
                print("NOT CALIBRATED: open the scoreboard page and calibrate there; scoring is off until then.")
        except OSError as e:
            print(f"Could not start the scoreboard server ({e}). Is the port already in use? Try --port 8001")
            if on_ready:
                src.release()
                return 3
    show_overlay = False
    if not args.no_gui:
        cv2.namedWindow(WIN, cv2.WINDOW_AUTOSIZE)

    idx = 0
    if args.empty_at is not None and src.is_file:
        src.cap.set(cv2.CAP_PROP_POS_MSEC, args.empty_at * 1000)
        scorer.set_empty(src.read(), 0.0, src.last_full)
        src.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    elif args.auto_empty:
        frames = [first]
        for _ in range(int(1.5 * src.fps)):
            f = src.read()
            idx += 1
            if f is not None:
                frames.append(f)
        scorer.set_empty(np.median(np.stack(frames[::3]), axis=0).astype(np.uint8))
    elif os.path.exists(EMPTY_FILE) and not src.is_file:
        img = cv2.imread(EMPTY_FILE)
        if img is not None and img.shape == first.shape:
            scorer.set_empty(img)
    elif src.is_file:
        src.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    if on_ready:
        on_ready(args.port)
    t0, fps, last = time.time(), 0.0, time.time()
    last_frame = time.time()
    while not (stop and stop.is_set()):
        frame = src.read()
        if frame is None:
            if src.is_file:
                break
            status["camera"] = False     # (camera.py keeps trying to open it again)
            if not on_ready and time.time() - last_frame > 60:
                log("Camera gives no picture - stopping")
                break
            time.sleep(0.05)
            continue
        last_frame, status["camera"] = time.time(), True
        calib.set_frame(frame)
        idx += 1
        now = time.time()
        t = idx / src.fps if src.is_file else now - t0
        fps = 0.9 * fps + 0.1 / max(1e-3, now - last) if fps else 1.0 / max(1e-3, now - last)
        last = now
        try:
            with lock:
                still = scorer.process(frame, t, src.last_full)
                while actions:
                    handle_action(actions.pop(0), scorer, game, frame, t, log)
        except Exception:
            import traceback
            log("ERROR in frame processing (continuing):\n" + traceback.format_exc())
            still = False
        status["still"], status["fps"] = still, fps
        if args.no_gui:
            if args.loop and src.is_file:
                time.sleep(1.0 / src.fps)    # keep a looped test video at normal speed
            continue
        show = frame.copy()
        draw_hud(show, scorer, still, show_overlay, scorer.det.H if scorer.calibrated else None,
                 None if src.is_file else fps, url)
        cv2.imshow(WIN, show)
        key = cv2.waitKey(int(1000 / src.fps) if src.is_file else 1) & 0xFF
        if key in (ord("q"), 27):
            break
        elif key == ord("b") and scorer.calibrated:
            scorer.set_empty(frame, t, scorer.last_full)
            cv2.imwrite(EMPTY_FILE, frame)
            print("Empty board saved.")
        elif key == ord("n"):
            with lock:
                scorer.new_turn()
        elif key == ord("m"):
            with lock:
                scorer.add_miss()
        elif key == ord("u"):
            with lock:
                scorer.undo()
        elif key == ord("r"):
            with lock:
                scorer.game.reset()
                scorer.reset_darts()
        elif key == ord("o"):
            show_overlay = not show_overlay

    if server:
        server.stop()
    if args.no_gui:
        print("Final scores:", dict(zip(game.names, game.scores)), "| darts in current turn:", game.turn)
    src.release()
    if not args.no_gui:
        cv2.destroyAllWindows()   # (not available in the headless OpenCV used on the Raspberry Pi)
    return 0


if __name__ == "__main__":
    sys.exit(main())

