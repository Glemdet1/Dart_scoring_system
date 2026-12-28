"""Program start: the command line, and the main loop from camera picture to scoreboard."""
import argparse
import ctypes
import os
import sys
import threading
import time
import traceback
import webbrowser

import numpy as np

from .calibration import load_calibration, load_empty_board
from .camera import Source
from .config import HIGHSCORE_FILE
from .detector import load_helper
from .game import Game
from .leaderboard import Leaderboards
from .log import Log
from .scorer import Scorer
from .server import CalibApi, ScoreServer, handle_action, local_ip

try:
    from .debug import DebugSaver
except ImportError:      # (the version on GitHub is without the debug pictures)
    DebugSaver = None

HELPER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "helpers", "extra_detector_onnx.py")


def arguments(argv):
    ap = argparse.ArgumentParser(prog="py -m dartcounter")
    ap.add_argument("--source", default="0", help="number of the camera, or a video file")
    ap.add_argument("--max-width", type=int, default=1280, help="the picture is made this small for the detection")
    ap.add_argument("--capture-size", default="1920x1080", help="picture size asked of the camera, or 'default'")
    ap.add_argument("--game", default="501", help="501, 301, ... or cricket (can be changed on the scoreboard page)")
    ap.add_argument("--players", type=int, default=1, help="number of players (1v1 = 2)")
    ap.add_argument("--names", default="", help="names separated by commas, e.g. Alice,Bob")
    ap.add_argument("--straight-out", action="store_true", help="no double needed to finish")
    ap.add_argument("--port", type=int, default=8000, help="port of the web scoreboard")
    ap.add_argument("--no-server", action="store_true", help="do not start the web scoreboard")
    ap.add_argument("--no-gui", action="store_true", help="do not open the scoreboard in a browser on this computer")
    ap.add_argument("--auto-empty", action="store_true",
                    help="video files: the first 1.5 seconds show the empty board")
    ap.add_argument("--no-debug", action="store_true",
                    help="do not save pictures of every counted dart to the debug folder" if DebugSaver else argparse.SUPPRESS)
    ap.add_argument("--helper", default="auto",
                    help="python file with a helper detector (see README); 'off' to use none")
    return ap.parse_args(argv)


def main(argv=None, stop=None, on_ready=None):
    """Runs until the program is closed or `stop` (a threading.Event) is set. Returns 0, 1 (no camera), 2 (camera gives no
    picture) or 3 (no web server). The Windows app (desktop.py) passes `stop` and `on_ready(port)`, called once the
    scoreboard can be opened; it keeps waiting for a lost camera."""
    opened = []           # what must be closed again, whatever happens
    try:
        return _run(arguments(argv), stop, on_ready, opened)
    except KeyboardInterrupt:
        return 0
    finally:
        for close in reversed(opened):
            close()


