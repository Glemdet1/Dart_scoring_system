"""Web server: scoreboard, calibration page and their API."""
import json
import math
import os
import re
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

from .board import STEPS, compute_homography, overlay_data
from .calibration import forget_empty_board, save_calibration, save_empty_board

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
PAGES = {"/": "scoreboard.html", "/index.html": "scoreboard.html", "/calibrate": "calibrate.html", "/calibrate.html": "calibrate.html"}


def local_ip():
    """This computer's address in the home network."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))      # nothing is sent; it only picks the right network card
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


# files the pages may load: web/static/... (scripts, pictures) and web/sounds/... (the caller and the effects)
FILE_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
              ".jpg": "image/jpeg", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4"}


def web_file(web, path):
    """The file behind /static/x.js or /sounds/x.mp3, or None. Only plain names directly in those two folders."""
    parts = path.strip("/").split("/")
    if len(parts) != 2 or parts[0] not in ("static", "sounds") or not re.fullmatch(r"[A-Za-z0-9_-]+\.[a-z0-9]+", parts[1]):
        return None
    full = os.path.join(web, *parts)
    return full if os.path.splitext(full)[1] in FILE_TYPES and os.path.isfile(full) else None


def sound_list(web):
    try:
        return sorted(f for f in os.listdir(os.path.join(web, "sounds")) if web_file(web, "sounds/" + f))
    except OSError:
        return []


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 100       # a page asks for 30 files at once. (Normal is 5: the others were refused, and the page stayed empty)
    # On Windows "reuse address" lets two programs silently share one port; then the buttons reach the wrong one.
    allow_reuse_address = not sys.platform.startswith("win")

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):      # (not when a phone just went away in the middle of an answer)
            super().handle_error(request, client_address)


def _no_number(text):
    raise ValueError(f"{text} is not a number")


class ScoreServer:
    """Serves the pages and the game state; hands button presses (undo, new game ...) to push_action."""

    def __init__(self, get_state, push_action, port=8000, calib=None, get_boards=list):

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, data, code=200):
                self._send(code, json.dumps(data).encode(), "application/json")

            def do_GET(self):
                path = self.path.split("?")[0]
                file = os.path.join(WEB, PAGES[path]) if path in PAGES else web_file(WEB, path)
                if path == "/api/state":
                    self._json(get_state())
                elif path == "/api/leaderboards":
                    self._json(get_boards())
                elif path == "/api/sounds":
                    self._json(sound_list(WEB))
                elif path == "/api/calib" and calib:
                    self._json(calib.get())
                elif path == "/api/frame.jpg" and calib:
                    jpg = calib.frame_jpeg()
                    if jpg is None:
                        self._send(503, b"no camera picture", "text/plain")
                    else:
                        self._send(200, jpg, "image/jpeg")
                elif file and os.path.isfile(file):
                    with open(file, "rb") as f:
                        self._send(200, f.read(), FILE_TYPES[os.path.splitext(file)[1]])
                else:
                    self._send(404, b"not found", "text/plain")

            def do_POST(self):
                path = self.path.split("?")[0]
                # (what was sent is read first, also when it is refused: Windows can cut the connection before the answer otherwise)
                try:
                    n = int(self.headers.get("Content-Length", 0))
                    raw = self.rfile.read(n) if 0 <= n <= 100000 else None
                except (ValueError, OSError):
                    raw = None
                if path != "/api/action" and not (path == "/api/calib" and calib):
                    return self._send(404, b"not found", "text/plain")
                # Any website that is open on a device in the house could send something here, but a browser does not
                # let it send this type. So only our own pages can press buttons.
                if self.headers.get_content_type() != "application/json":
                    return self._json({"ok": False, "error": "bad request: not application/json"}, 415)
                try:
                    if raw is None:
                        raise ValueError("no body, or too large")
                    body = json.loads(raw or b"{}", parse_constant=_no_number)
                    if not isinstance(body, dict):
                        raise ValueError("body must be a JSON object")
                except (ValueError, OSError) as e:
                    return self._json({"ok": False, "error": f"bad request: {e}"}, 400)
                if path == "/api/calib":
                    try:
                        return self._json(calib.post(body))
                    except (ValueError, ArithmeticError, cv2.error) as e:
                        return self._json({"ok": False, "error": f"calibration failed: {e}"})
                push_action(body)
                self._json({})

        self.httpd = _HTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()     # frees the port


MAX_CALIB_ERR_MM = 5.0


class CalibApi:
    """Calibration through the web page: newest camera frame, preview/save of a calibration.
    Called from the HTTP threads. Everything that touches the scorer happens under the main-loop lock."""

    def __init__(self, scorer, lock, source_name, mean_error=None):
        self.scorer, self.lock, self.source_name = scorer, lock, source_name
        self.mean_error = mean_error
        self._frame = None            # the newest picture (never modified after it is stored), None: camera lost
        self._jpg = (None, None)      # (frame it was made from, its jpeg)
        self._jlock = threading.Lock()

    def set_frame(self, frame):
        self._frame = frame

    def frame_jpeg(self):
        f = self._frame
        if f is None:
            return None
        with self._jlock:
            if self._jpg[0] is not f:
                ok, buf = cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ok:
                    return None
                self._jpg = (f, buf.tobytes())
            return self._jpg[1]

    def get(self):
        f = self._frame
        with self.lock:
            cal = self.scorer.calibrated
            H, err = self.scorer.det.H, self.mean_error
        return {"frame_size": [f.shape[1], f.shape[0]] if f is not None else None, "steps": [{"label": s[0]} for s in STEPS],
                "has_calibration": cal, "mean_error_mm": err if cal else None, "overlay": overlay_data(H, f) if cal else None}

    def post(self, body):
        f = self._frame
        if f is None:
            return {"ok": False, "error": "no camera picture yet"}
        h, w = f.shape[:2]
        pts = body.get("points")
        if not isinstance(pts, list) or len(pts) != len(STEPS):
            return {"ok": False, "error": f"need exactly {len(STEPS)} points"}
        clean = []
        for i, p in enumerate(pts):
            if (not isinstance(p, (list, tuple)) or len(p) != 2
                    or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in p)):
                return {"ok": False, "error": f"point {i + 1} must be [x, y] numbers"}
            x, y = float(p[0]), float(p[1])
            if not (math.isfinite(x) and math.isfinite(y)):
                return {"ok": False, "error": f"point {i + 1} is not a finite number"}
            if not (0 <= x < w and 0 <= y < h):
                return {"ok": False, "error": f"point {i + 1} is outside the picture ({w}x{h})"}
            clean.append((x, y))
        if len(set(clean)) < len(clean):
            return {"ok": False, "error": "two points are at exactly the same place"}
        H, err = compute_homography(clean, [s[1] for s in STEPS])
        if H is None or not np.all(np.isfinite(H)) or err is None or not math.isfinite(err) \
                or abs(np.linalg.det(H)) < 1e-12 or np.linalg.cond(H) > 1e12:
            return {"ok": False, "error": "could not compute a calibration from these points"}
        res = {"ok": True, "mean_error_mm": round(err, 3), "overlay": overlay_data(H, f), "saved": False}
        if body.get("save") is not True:
            return res
        if err > MAX_CALIB_ERR_MM:
            return {"ok": False, "mean_error_mm": round(err, 3),
                    "error": f"mean error {err:.1f} mm is above {MAX_CALIB_ERR_MM:.0f} mm: click more carefully"}
        with self.lock:
            try:
                save_calibration(H, err, clean, f.shape, self.source_name)
            except OSError as e:
                return {"ok": False, "error": f"could not save it: {e}"}
            self.scorer.set_calibration(H, f.shape)
            forget_empty_board()          # (it was taken before the camera or the board moved)
            self.mean_error = err
        res["saved"] = True
        return res


def _bots_turn(a, game):
    """Is this a button for the turn in progress, while the bot is throwing? Its darts cannot be corrected."""
    kind = a.get("type")
    if kind == "set":
        try:
            return game.bot_dart(int(a.get("index", 0)))
        except (TypeError, ValueError):
            return False
    return kind in ("undo", "miss", "next") and game.bot_up


def handle_action(a, scorer, game, frame, debug):
    """A button press from the scoreboard page. frame: the newest picture, None while the camera is lost."""
    kind = a.get("type")
    if _bots_turn(a, game):
        if kind == "next" and not game.finished:
            scorer.play_bot(0, at_once=True)
        return
    if kind == "new" and a.get("tournament"):
        game.tournament(a.get("mode", "501"), a.get("double_out", True), a.get("names", []), a.get("options"))
        scorer.reset_darts()
        debug.log(f"          new game: tournament ({game.tour.kind}), {game.tour.names} {game.mode}, legs: {game.to_win}")
    elif kind == "new" or kind == "match" and game.hold and game.tour.now is not None:
        if kind == "new":
            game.configure(a.get("mode", "501"), a.get("double_out", True), a.get("names", ["Player 1"]),
                           a.get("options"))
        game.started, game.hold = True, False
        scorer.reset_darts()
        start = a.get("start") or game.options.get("start", "order")       # (a tournament keeps it for all its matches)
        if start == "bull" and len(game.names) > 1:
            game.begin_bull()
        elif start == "coin" and len(game.names) > 1:
            game.coin_flip()
        else:
            game.start_event()
        debug.log(f"          new game: {game.names} {game.mode}, start: {start}, legs: {game.to_win}"
                  + (f" -> {game.names[game.cur]}" if start == "coin" else ""))
    elif kind == "starter":
        try:
            scorer.choose_starter(int(a.get("index", -1)))
        except (TypeError, ValueError):
            return
    elif kind == "rematch" and game.finished:        # (not twice, when the button is tapped twice)
        if game.goes_on:
            scorer.go_on()
        elif game.tour:                              # (the same players again, with a new draw)
            game.tournament(game.mode, game.double_out, game.tour.names, game.options)
            scorer.reset_darts()
        else:
            game.reset(rematch=True)
            scorer.reset_darts()
            game.start_event()
    elif kind == "ships":
        if game.hide_ships(a.get("player"), a.get("spots")):
            debug.log(f"          {game.names[a['player']]} has hidden the ships")
            if not game.special.hiding:
                scorer.reset_darts()          # darts thrown while the ships were being hidden do not count
    elif kind in ("set", "undo", "miss"):
        # (with debug pictures on, every correction is saved with what the camera saw, so that it can be reproduced)
        seen = [lab for _, lab in scorer.tips]
        before = [l for l, _ in (game.turn or game.final_turn)]
        if kind == "set":
            try:
                scorer.set_dart(int(a.get("index", 0)), str(a.get("label", "Miss")))
                if game.bot:
                    game.bot.due = None           # (time to look at it, or for the next correction)
            except (TypeError, ValueError):
                return
        elif kind == "undo":
            scorer.undo()
        else:
            scorer.add_miss()
        after = [l for l, _ in (game.turn or game.final_turn)]
        debug.log(f"          EDIT ({kind}): counted {before} -> {after} | camera saw {seen}")
        debug.snap("edit", frame, scorer.last_full)
    elif kind == "confirm":
        # "was it counted right?" after a turn that scores nothing (a bust): yes. Logged, so that the turn's
        # darts can be trusted when the detection is tested on these pictures
        darts = [l for l, _ in game.turn]
        if darts:
            scorer.confirmed = tuple(darts)
            debug.log(f"          CONFIRM: counted right {darts}")
    elif kind == "forget":                  # take a result off a leaderboard
        if game.leaderboards:
            game.leaderboards.remove(str(a.get("board")), a.get("game"), a.get("name"))
    elif kind == "next":
        scorer.new_turn()
    elif kind == "snap":
        note = str(a.get("note", "")).strip()[:300]
        if note:
            debug.log(f"          NOTE: {note}")
        debug.snap("manual", frame, scorer.last_full)
    elif kind == "keep_reference":          # at program start: go on with the last empty board picture
        if scorer.calibrated and scorer.det.ref is not None:
            scorer.need_empty = False
            debug.log("          empty board picture: the last one is used")
    elif kind == "reference":
        no = "no camera picture" if frame is None else "not calibrated yet" if not scorer.calibrated else \
             "too dark" if scorer.too_dark(frame) else None
        if no:
            debug.log(f"          empty board picture refused: {no}")
            scorer.need_empty = True            # (the page asks for it again, and says what is wrong)
            return
        scorer.set_empty(frame, scorer.last_full)
        save_empty_board(frame)
        debug.log("          empty board picture updated")
        debug.snap("empty", frame, scorer.last_full)


