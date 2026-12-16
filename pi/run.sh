#!/usr/bin/env bash
# Starts the dart counter on the Raspberry Pi (no window, scoreboard on the web page).
# Run by the "dartcounter" service; you normally do not start this yourself.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
cd "$ROOT"

CAMERA=auto CAPTURE_SIZE=1920x1080 HELPER=auto DEBUG=no PORT=8000
# shellcheck source=/dev/null
[ -f "$HERE/settings.conf" ] && . "$HERE/settings.conf"

find_usb_camera() {
    # first USB camera that delivers pictures (a camera often has a second "metadata" device: index1)
    local link
    for link in /dev/v4l/by-id/usb-*-video-index0 /dev/v4l/by-path/*usb*-video-index0; do
        [ -e "$link" ] || continue
        basename "$(readlink -f "$link")" | sed 's/^video//'
        return 0
    done
    return 1
}

if [ "$CAMERA" = "auto" ]; then
    if ! CAMERA="$(find_usb_camera)"; then
        echo "No USB camera found - plug it in. Trying again in a moment."
        exit 1          # the service starts this script again after a few seconds
    fi
fi
echo "Using camera /dev/video$CAMERA"

ARGS=(--no-gui --source "$CAMERA" --capture-size "$CAPTURE_SIZE" --port "$PORT" --helper "$HELPER")
[ "$DEBUG" = "yes" ] || ARGS+=(--no-debug)

exec "$ROOT/.venv/bin/python" -u -m dartcounter "${ARGS[@]}"
