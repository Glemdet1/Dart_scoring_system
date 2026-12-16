#!/usr/bin/env bash
# Shows the scoreboard full screen on the TV. Started automatically when the Pi's desktop starts
# (~/.config/autostart/dartcounter-kiosk.desktop). Leave full screen with Alt+F4.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PORT=8000 TV_BUTTONS=yes
# shellcheck source=/dev/null
[ -f "$HERE/settings.conf" ] && . "$HERE/settings.conf"

URL="http://localhost:$PORT/"
[ "$TV_BUTTONS" = "yes" ] || URL="${URL}?tv=1"

# wait until the dart counter is running (the camera may take a while)
for _ in $(seq 1 120); do
    curl -s -o /dev/null "http://localhost:$PORT/api/state" && break
    sleep 1
done

BROWSER="$(command -v chromium || command -v chromium-browser)"
exec "$BROWSER" --kiosk --noerrdialogs --disable-infobars --no-first-run \
    --disable-session-crashed-bubble --disable-features=Translate \
    --password-store=basic --check-for-update-interval=31536000 \
    --user-data-dir="$HOME/.config/dartcounter-kiosk" "$URL"
