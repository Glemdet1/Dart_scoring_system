"""Dartcounter as a normal Windows program: its own window, no console and no browser needed.

The scoreboard page is shown inside the window (Microsoft Edge WebView2, part of Windows 11). The camera and the
scoring run in a background thread, exactly as in app.py. Phones and TVs can still open the web address."""
import html
import os
import socket
import sys
import threading
import traceback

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
    """Where everything is saved (calibration, high scores ...): next to the program."""
    if getattr(sys, "frozen", False):
        here = os.path.dirname(sys.executable)
    else:
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    test = os.path.join(here, ".write_test")
    try:
        with open(test, "w"):
            pass
        os.remove(test)
    except OSError:              # (in "Program Files", for example)
        here = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), TITLE)
        os.makedirs(here, exist_ok=True)
    return here


def already_running():
    """True (and the other window comes to the front) if the program is already open."""
    if not sys.platform.startswith("win"):
        return False
    import ctypes
    from ctypes import wintypes
    k, u = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32")
    k.CreateMutexW.restype = u.FindWindowW.restype = wintypes.HANDLE
    k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    u.IsIconic.argtypes = u.SetForegroundWindow.argtypes = [wintypes.HANDLE]
    u.ShowWindow.argtypes = [wintypes.HANDLE, ctypes.c_int]
    mutex = already_running.mutex = k.CreateMutexW(None, True, "Dartcounter-desktop-app")     # (ours until the program ends)
    if ctypes.get_last_error() != 183:      # ERROR_ALREADY_EXISTS
        return False
    window = u.FindWindowW(None, TITLE)
    if window:
        if u.IsIconic(window):
            u.ShowWindow(window, 9)
        u.SetForegroundWindow(window)
        return True
    # no window: the other one is just closing. Wait until it is gone, then start
    return k.WaitForSingleObject(mutex, 10000) not in (0, 0x80)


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
        try:
            os.replace("dartcounter.log", "dartcounter.old.log")      # (kept, in case the last time ended with an error)
        except OSError:
            pass
        sys.stdout = sys.stderr = open("dartcounter.log", "w", encoding="utf-8", buffering=1)

    import webview
    from .app import main as run_engine

    stop, finished = threading.Event(), threading.Event()
    api = Api()
    window = api._window = webview.create_window(
        TITLE, html=page(TITLE, "Starting the camera…"), js_api=api, width=1280, height=800,
        min_size=(720, 520), maximized=True, background_color="#0a0e14")

    shown = None                 # the message in the window, None: the scoreboard

    def ready(port):
        nonlocal shown
        shown = None
        window.load_url(f"http://localhost:{port}/")

    def engine():
        nonlocal shown
        while not stop.is_set():
            try:
                rc = run_engine(["--no-gui", "--port", str(free_port())] + sys.argv[1:], stop=stop, on_ready=ready)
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