def _run(args, stop, on_ready, opened):
    H, size, calib_err = load_calibration()
    cap_size = None if args.capture_size == "default" else tuple(int(v) for v in args.capture_size.lower().split("x"))
    src = Source(args.source, args.max_width, cap_size)
    opened.append(src.release)
    if not src.opened():
        print("Could not open the video source.")
        return 1
    first = next((f for f in (src.read() for _ in range(4)) if f is not None), None)       # (some cameras start slowly)
    if first is None:
        print("No pictures from the source.")
        return 2
    if not src.is_file:
        print(f"Camera: {src.size()}")
    if H is not None and [first.shape[1], first.shape[0]] != size:
        print("The picture size differs from the calibration. Calibrate again.")
        H = None
    if H is None and args.no_server:
        print("Not calibrated: start without --no-server and calibrate in the browser.")
        return 1

    names = [n.strip() for n in args.names.split(",") if n.strip()]
    names += [f"Player {i + 1}" for i in range(len(names), max(args.players, 1))]
    game = Game(args.game, not args.straight_out, names)
    game.leaderboards = Leaderboards(HIGHSCORE_FILE)
    debug = DebugSaver() if DebugSaver and not args.no_debug else Log()
    scorer = Scorer(H, first.shape, game, log=debug.log, snap=debug.snap)
    scorer.helper = _helper(args.helper, debug)
    lock = threading.RLock()       # held while the scorer or the game is used
    actions = []                   # the buttons that were pressed on the page
    calib = CalibApi(scorer, lock, args.source, calib_err)
    calib.set_frame(first)
    status = {"still": False, "fps": 0.0, "camera": True, "dark": False}
    phone_url = None

    def get_state():
        with lock:
            ref = scorer.calibrated and scorer.det.ref is not None
            return dict(
                game.to_dict(scorer.positions()), url=phone_url,
                # (a bust turn whose darts you confirmed: the question "was it counted right?" is answered)
                confirmed=bool(game.turn) and scorer.confirmed == tuple(l for l, _ in game.turn),
                status={"calibrated": scorer.calibrated, "ready": ref, "still": status["still"], "clear": scorer.wait_clear,
                        "camera": status["camera"], "fps": round(status["fps"], 1), "clock": round(game.time_used(game.cur)),
                        # at program start: the picture of the empty board must be taken first (or the last one kept)
                        "start": scorer.calibrated and scorer.need_empty, "last": ref, "dark": status["dark"],
                        "debug": debug.saves_pictures})

    def get_boards():
        with lock:
            return game.leaderboards.all()

    if not args.no_server:
        try:
            server = ScoreServer(get_state, actions.append, args.port, calib, get_boards)
            opened.append(server.stop)
        except OSError as e:
            print(f"Could not start the scoreboard ({e}). Is the port already in use? Try --port 8001")
            return 3
        ip = local_ip()
        phone_url = None if ip.startswith("127.") else f"http://{ip}:{args.port}"     # (shown on the scoreboard page)
        print(f"Scoreboard: http://localhost:{args.port}" + (f" (on the TV or a phone: {phone_url})" if phone_url else ""))
        if H is None:
            print("NOT CALIBRATED: open the scoreboard page and calibrate there; scoring is off until then.")
        if not args.no_gui:
            webbrowser.open(f"http://localhost:{args.port}/")

    idx = 0                        # pictures so far
    if src.is_file:
        if args.auto_empty:
            frames = [f for f in [first] + [src.read() for _ in range(int(1.5 * src.fps))] if f is not None]
            idx = len(frames) - 1
            scorer.set_empty(np.median(np.stack(frames[::3]), axis=0).astype(np.uint8))
    else:
        last = load_empty_board(first.shape)
        if last is not None:
            scorer.set_empty(last)
        scorer.need_empty = not args.no_server       # (asked for on the page)
    if on_ready:
        on_ready(args.port)

    start = now = seen = time.time()
    awake = 0                      # when the computer was last told that somebody is playing
    error = None                   # the last error in the log
    while not (stop and stop.is_set()):
        frame = src.read()
        if frame is None and src.is_file:
            break
        t = time.time() - start
        if frame is None or (frame.shape != first.shape and not src.is_file):       # nothing, or not the size it is calibrated for
            if not on_ready and time.time() - seen > 60:
                debug.log("Camera gives no picture - stopping")
                break
            frame = None           # (camera.py keeps trying to open it again; the buttons go on working)
            time.sleep(0.05)
        else:
            idx += 1
            before, now = now, time.time()
            seen, fps = now, 1.0 / max(1e-3, now - before)
            status["fps"] = 0.9 * status["fps"] + 0.1 * fps if status["fps"] else fps
            if src.is_file:
                t = idx / src.fps
            if scorer.need_empty and scorer.calibrated and idx % 10 == 0:
                status["dark"] = scorer.too_dark(frame)
        status["camera"] = frame is not None
        calib.set_frame(frame)
        if frame is not None and not status["still"] and now - awake > 20:
            awake = now
            _stay_awake()
        try:
            with lock:
                status["still"] = frame is not None and scorer.process(frame, t, src.last_full)
                while actions:
                    handle_action(actions.pop(0), scorer, game, frame, debug)
                scorer.play(t)
        except Exception:  # noqa: BLE001
            status["still"], text = False, traceback.format_exc()
            if text != error:      # (not the same one again for every picture)
                error = text
                debug.log("ERROR (continuing):\n" + text)
    if src.is_file:
        print("Final scores:", dict(zip(game.names, game.scores)), "| darts in current turn:", game.turn)
    return 0


def _stay_awake():
    """Something moves at the board, but darts are no key presses: without this Windows goes to sleep during a game."""
    if sys.platform.startswith("win"):
        ctypes.windll.kernel32.SetThreadExecutionState(3)      # the computer and the screen are in use


def _helper(choice, debug):
    """The helper detector (see README), or None if it is switched off or does not work here."""
    if choice.lower() == "off":
        return None
    path = HELPER if choice == "auto" else choice
    try:
        helper = load_helper(path)
        debug.log(f"Helper detector on ({os.path.basename(path)})")
        return helper
    except Exception as e:  # noqa: BLE001
        debug.log(f"Helper {os.path.basename(path)} not used ({e})")
        return None
