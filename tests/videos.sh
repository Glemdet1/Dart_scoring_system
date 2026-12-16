#!/bin/bash
# Runs the program on the test videos named after the darts hit (e.g. 5_20_D20.mp4 = 5, 20, D20).
# Usage (from the project root): tests/videos.sh <folder with the videos> [helper: off|auto]
# Use the calibration.json that belongs to the videos (it is read from the current folder).
V=${1:?folder with videos}; HELP=${2:-off}
for f in "$V"/*.mp4; do
  n=$(basename "$f" .mp4)
  echo "== $n (truth: ${n//_/,}) helper=$HELP"
  timeout 250 python3 -m dartcounter --source "$f" --auto-empty --no-gui --no-server --no-pc-sound --no-debug --helper "$HELP" 2>&1 | grep -E "dart [123]:|removed|extra" | cut -c1-110
done
