# Dart scoring system

Watches a dartboard with one USB camera, sees where every dart lands and keeps the score by itself. The scoreboard is a web
page: on the PC, on a phone or on the TV. No special hardware. Made with Python, OpenCV and plain JavaScript.

## Get started (Windows)
1. Download **`Dartcounter-Windows.zip`** from the [latest release](https://github.com/Glemdet1/Dart_scoring_system/releases/latest)
   and unzip it anywhere (right-click > *Extract All*).
2. Plug in the camera and double-click `Dartcounter.exe` in the `Dartcounter program` folder. It opens in its own
   window: no Python or command window needed. Close the window to stop it. Windows may warn about an unknown
   publisher the first time: click *More info* > *Run anyway*.
3. Go on with *Playing* below.

- Shortcut: right-click the exe > *Show more options* > *Send to* > *Desktop*.
- Keep the exe and the `_internal` folder together. Everything the program saves is next to the exe: `calibration.json`,
  `empty_board.png`, `highscores.json` (the leaderboards), `webview/` (player names and settings) and `dartcounter.log`
  (look here if something goes wrong).
- Another camera: add ` --source 1` after the exe in the shortcut's *Target*.

## Playing
1. The first time: press **Not calibrated yet: calibrate now** at the top and follow the steps. You click 9 points on the
   board, save, and take a picture of the empty board. This also works from a phone. When the camera or the board has moved,
   do it again with **Settings > Calibrate**.
2. Every time the program starts: turn on the light, take out all the darts and press **Take reference picture** (or
   **Use the last picture instead** if nothing has moved). Nothing counts before that.
3. Choose the players and a game, and throw. Pull the darts out, and it is the next player's turn.

- A dart was read wrong? Tap it on the scoreboard to correct it, or tap the next free place to add one the camera missed.
- On the TV or a phone (same Wi-Fi): open the address shown at the top of the window. Windows may ask once to allow network
  access. Add `?tv=1` to the address to hide the buttons.
- The sound comes from the web page. Turn it on only on the screen that should play it.
- Keys: F full screen, U undo, M miss, N next turn.

## Games
| | |
|---|---|
| Classic | Tournament for 3 to 8 players (group or knockout), 501 / 301 / 701 (double or straight out, with checkout suggestions, first to 1 to 10 legs, and against a bot if you like: 10 levels from 20 to 65 points per turn, and it can follow how well you play), Cricket, Shanghai, Halve-It, Killer |
| Training | Practise a finish, Around the clock, Doubles, Finish trainer, 9-dart high score |
| Party games | Overload, Wizard Duel, Boss Fight, The Floor is Lava, Battleships, Chain Reaction, Random Target, Chaos Cards, Cheers |

1 to 4 players (Battleships: 2, a tournament: up to 8). The first player starts, or you throw for the bull or flip a coin. The leaderboards keep the
10 best results of most games.

## Running from the source code
For changing the code, or on Mac and Linux.
1. Install Python, then the packages: `py -m pip install -r requirements.txt`
2. Double-click `Start Dartcounter.bat` (or run `py -m dartcounter`). The scoreboard opens in your browser.

`--source 1` picks another camera, `--source video.mp4 --auto-empty` runs on a recorded video that starts with an empty board,
and `--help` shows the rest.

To make the Windows program yourself: double-click `build_app.bat`. It takes a few minutes and makes
`Dartcounter program\Dartcounter.exe`. What you saved in that folder is kept.

## Raspberry Pi behind the TV
To play without a PC: plug the camera into a Raspberry Pi connected to the TV. The scoreboard then starts full screen
by itself. See [`pi/README.md`](pi/README.md) for the shopping list and setup.

## What is where
| Path | What it is |
|---|---|
| `dartcounter/detector.py` | finds the darts in the picture: what differs from the empty board, and where exactly the point is |
| `dartcounter/scorer.py` | makes scores of them: which darts are new, and when they are pulled out |
| `dartcounter/game.py` | players, turns, legs, corrections, 501 and Cricket |
| `dartcounter/tournament.py` | the tournament: who plays whom, the tables and the winner |
| `dartcounter/bot.py` | the bot: how well each level throws and what it aims at |
| `dartcounter/rules.py`, `modes.py` | what every other game is built on, and the list of games. Most have a file of their own |
| `dartcounter/server.py` | the web server: scoreboard, buttons, calibration |
| `dartcounter/desktop.py`, `app/`, `build_app.bat` | the Windows program: window, icon, build script |
| `web/` | the pages `scoreboard.html` and `calibrate.html`, their scripts (`static/`) and the sounds (`sounds/`) |
| `helpers/`, `models/` | the helper detector (see below) |
| `pi/` | Raspberry Pi: installer, automatic start, full-screen scoreboard on the TV |
| `tests/` | tests that need no camera |

## Helper detector (optional)
Comparing with the empty board can miss darts that hang at the very top edge or stand very close together. A small trained
model helps out there: `helpers/extra_detector_onnx.py` with `models/dart_yolox.onnx`. It only adds darts that the normal
method missed. The Windows program has it built in. From the source code, install it with `Install helper detector.bat`
(or `py -m pip install onnxruntime`).

The model (YOLOX-tiny, Apache-2.0, see `NOTICE`) was trained on pictures of one board and camera, so it may help less on yours.
`--helper off` switches it off, and `--helper file.py` uses your own: a file that defines `load()` and returns an object with
`boxes(frame)`, a list of `(x0, y0, x1, y1)` around every dart in the picture it is given. Models trained with ultralytics
YOLO would work too, but they are AGPL-3.0 and therefore not part of this repository.

## Tests
```
py tests/test_basic.py            # and every other tests/test_*.py: prints "ok" for each test
tests/videos.sh path/to/videos    # recorded videos named after the darts hit, e.g. 5_20_D20.mp4
```

## License
MIT, see `LICENSE`. `NOTICE` lists the model and the sounds.
