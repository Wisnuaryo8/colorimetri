# Checking the device before the first calibration

The app was written without the device in hand, so every hardware value in
[`config/device.toml`](../config/device.toml) is an assumption. This page checks
them one by one. Allow about half a day. Nothing here needs a code change: if a
value is wrong, correct it in `device.toml`.

Before anything else, **make an image of the SD card** and work on a second card.
The Arducam Hawkeye uses Arducam's own libcamera build and kernel driver, so an
OS update can make the camera disappear.

## Assumptions to confirm

| # | Topic | Assumed | Where it lives | How to check |
|---|---|---|---|---|
| A1 | Camera | Arducam 64 MP Hawkeye | `camera.model` | Step 3 |
| A2 | LED data pin | GPIO18 (physical pin 12) | `light.pin` | Step 2 |
| A3 | Number of LEDs | 8 | `light.count` | Count them inside the box |
| A4 | LED colour | white (255, 255, 255), brightness 255 | `light.color`, `light.brightness` | Kept fixed; part of the capture profile |
| A5 | Screen | 5 inch, 800 x 480, landscape | `display.size` | Screen settings on the Pi desktop |
| A6 | Touch bus | Unknown; the LED pin avoids SPI either way | none | Not needed |
| A7 | X axis of the curve | Concentration of the 1 mL solution added (`basis_factor = 1`) | `assay.basis_factor` | Measure a 1.00 mM standard as a sample at 1x; expect 0.90 to 1.10 mM |
| A8 | Buffer in samples | 0.2 mL, same as the standards | on-screen steps | Chemistry team |
| A9 | Default dilution | 20x for urine | `assay.default_dilution` | Recovery test on diluted urine |
| A10 | OS | Raspberry Pi OS Bookworm 64-bit (Python 3.11) | none | `cat /etc/os-release` |
| A11 | Clock | No RTC | none | Unplug the network, reboot, look at the date |
| A12 | Old scripts | Not available | none | Step 1 |

A7 and A8 carry the most risk. If the curve's X axis turns out to be the final
concentration in the cuvette, every result is off by a factor of 3.2
(3.2 mL total / 1 mL sample). Making the calibration on the device, with the
concentration of the 1 mL standard typed in as the calibration screen asks,
makes A7 true by construction.

## Step 1. Look for old code and settings

```bash
grep -rIlE "ws281x|neopixel|picamera|libcamera|cv2" /home --include="*.py" 2>/dev/null
cat /etc/os-release | head -2
rpicam-hello --list-cameras || libcamera-hello --list-cameras
grep -vE "^#|^$" /boot/firmware/config.txt 2>/dev/null || grep -vE "^#|^$" /boot/config.txt
```

If a script turns up, copy its LED pin, LED count, colour, crop coordinates and
resolution into `device.toml`. Keep its regression coefficients only as a record;
they do not transfer to new settings.

## Step 2. Find the LED pin

Power off and follow the LED data wire to the GPIO header. If it cannot be seen,
try the pins one at a time in the order 18, 12, 21, 13, 10. Skip 10 if the
touchscreen uses SPI touch.

```bash
sudo systemctl stop colorimetri-led      # if the service is already installed
sudo .venv/bin/python tools/cek_led.py 18 8
```

The strip should show red, green, blue and white for two seconds each. If red
and green are swapped, change `light.order` (for example to `"RGB"`).

GPIO18 PWM is shared with analogue audio, so `dtparam=audio=off` must be in
`config.txt`. Eight white LEDs draw about 0.5 A: power them from the 5 V battery
rail, not from a GPIO pin. If the LEDs flicker at random, the 3.3 V data signal
may need a level shifter.

## Step 3. Check the camera

The camera list must contain `arducam_64mp`.

- `ov64a40` means an OwlSight instead: change `camera.model` and `camera.tuning_file`,
  install the OwlSight driver, and check sharpness at 9.7 cm (its minimum focus
  distance is 12 cm, so the image may stay soft).
- An empty list: install the Hawkeye driver from Arducam's guide and add
  `dtoverlay=arducam-64mp` to `config.txt`.

Then check that Picamera2 also sees the camera, since `rpicam-hello` and
Picamera2 can be built against different libcamera versions:

```bash
.venv/bin/python -c "from picamera2 import Picamera2; print(Picamera2.global_camera_info())"
```

## Step 4. Three camera traps

These were found by reading the Picamera2 source; none has been tried on the device.

1. **Channel order.** With format `BGR888`, Picamera2 returns arrays in R, G, B
   order (and `RGB888` returns B, G, R). The app relies on this. Hold a red object
   in front of the camera, open Device > Lamp & ROI, and check that the sample ROI
   reads a high R. If R and B are swapped, the R curve is really the B curve.
2. **Adaptive ISP blocks.** Even with AE and AWB off, libcamera can still adapt
   contrast (`rpi.contrast`) and lens shading (`rpi.alsc`) to the picture.
   `camera.tuning_overrides` switches parameters off before the camera starts.
   Open the tuning file named in `camera.tuning_file` (Picamera2 looks for it in
   `/usr/share/libcamera/ipa/rpi/vc4/` on a Pi 4) and add overrides for anything adaptive.
   Unknown keys are listed on Device > Status. Do this before the first calibration.
3. **Settings actually applied.** Every photo's metadata is compared with the
   profile (exposure and gain within 1 %). A mismatch rejects the photo, so if every
   photo is rejected with "The camera did not apply its settings", the driver is
   ignoring a control.

## Step 5. First capture profile

On Device > Setup (technician PIN, `security.technician_pin`):

1. Insert a blank cuvette (GSH-AuNPs + buffer + water) and let the lamp run 10 minutes.
2. **Auto measure** lets AE and AWB settle for 3 s, then locks gain 1.0 and an
   exposure rounded to a whole 2.5 ms step (the LED PWM period).
3. **Focus − / +** moves the lens around 10.3 dioptres until the cuvette edge is sharpest.
4. **Empty chamber** records the picture without a cuvette, used to tell whether
   a cuvette is inserted.
5. **Brightness** checks that blank R is near 200 and the white reference stays
   below 245.
6. Mark the sample and reference ROI on Device > Lamp & ROI, then save. Saving any
   of this makes a new profile, and calibrations made with the old one stop applying.

## Step 6. Reference photos and drift

- Take 20 photos at different concentrations, measure the mean RGB of the same
  ROI in ImageJ, and keep the photos and values in `tests/golden/`. The app's
  extraction should match ImageJ within 0.5 count. These replace the old scripts
  as the reference.
- Run Device > Drift test with a blank for 60 minutes. After warm-up, R should
  move by 1 count or less. Use the result to set the QC limits in `[qc]`.

## Acceptance checks

| Check | How | Pass |
|---|---|---|
| Lamp drift | Blank, one photo a minute for 60 min | R moves at most 1 count after warm-up |
| Reinsertion | Same cuvette taken out and put back 10 times | SD of R at most 1 count |
| Linearity | 12 standards, 3 cuvettes each | R² of the R channel at least 0.99 |
| Concentration basis (A7) | 1.00 mM standard measured as a sample at 1x | 0.90 to 1.10 mM |
| Accuracy | Artificial urine spiked with 0.25, 0.50, 1.00 mM | Recovery 85 to 115 %, RSD below 2 % |
| Power loss | Cut power while saving, 20 times | Database intact, incubations recovered |
| First use | 3 new users, no help | One sample done without a terminal |
