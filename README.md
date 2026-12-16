# Dart scoring system

Python/OpenCV program that counts darts automatically from a USB camera, with a live scoreboard in the browser (PC, phone or TV).

## Getting started (Windows)
1. Install Python and the packages: `py -m pip install opencv-python numpy`
2. Run `Calibrate dartboard.bat` and click the 9 calibration points (creates `calibration.json`).
3. Run `Start Dartcounter.bat`, then open the address shown in the window in a browser.

## Features
- 1–4 players, 501 / 301 / 701 and Cricket, double or straight out, checkout suggestions
- Manual correction of darts in the browser (also saves a debug picture and log entry automatically)
- Voice: "Game on", "Game shot", "One hundred and eighty"
- Add `?tv=1` to the address to hide the buttons (for a TV)

## Files
- `dartscorer.py` – program and web server
- `scoreboard.html` – the scoreboard page
- `dartboard_calibrate.py` – calibration
- `calibration.json` – your camera/board setup (calibrate again if the camera moves)

## Optional helper detector
The classic method (picture difference + geometry) can miss darts that hang at the very top edge or sit very close
together. A trained object detector can help: put a Python file next to `dartscorer.py` that defines `load()` and returns
an object with `boxes(frame)` (a list of `(x0, y0, x1, y1)` around every dart in the full camera picture). The program
then ADDS darts the classic method missed; the tip is still found by the classic method. Use `--helper file.py` to pick a
file, or `--helper off`. By default the program looks for `extra_detector_yolo.py` or `extra_detector_torchvision.py`.

No model is included in this repository. A YOLO-based helper works well, but ultralytics (and models trained with it)
are AGPL-3.0 licensed, so it is not shipped here. `tools/build_detector_dataset.py` shows how the debug pictures can be
turned into a training set.

## License
MIT – see `LICENSE`.
