"""Protocol of services/led_service.py, without GPIO or sockets."""
import json

from services.led_service import LedService

LIGHT = {"pin": 18, "count": 8, "color": [255, 255, 255], "brightness": 255}


class Recorder:
    def __init__(self):
        self.shown = []

    def show(self, on):
        self.shown.append(on)


def cmd(svc, client, name):
    return svc.handle(client, json.dumps({"cmd": name}).encode())


def test_starts_dark_and_reports_status():
    strip = Recorder()
    svc = LedService(strip, LIGHT)
    assert strip.shown == [False]
    assert cmd(svc, 1, "status") == {"ok": True, "on": False, "pin": 18, "count": 8}


def test_lamp_follows_clients_and_goes_off_on_disconnect():
    strip = Recorder()
    svc = LedService(strip, LIGHT)
    assert cmd(svc, 1, "on") == {"ok": True}
    assert cmd(svc, 2, "on") == {"ok": True}
    assert strip.shown == [False, True]          # no second write while already on
    cmd(svc, 1, "off")
    assert svc.lit                               # client 2 still wants light
    svc.disconnect(2)                            # GUI crashed or closed
    assert not svc.lit and strip.shown[-1] is False


def test_no_colour_command_and_bad_input():
    svc = LedService(Recorder(), LIGHT)
    assert not svc.handle(1, b'{"cmd": "color", "rgb": [255, 0, 0]}')["ok"]
    assert not svc.handle(1, b"not json")["ok"]
    assert not svc.handle(1, b"[1, 2]")["ok"]


def test_driver_error_is_reported():
    class Broken(Recorder):
        def show(self, on):
            if on:
                raise RuntimeError("ws2811_init failed")
            super().show(on)

    svc = LedService(Broken(), LIGHT)
    reply = cmd(svc, 1, "on")
    assert reply["ok"] is False and "ws2811_init failed" in reply["error"]


def test_shutdown_turns_off():
    strip = Recorder()
    svc = LedService(strip, LIGHT)
    cmd(svc, 1, "on")
    svc.shutdown()
    assert strip.shown[-1] is False
