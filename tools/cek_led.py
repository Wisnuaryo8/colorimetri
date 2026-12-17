"""Find the LED data pin by lighting the strip on one candidate pin.

    sudo <venv>/bin/python tools/cek_led.py <pin> [led_count]

Try the pins in this order: 18, 12, 21, 13, 10 (skip 10 if the touchscreen uses
SPI). Stop the LED service first (sudo systemctl stop colorimetri-led) so the
two programs do not drive the strip at the same time. If red and green are
swapped, change `order` in config/device.toml.

Not tested on the device yet.
"""
import sys
import time

from rpi_ws281x import Color, PixelStrip

pin = int(sys.argv[1])
count = int(sys.argv[2]) if len(sys.argv) > 2 else 8
channel = 1 if pin in (13, 19, 41, 45, 53) else 0
strip = PixelStrip(count, pin, 800_000, 10, False, 64, channel)
strip.begin()
try:
    for name, rgb in (("red", (255, 0, 0)), ("green", (0, 255, 0)),
                      ("blue", (0, 0, 255)), ("white", (255, 255, 255))):
        print(f"GPIO{pin}: should be {name}")
        for i in range(count):
            strip.setPixelColor(i, Color(*rgb))
        strip.show()
        time.sleep(2)
finally:
    for i in range(count):
        strip.setPixelColor(i, 0)
    strip.show()
