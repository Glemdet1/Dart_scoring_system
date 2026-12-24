# Dart counter on a Raspberry Pi (plugged into the TV)

The Pi sits behind the TV and does everything: the camera is plugged into the Pi, and the TV shows the scoreboard full
screen. Switch the TV to the Pi's HDMI input when you play darts; no PC needed.

```
USB camera ──USB──> Raspberry Pi ──HDMI──> TV
                         ^
                    (phone on the same Wi-Fi: buttons / calibration, optional)
```

## 1. What to buy
| Item | Notes |
|---|---|
| **Raspberry Pi 5**, 4 GB | 8 GB is not needed. A Pi 4 also works, but is slower |
| **Official Raspberry Pi 27 W USB-C power supply** | Other phone chargers often give too little power for the Pi plus the camera |
| **Case with a fan** (for example the official case or the "Active Cooler") | The detection keeps the processor busy, so it needs cooling |
| **microSD card**, 32 GB or more, "A2" class | SanDisk / Samsung |
| **Micro-HDMI to HDMI cable** | The Pi 5 has *micro*-HDMI ports, not normal-size ones |
| Optional: small wireless keyboard with a touchpad | Only if you want to press the buttons on the TV instead of on your phone |

The camera cable has to reach from the board to the Pi. Up to 5 m of USB cable is fine. For a longer run, use an
*active* USB extension, or put the Pi near the board and use a longer HDMI cable to the TV instead.

## 2. Put Raspberry Pi OS on the card (on your PC)
1. Install **Raspberry Pi Imager** from raspberrypi.com/software and start it.
2. Device: *Raspberry Pi 5*. Operating system: **Raspberry Pi OS (64-bit)**, the normal version *with desktop*.
3. Click *Edit settings* when asked and set:
   - hostname: `dartpi`
   - a username and password
   - your Wi-Fi name and password, and your country
   - (Services tab) *Enable SSH* if you want to type commands from your PC instead of on a keyboard plugged into the Pi
4. Write the card, put it in the Pi, connect the TV, camera and power.

## 3. Install the dart counter (once)
Open a terminal on the Pi (or connect from your PC with `ssh <username>@dartpi.local`) and type:

```bash
git clone https://github.com/Glemdet1/Dart_scoring_system.git
```

```bash
cd Dart_scoring_system && bash pi/install.sh
```

```bash
sudo reboot
```

The installer takes about 5-10 minutes. It installs the Python packages, makes the dart counter start by itself, and
opens the scoreboard full screen on the TV every time the Pi starts. It also stops the screen from going black.

## 4. First time: calibrate
On your phone (same Wi-Fi), open **http://dartpi.local:8000**, press **Settings > Calibrate** and follow the steps: click
the 9 points on the board, save, then take the picture of the empty board. You can also do it on the TV with a mouse or
touchpad. Calibrate again whenever the camera or board has moved.

> If `dartpi.local` does not open on your phone (some Android phones), use the Pi's address instead: it is shown in
> your router's list of devices, or type `hostname -I` on the Pi.

## 5. Playing
Turn on the TV and the Pi, then switch the TV to the Pi's HDMI input. After about 30 seconds the scoreboard appears and
asks for a picture of the empty board: turn on the light, take out all the darts and press **Take reference picture** (or
**Use the last picture instead** if nothing has moved). Then choose the players and a game, and throw.
- Buttons (Menu, Undo dart, Next turn, Settings; tap a dart to correct it): on your phone at http://dartpi.local:8000, or on
  the TV with a wireless mouse or keyboard.
- With `TV_BUTTONS=no` in the settings (see below), the TV shows only the scores and your phone becomes the
  remote control.
- You can simply pull the power plug when you are done. To be extra careful with the SD card, first type
  `sudo poweroff`.

## Settings
The settings are in `pi/settings.conf` (camera, picture size, helper detector, buttons on the TV).
Change them with `nano pi/settings.conf`, then type `sudo reboot`.

## Updating to a newer version
```bash
cd ~/Dart_scoring_system && bash pi/update.sh
```
Your calibration and settings are kept.

## When something does not work
| Problem | What to do |
|---|---|
| TV shows the desktop but no scoreboard | The dart counter is not running. Look at its messages with `journalctl -u dartcounter -n 30` |
| "No USB camera found" in those messages | Plug the camera in (directly into the Pi, a blue USB 3 port). It retries by itself every 5 s |
| Scoreboard shows "not calibrated" | Do step 4 |
| Darts are counted slowly / the Pi gets hot | Set `HELPER=off` in the settings. On a Pi 4, also set `CAPTURE_SIZE=1280x720` and calibrate again |
| Wrong camera (more than one plugged in) | Find the right number with `v4l2-ctl --list-devices` and set `CAMERA=<number>` |
| Leave the full screen | Alt+F4 on a keyboard. It comes back after a restart |
| Restart only the dart counter | `sudo systemctl restart dartcounter` |
| Stop it starting by itself | `sudo systemctl disable dartcounter` and delete `~/.config/autostart/dartcounter-kiosk.desktop` |
