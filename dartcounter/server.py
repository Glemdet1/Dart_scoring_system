"""Web server: scoreboard, calibration page and their API."""
import json, math, os, socket, sys, threading

import cv2
import numpy as np

from .board import STEPS, compute_homography, overlay_data
from .calibration import save_calibration
from .config import EMPTY_FILE


from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ---- web scoreboard (shown on a TV / phone / second screen) -----------------
def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))      # nothing is sent; it only picks the right network card
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows "reuse address" lets two programs silently share one port; then the buttons reach the wrong one.
    allow_reuse_address = not sys.platform.startswith("win")


class ScoreServer:
    """Serves scoreboard.html and the game state; takes button presses (undo, new game ...) back."""

    def __init__(self, get_state, push_action, port=8000, calib=None):
        self.get_state, self.push_action, self.port = get_state, push_action, port
        self.calib = calib      # CalibApi: camera frame + calibration through the browser
        web = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
        html_path = os.path.join(web, "scoreboard.html")
        calib_path = os.path.join(web, "calibrate.html")
        outer = self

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

            def do_GET(self):
                path = self.path.split("?")[0]
                if path == "/api/state":
                    self._send(200, json.dumps(outer.get_state()).encode(), "application/json")
                elif path == "/api/frame.jpg" and outer.calib:
                    jpg = outer.calib.frame_jpeg()
                    if jpg is None:
                        self._send(503, b"no camera frame yet", "text/plain")
                    else:
                        self._send(200, jpg, "image/jpeg")
                elif path == "/api/calib" and outer.calib:
                    self._send(200, json.dumps(outer.calib.get()).encode(), "application/json")
                elif path in ("/", "/index.html"):
                    try:
                        with open(html_path, "rb") as f:
                            self._send(200, f.read(), "text/html; charset=utf-8")
                    except OSError:
                        self._send(404, b"web/scoreboard.html not found", "text/plain")
                elif path in ("/calibrate", "/calibrate.html"):
                    try:
                        with open(calib_path, "rb") as f:
                            self._send(200, f.read(), "text/html; charset=utf-8")
                    except OSError:
                        self._send(404, b"web/calibrate.html not found", "text/plain")
                else:
                    self._send(404, b"not found", "text/plain")

            def do_POST(self):
                if self.path == "/api/action":
                    try:
                        n = int(self.headers.get("Content-Length", 0))
                        if not 0 <= n <= 100000:
                            raise ValueError("body too large")
                        action = json.loads(self.rfile.read(n) or b"{}")
                        if not isinstance(action, dict):
                            raise ValueError("body must be a JSON object")
                        outer.push_action(action)
                        self._send(200, b"{}", "application/json")
                    except (ValueError, OSError):
                        self._send(400, b"{}", "application/json")
                elif self.path.split("?")[0] == "/api/calib" and outer.calib:
                    try:
                        n = int(self.headers.get("Content-Length", 0))
                        if not 0 <= n <= 100000:
                            raise ValueError("body too large")
                        body = json.loads(self.rfile.read(n) or b"{}")
                        if not isinstance(body, dict):
                            raise ValueError("body must be a JSON object")
                    except (ValueError, OSError) as e:
                        self._send(400, json.dumps({"ok": False, "error": f"bad request: {e}"}).encode(),
                                   "application/json")
                        return
                    try:
                        res = outer.calib.post(body)
                    except Exception as e:  # noqa: BLE001
                        res = {"ok": False, "error": f"calibration failed: {e}"}
                    self._send(200, json.dumps(res).encode(), "application/json")
                else:
                    self._send(404, b"not found", "text/plain")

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
        self._frame = None            # newest processed-size frame (never modified after it is stored)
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
            H = self.scorer.det.H if cal else None
            err = self.mean_error if cal else None
            size = [f.shape[1], f.shape[0]] if f is not None else None
        return {"frame_size": size, "steps": [{"label": s[0]} for s in STEPS],
                "has_calibration": cal, "mean_error_mm": err,
                "overlay": overlay_data(H) if H is not None else None}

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
        try:
            overlay = overlay_data(H)
        except Exception:  # noqa: BLE001
            return {"ok": False, "error": "could not compute a calibration from these points"}
        res = {"ok": True, "mean_error_mm": round(err, 3), "overlay": overlay, "saved": False}
        if body.get("save") is not True:
            return res
        if err > MAX_CALIB_ERR_MM and body.get("force") is not True:
            return {"ok": False, "needs_force": True, "mean_error_mm": round(err, 3),
                    "error": f"mean error {err:.1f} mm is above {MAX_CALIB_ERR_MM:.0f} mm: click more "
                             f"carefully (or send force:true to save anyway)"}
        with self.lock:
            save_calibration(H, err, clean, f.shape, self.source_name)
            self.scorer.set_calibration(H, f.shape)
            self.mean_error = err
        res["saved"] = True
        return res


def handle_action(a, scorer, game, frame, t, log=print):
    """A button press from the scoreboard page."""
    kind = a.get("type")
    if kind == "new":
        game.configure(a.get("mode", "501"), a.get("double_out", True), a.get("names", ["Player 1"]))
        game.started = True
        scorer.reset_darts()
        game._event("start", "GAME ON", "")
        log(f"          new game: {game.names} {'cricket' if game.cricket else game.start}")
    elif kind == "rematch":
        game.reset(rematch=True)
        scorer.reset_darts()
        game._event("start", "GAME ON", "")
    elif kind in ("set", "undo", "miss"):
        before = [l for l, _ in (game.turn or game.final_turn)]
        if kind == "set":
            try:
                scorer.set_dart(int(a.get("index", 0)), str(a.get("label", "Miss")))
            except (TypeError, ValueError):
                return
        elif kind == "undo":
            scorer.undo()
        else:
            scorer.add_miss()
        after = [l for l, _ in (game.turn or game.final_turn)]
        log(f"          corrected: {before} -> {after}")
    elif kind == "next":
        scorer.new_turn()
    elif kind == "reference":
        if not scorer.calibrated:
            log("          empty board picture refused: not calibrated yet")
            return
        scorer.set_empty(frame, t, scorer.last_full)
        cv2.imwrite(EMPTY_FILE, frame)
        log("          empty board picture updated")


