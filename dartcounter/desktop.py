"""Dartcounter as a normal Windows program: its own window, no console and no browser needed.

The scoreboard page is shown inside the window (Microsoft Edge WebView2, part of Windows 11). The camera and the
scoring run in a background thread, exactly as in app.py. Phones and TVs can still open the web address."""
import html, os, socket, sys, threading, traceback

TITLE = "Dartcounter"

PAGE = """<!doctype html><meta charset="utf-8"><style>
html,body{height:100%;margin:0;background:#0a0e14;color:#eef3f8;font-family:"Segoe UI",sans-serif}
body{display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center}
h1{font-size:44px;margin:0 0 12px}p{font-size:20px;color:#8796a8;max-width:34em;line-height:1.5;margin:0}
i{width:34px;height:34px;margin-top:34px;border:4px solid #263243;border-top-color:#38bdf8;border-radius:50%;
animation:s 1s linear infinite}@keyframes s{to{transform:rotate(360deg)}}</style>
<h1>TITLE</h1><p>TEXT</p><i></i>"""

PROBLEMS = {
    1: ("Camera not found", "Check that the camera is plugged in and that no other program (or the old Dartcounter) "
                            "is using it. Trying again by itself…"),
    2: ("No picture from the camera", "The camera was found but sends no picture. Close other programs that use it, "
                                      "or unplug it and plug it in again. Trying again by itself…"),
    3: ("Could not start the scoreboard", "The network port is in use by another program. Trying again…"),
}


def page(title, text):
    return PAGE.replace("TITLE", title).replace("TEXT", text)


def data_dir():
    """Where calibration.json and empty_board.png live: next to the program."""
    if getattr(sys, "frozen", False):
        here = os.path.dirname(sys.executable)
    else:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.access(here, os.W_OK) or _cannot_write(here):
        here = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), TITLE)
        os.makedirs(here, exist_ok=True)
    return here


def _cannot_write(folder):
    p = os.path.join(folder, ".write_test")
    try:
        with open(p, "w"):
            pass
        os.remove(p)
        return False
    except OSError:
        return True


def already_running():
    """True (and the other window comes to the front) if the program is already open."""
    if not sys.platform.startswith("win"):
        return False
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    already_running.mutex = k.CreateMutexW(None, False, "Dartcounter-desktop-app")   # held until the program ends
    if ctypes.get_last_error() != 183:      # ERROR_ALREADY_EXISTS
        return False
    u = ctypes.WinDLL("user32")
    u.FindWindowW.restype = ctypes.c_void_p
    hwnd = ctypes.c_void_p(u.FindWindowW(None, TITLE))
    if hwnd:
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)
        u.SetForegroundWindow(hwnd)
    return True


def free_port(first=8000):
    for port in range(first, first + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    return first


class Api:
    """What the page can ask of the window (window.pywebview.api)."""

    def __init__(self):
        self._window = None

    def toggle_fullscreen(self):
        self._window.toggle_fullscreen()


def main():
    if already_running():
        return 0
    folder = data_dir()
    os.chdir(folder)             # (config.py uses paths relative to the current folder)
    if sys.stdout is None or getattr(sys, "frozen", False):
        sys.stdout = sys.stderr = open("dartcounter.log", "w", encoding="utf-8", buffering=1)

    import webview
    from .app import main as run_engine

    stop, finished = threading.Event(), threading.Event()
    api = Api()
    window = api._window = webview.create_window(
        TITLE, html=page(TITLE, "Starting the camera…"), js_api=api, width=1280, height=800,
        min_size=(720, 520), maximized=True, background_color="#0a0e14")

    def engine():
        shown = None
        while not stop.is_set():
            port = free_port()
            try:
                rc = run_engine(["--no-gui", "--port", str(port)] + sys.argv[1:], stop=stop,
                                on_ready=lambda p: window.load_url(f"http://localhost:{p}/"))
                title, text = PROBLEMS.get(rc, ("The camera stopped", "Starting again…"))
            except (Exception, SystemExit) as e:  # noqa: BLE001
                traceback.print_exc()
                title, text = "Something went wrong", f"{html.escape(str(e))}<br>Details are in dartcounter.log."
            if stop.is_set():
                break
            if shown != title:
                window.load_html(page(title, text))
                shown = title
            stop.wait(3)
        finished.set()

    window.events.closed += stop.set
    threading.Thread(target=engine, daemon=True).start()
    webview.start(private_mode=False, storage_path=os.path.join(folder, "webview"))   # (remembers player names)
    stop.set()
    finished.wait(8)             # lets the camera go properly
    return 0