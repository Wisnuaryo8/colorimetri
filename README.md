# colorimetri

Touchscreen app for a portable creatinine colorimeter built on a Raspberry Pi 4.
It walks the user from a urine sample to a result in mM: timed reaction,
three photos of the cuvette, quality checks, and a calibration curve made on the
device itself.

The detection method is the glutathione-capped gold nanoparticle (GSH-AuNP)
assay published in
[Saputra et al., *Sensors International* 6 (2025) 100327](https://doi.org/10.1016/j.sintl.2025.100327).
Creatinine makes the wine-red nanoparticles aggregate, the solution turns
blue-grey, and the red channel of a photo of the cuvette falls in a straight line
with concentration.

> **Research tool, not a diagnostic device.** The app reports a concentration and
> its uncertainty. It gives no normal/abnormal labels and stores sample codes,
> not patient names.

![Home screen with an active calibration and two cuvettes incubating](docs/screenshots/home.png)

## Status

The colorimeter and the original Python scripts are no longer available, so
this version was rebuilt from the paper and a written design, then checked on a
built-in simulator.

| Part | State |
|---|---|
| Core (ROI statistics, regression, LoD/LoQ, uncertainty, QC) | Done, unit tested |
| Storage (SQLite, PNG photos, CSV export to USB) | Done, tested |
| Workflow (incubation queue, measurement, calibration, setup) | Done, tested on the simulator |
| GUI (PyQt5, 800 x 480 touchscreen, Indonesian and English) | Done, clicked through end to end on the simulator |
| Camera (Picamera2) and LED service (rpi-ws281x) | Written from the library sources, **not run on the device yet** |

All hardware values (LED pin, LED count, camera model, screen size and so on)
are assumptions kept in [`config/device.toml`](config/device.toml).
[`docs/hardware-check.md`](docs/hardware-check.md) lists each one with the way
to confirm it once the device is in hand.

## Try it on a laptop

Python 3.11 or newer.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
.venv/bin/python -m app --sim --speed 60
```

`--sim` replaces the camera and LEDs with a simulator that draws a cuvette whose
colour follows the paper's R, G and B curves, with noise. `--speed 60` runs the
5 and 20 minute timers 60 times faster. The window is fixed at the device's
800 x 480. Data goes to `data-sim/`, and "USB" exports land in `data-sim/usb/`.

A first run has no calibration, so **Measure sample** is disabled. The shortest
path through the app:

1. **Device > Setup** (technician PIN `2468`): Auto measure, Empty chamber,
   Brightness, then Save as new profile.
2. **Calibration > New calibration**: batch `A-07`, the 12-standard template
   from the paper. Start the timer of each cuvette, photograph each standard, then
   10 blank replicates, then **Activate**.
3. **Measure sample**, choose the dilution, run the two timers and take 3 photos.

The simulator's tab on the Device screen sets the next sample concentration and
switches on failures (lamp drift, bubbles, saturated image, empty holder, camera
disconnected) to see how the app reacts.

## Screens

| | |
|---|---|
| ![Sample identity](docs/screenshots/sample.png) Sample code, dilution and operator, with an on-screen keyboard | ![Incubation](docs/screenshots/incubation.png) Two timers: 5 min pre-reaction, 20 min reaction. Several cuvettes can incubate at once |
| ![Photo](docs/screenshots/photo.png) Live preview with the sample and reference ROI. Photos unlock when the cuvette is in, the lamp is stable and the camera settings match | ![Result](docs/screenshots/result.png) Result with its standard uncertainty, where it falls on the curve, the dilution, and any QC notes |
| ![QC failure](docs/screenshots/qc-failed.png) A failed check gives no number, only the cause and what to do | ![Calibration](docs/screenshots/calibration.png) Standards, blanks, fitted line, R², LoD and LoQ. R, G or B channel |
| ![Detail](docs/screenshots/detail.png) Every result keeps its photos, ROI histogram and the calibration it used | ![History](docs/screenshots/history.png) History with filters and CSV + photo export to a USB stick |

## How a result is computed

Calibration fits `R = slope * C + intercept` over at least 5 standards
(12 in the paper's template) and needs R² of at least 0.99 to be activated.
Ten blank replicates give the limits:

- LoD = 3 · SD<sub>blank</sub> / |slope|, LoQ = 10 · SD<sub>blank</sub> / |slope|
- C = (mean R of 3 photos − intercept) / slope
- sample concentration = C × dilution × basis factor
- standard uncertainty from the regression residuals:
  u = s<sub>y/x</sub> / |slope| · √(1/n<sub>cuvettes</sub> + 1/n + (C − x̄)² / S<sub>xx</sub>)

Three photos of one cuvette only average out camera noise, not pipetting, so
`n_cuvettes` is 1 unless several cuvettes of the same sample are prepared. Mean
RGB values are stored as fractions, since one count of R is about 0.013 mM on
the paper's curve and rounding would throw away up to half of that.

| Status | Shown as |
|---|---|
| `ok` | value ± uncertainty |
| `below_loq` | value marked as an estimate |
| `below_lod` | "< LoD" with LoD × dilution |
| `above_range` | "> upper limit", asks for more dilution |
| `qc_hold` | no value; lamp drifted more than 3 counts since calibration |

The paper's coefficients (R: y = −76.091x + 201.27) are used only by the
simulator and the tests. Each device makes its own calibration, which is tied
to a SHA-256 hash of the capture profile: exposure, gain, white balance, focus,
LED colour, resolution, ROI and tuning overrides. Change any of them and the old
calibration stops applying.

## Quality checks on every photo

| Check | Passes when | Otherwise |
|---|---|---|
| Camera metadata | Exposure and gain within 1 % of the profile | Photo rejected |
| Lamp | White reference brighter than 120 | "Lamp off or broken" |
| Cuvette present | Sample ROI differs clearly from the empty holder | "Insert the cuvette" |
| Saturation | Under 0.1 % of ROI pixels at 254 or more | "Image too bright" |
| ROI uniformity | Pixel SD at most 8 counts | "Bubbles or a reflection" |
| Repeatability | SD of R over 3 photos at most 1 count | "Lamp not stable yet" |
| Lamp drift | Reference within 1 count of calibration | 1 to 3: note, over 3: result held |
| Reaction time | Photographed 20 to 30 min after the sample went in | Note on the result |

All limits are starting values in `[qc]` of `device.toml`, to be set again from
the drift test on the real device.

## On the Raspberry Pi

Raspberry Pi OS Bookworm 64-bit. Image the SD card first: the Arducam Hawkeye
driver can break on an OS update.

```bash
git clone https://github.com/Wisnuaryo8/colorimetri.git ~/colorimetri
cd ~/colorimetri && ./deploy/install.sh
```

The installer puts PyQt5 and Picamera2 from apt (pip builds of Qt and libcamera
can clash with the system ones), makes a venv that sees them, installs the LED
service under systemd, adds a desktop autostart entry, and allows exactly two
sudo commands for the Device screen (power off, set the clock). It prints the
`config.txt` lines to add by hand. Then follow
[`docs/hardware-check.md`](docs/hardware-check.md).

The GUI runs without root. Only [`services/led_service.py`](services/led_service.py)
runs as root, because rpi-ws281x needs it for PWM on GPIO18. The GUI talks to it
over `/run/colorimetri-led.sock` and can only say on, off or status; colour and
brightness come from `device.toml`. If the GUI disconnects, the lamp goes off.

## Project layout

```text
app/
  core/        ROI statistics, regression, QC, capture profile hash   (no Qt, no hardware)
  storage/     SQLite schema, PNG writer, CSV export
  hardware/    Picamera2 camera, LED socket client, simulator
  workflow/    incubation timers, measurement, calibration, device setup
  ui/          PyQt5 screens; app/ui/qt.py is the only file that imports Qt
services/      LED service (root)
tools/         cek_led.py to find the LED pin, walkthrough.py to click through the GUI
config/        device.toml with every hardware assumption
deploy/        install.sh, systemd unit, autostart entry
docs/          hardware check, screenshots
tests/
```

Camera work runs in worker threads, so the screen never waits on the camera.
Timers use a monotonic clock while the app runs; start times are also stored in
UTC so an incubation survives an app restart. Results are never overwritten:
repeating a measurement makes a new run that points to the old one.

To use PySide6 instead of PyQt5 (LGPL instead of GPL), set
`COLORIMETRI_QT=pyside6`.

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

42 tests, about 70 s. They cover the paper's worked values
(R 182.2473 gives 0.250 mM, R 125.179 gives 1.000 mM), LoD/LoQ, uncertainty,
every QC failure produced by the simulator, calibration rules, the database,
export, the LED service protocol, and that every on-screen text exists in both
languages. Two of them run `tools/walkthrough.py`, which presses the real
buttons through device setup, a 12-point calibration, two samples, a bubble
failure and a USB export, in Indonesian and in English, and fails if any screen
needs more than 800 x 480.

## Reference

Saputra, E., Kase, Z. R., Timur, I. A., Frisky, A. Z. K., Wicaksono, N. D. A.,
Jatmiko, W. A., Munawwaroh, Z., Alimin, Pambudi, F. I., & Santosa, S. J. (2025).
A novel method utilizing a portable digital image-based colorimeter detector and
a glutathione-functionalized gold nanoparticles (GSH-AuNPs) sensor for the highly
selective and sensitive detection of creatinine in urine sample.
*Sensors International*, 6, 100327. https://doi.org/10.1016/j.sintl.2025.100327
