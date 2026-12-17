#!/usr/bin/env bash
# Start the GUI full screen and start it again if it exits with an error.
# A normal exit (the Shut down button powers the Pi off) ends the loop.
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR" || exit 1
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-wayland;xcb}"
while true; do
  "$APP_DIR/.venv/bin/python" -m app "$@" && break
  echo "colorimetri exited with $?, restarting in 3 s" >&2
  sleep 3
done
