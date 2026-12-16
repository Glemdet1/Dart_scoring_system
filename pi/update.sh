#!/usr/bin/env bash
# Gets the newest version of the dart counter from GitHub and restarts it.
# Your calibration and settings are kept.   Run:  bash pi/update.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(dirname "$HERE")"
cd "$ROOT"
git pull --ff-only
"$ROOT/.venv/bin/pip" install -r "$HERE/requirements-pi.txt" || true
sudo systemctl restart dartcounter
echo "Updated and restarted."
