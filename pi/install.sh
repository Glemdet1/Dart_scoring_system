#!/usr/bin/env bash
# One-time setup of the dart counter on a Raspberry Pi (Raspberry Pi OS with desktop, 64-bit).
# Run it from the Dart_scoring_system folder:   bash pi/install.sh
# Safe to run again (for example after moving the folder).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
ME="$(id -un)"

if [ "$(id -u)" = "0" ]; then
    echo "Run this as your normal user (without sudo); it asks for sudo itself when needed."
    exit 1
fi

echo "== 1/6 System packages"
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip v4l-utils curl
if ! command -v chromium >/dev/null && ! command -v chromium-browser >/dev/null; then
    sudo apt-get install -y chromium || sudo apt-get install -y chromium-browser
fi

echo "== 2/6 Python packages (this can take a few minutes)"
python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/pip" install --upgrade pip
if ! "$ROOT/.venv/bin/pip" install -r "$HERE/requirements-pi.txt"; then
    echo "Installing without the optional helper detector (onnxruntime not available here)."
    "$ROOT/.venv/bin/pip" install opencv-python-headless numpy
fi

echo "== 3/6 Settings"
[ -f "$HERE/settings.conf" ] || cp "$HERE/settings.example.conf" "$HERE/settings.conf"
chmod +x "$HERE/run.sh" "$HERE/kiosk.sh" "$HERE/update.sh"

echo "== 4/6 Start the dart counter automatically (service 'dartcounter')"
sudo tee /etc/systemd/system/dartcounter.service >/dev/null <<EOF
[Unit]
Description=Dart counter
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
User=$ME
SupplementaryGroups=video
WorkingDirectory=$ROOT
ExecStart=$HERE/run.sh
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable dartcounter
sudo systemctl restart dartcounter

echo "== 5/6 Show the scoreboard full screen on the TV after start-up"
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/dartcounter-kiosk.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Dart scoreboard
Exec=$HERE/kiosk.sh
X-GNOME-Autostart-enabled=true
EOF

echo "== 6/6 Log in automatically and never blank the screen"
if command -v raspi-config >/dev/null; then
    sudo raspi-config nonint do_boot_behaviour B4 || true   # desktop, logged in automatically
    sudo raspi-config nonint do_blanking 1 || true          # screen blanking off
else
    echo "(raspi-config not found: set auto-login and screen blanking yourself)"
fi

echo
echo "Done. Restart the Pi with:  sudo reboot"
echo "The scoreboard then opens on the TV by itself."
echo "From a phone or PC on the same Wi-Fi: http://$(hostname).local:8000  (calibrate there the first time)"
