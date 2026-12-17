#!/usr/bin/env bash
# Install colorimetri on Raspberry Pi OS Bookworm (64-bit) for the desktop user.
#
#   cd ~/colorimetri && ./deploy/install.sh
#
# What it does, in order:
#   1. apt packages: Picamera2 and PyQt5, with the libcamera build they were tested with
#   2. .venv that can see those system packages, plus rpi-ws281x for the LED service
#   3. a "colorimetri" group that may use the LED socket, with you in it
#   4. the root LED service (systemd) and a desktop autostart entry for the GUI
#   5. sudoers lines for exactly the two commands the Device screen runs
#
# It does not change /boot/firmware/config.txt; the lines to add are printed at the end.
# Not tested on the device yet. Make an image of the SD card before running it.
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_USER="${SUDO_USER:-$USER}"
VENV="$APP_DIR/.venv"

if [[ "$(id -u)" == 0 && -z "${SUDO_USER:-}" ]]; then
  echo "Run this as the desktop user (it calls sudo itself)." >&2
  exit 1
fi

echo "== 1/5 apt packages"
sudo apt-get update
sudo apt-get install -y python3-picamera2 python3-pyqt5 python3-numpy python3-venv

echo "== 2/5 virtual environment in $VENV"
python3 -m venv --system-site-packages "$VENV"
"$VENV/bin/pip" install --upgrade pip
"$VENV/bin/pip" install rpi-ws281x

echo "== 3/5 group for the LED socket"
sudo groupadd -f colorimetri
sudo usermod -aG colorimetri "$APP_USER"

echo "== 4/5 services"
sed -e "s#@APP_DIR@#$APP_DIR#g" "$APP_DIR/deploy/colorimetri-led.service" |
  sudo tee /etc/systemd/system/colorimetri-led.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now colorimetri-led.service

mkdir -p "$HOME/.config/autostart"
sed -e "s#@APP_DIR@#$APP_DIR#g" "$APP_DIR/deploy/colorimetri.desktop" \
  > "$HOME/.config/autostart/colorimetri.desktop"
chmod +x "$APP_DIR/deploy/run.sh"

echo "== 5/5 sudoers for shutdown and setting the clock"
SUDOERS="/etc/sudoers.d/colorimetri"
printf '%s ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/timedatectl set-time *\n' \
  "$APP_USER" | sudo tee "$SUDOERS" >/dev/null
sudo chmod 0440 "$SUDOERS"
sudo visudo -cf "$SUDOERS"

cat <<EOF

Done. Still to do by hand:

  * Add to /boot/firmware/config.txt, then reboot:
      dtparam=audio=off          # GPIO18 PWM is shared with analogue audio
      dtoverlay=arducam-64mp     # only if the camera is not listed (docs/hardware-check.md)
  * Log out and in again so the "colorimetri" group applies.
  * Change technician_pin in config/device.toml.
  * Follow docs/hardware-check.md before the first calibration.

Start by hand:   $APP_DIR/deploy/run.sh
EOF
