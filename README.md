# Dart scoring system

Python/OpenCV program that counts darts automatically from a USB camera, with a live scoreboard in the browser
(PC, phone or TV). One camera, no special hardware.

## The Windows program
Make it once: install Python (python.org), then double-click `build_app.bat`. It takes a few minutes and makes
`Dartcounter program\Dartcounter.exe`. From then on, double-click that exe. It opens in its own window: no Python,
command window or browser needed. Close the window to stop it. Right-click the exe > *Show more options* > *Send to* >
*Desktop* for a shortcut.
- You can move the whole `Dartcounter program` folder anywhere, but keep the exe and `_internal` together.
- `calibration.json`, `empty_board.png` and `dartcounter.log` (look here if something goes wrong) are in that folder.
- Phone or TV: open the address shown at the top of the window. Windows may ask once to allow network access.
- Another camera: add ` --source 1` after the exe in the shortcut's *Target*.
- After changing the code, run `build_app.bat` to make the program again (your calibration is kept).

## Running from the source code (Windows)
1. Install Python, then the packages: `py -m pip install -r requirements.txt`
2. Double-click `Start Dartcounter.bat` (or run `py -m dartcounter`). The window shows an address, open it in a browser.
3. First time, or when the camera/board has moved: open the scoreboard page, press **Calibrate** and follow the steps
   (click 9 points on the board, save, then take a picture of the empty board).
4. Choose players and game on the scoreboard page and throw.

## Raspberry Pi behind the TV
To play without a PC: plug the camera into a Raspberry Pi connected to the TV. The scoreboard then starts full screen
by itself. See [`pi/README.md`](pi/README.md) for the shopping list and setup.

## Features
- 1-4 players, 501 / 301 / 701 and Cricket, double or straight out, checkout suggestions
- Tap any dart on the scoreboard to correct it, or add one the camera missed
- Calibration in the browser (`/calibrate`), also works from a phone
- Add `?tv=1` to the address to hide the buttons (for a TV)
- Camera: `--source 1` picks another camera, `--source video.mp4` runs on a recorded video, `--help` shows the rest

## Folders
| Path | What it is |
|---|---|
| `dartcounter/` | the program (Python package) |
| `dartcounter/detector.py` | finds the darts: picture difference against the empty board, geometry, tip refinement |
| `dartcounter/scorer.py` | turns detections into scores, locks counted darts, finds out when darts are removed |
| `dartcounter/game.py` | game rules (501/301/701, Cricket, checkouts, undo) |
| `dartcounter/server.py` | web server: scoreboard, calibration API |
| `dartcounter/desktop.py`, `app/`, `build_app.bat` | the Windows program: window, icon, build script |
| `web/` | `scoreboard.html` and `calibrate.html` |
| `helpers/`, `models/` | optional helper detector (see below) |
| `pi/` | Raspberry Pi setup: installer, auto start, full-screen scoreboard on the TV |
| `tests/` | small tests |

Files created while you use it (not part of the repository): `calibration.json`, `empty_board.png`.

## Optional helper detector
The classic method (picture difference + geometry) can miss darts that hang at the very top edge or sit very close
together. A trained object detector can help: `helpers/extra_detector_onnx.py` (YOLOX-tiny, Apache-2.0, needs
`py -m pip install onnxruntime` or `Install helper detector.bat`, and `models/dart_yolox.onnx`). The helper only ADDS
darts the classic method missed; the tip is still found by the classic method. Use `--helper off` to switch it off or
`--helper file.py` to pick a file that defines `load()` and returns an object with `boxes(frame)` (a list of
`(x0, y0, x1, y1)` around every dart in the full camera picture).

`models/dart_yolox.onnx` is a YOLOX-tiny model (Apache-2.0, see `NOTICE`) fine-tuned on pictures of one particular board and
camera setup, so it may help less on yours. A YOLO (ultralytics) based helper would also work, but ultralytics and models
trained with it are AGPL-3.0, so such files are not part of this repository.

## Tests
```
python tests/test_basic.py        # board geometry, game rules, dart counting on made-up pictures
tests/videos.sh path/to/videos    # videos named after the darts hit, e.g. 5_20_D20.mp4
```

## License
MIT, see `LICENSE` and `NOTICE`.
