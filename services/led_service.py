"""LED service: the only program that touches GPIO.

Runs as root (rpi-ws281x needs root for PWM on GPIO18) and listens on a Unix
socket. The GUI sends one JSON line per command:

    {"cmd": "on"}      -> {"ok": true}
    {"cmd": "off"}     -> {"ok": true}
    {"cmd": "status"}  -> {"ok": true, "on": false, "pin": 18, "count": 8}

Colour and brightness come from device.toml only; there is no command to set
them. The lamp is on while at least one connected client has asked for it, so
a client that disconnects or crashes turns it off. The LEDs are switched off
when the service starts and when it stops, because WS2812B keep their last
colour without power-cycling.

    sudo <venv>/bin/python services/led_service.py --config config/device.toml

Not tested on the device yet.
"""
from __future__ import annotations

import argparse
import json
import os
import selectors
import signal
import socket
import sys
import tomllib
from pathlib import Path

MAX_LINE = 256
PWM1_PINS = (13, 19, 41, 45, 53)


class Strip:
    """WS2812B strip through rpi-ws281x."""

    def __init__(self, light: dict):
        from rpi_ws281x import Color, PixelStrip, ws

        order = str(light.get("order", "GRB")).upper()
        strip_type = getattr(ws, f"WS2811_STRIP_{order}")
        pin = int(light["pin"])
        self.count = int(light["count"])
        self.color = Color(*[int(c) for c in light["color"]])
        self.strip = PixelStrip(self.count, pin, 800_000, 10, False,
                                int(light.get("brightness", 255)),
                                1 if pin in PWM1_PINS else 0, strip_type)
        self.strip.begin()

    def show(self, on: bool) -> None:
        for i in range(self.count):
            self.strip.setPixelColor(i, self.color if on else 0)
        self.strip.show()


class FakeStrip:
    """Prints instead of driving GPIO, for trying the protocol on a laptop."""

    def __init__(self, light: dict):
        self.count = int(light["count"])

    def show(self, on: bool) -> None:
        print(f"[fake strip] {'on' if on else 'off'}", flush=True)


class LedService:
    """Protocol state, independent of sockets so it can be unit tested."""

    def __init__(self, strip, light: dict):
        self.strip = strip
        self.pin = int(light["pin"])
        self.count = int(light["count"])
        self.wants_on: set[int] = set()
        self.lit = False
        self._apply(force=True)

    def _apply(self, force: bool = False) -> None:
        lit = bool(self.wants_on)
        if force or lit != self.lit:
            self.strip.show(lit)
            self.lit = lit

    def handle(self, client: int, line: bytes) -> dict:
        try:
            cmd = json.loads(line).get("cmd")
        except (ValueError, AttributeError):
            return {"ok": False, "error": "bad request"}
        try:
            if cmd == "on":
                self.wants_on.add(client)
                self._apply()
                return {"ok": True}
            if cmd == "off":
                self.wants_on.discard(client)
                self._apply()
                return {"ok": True}
            if cmd == "status":
                return {"ok": True, "on": self.lit, "pin": self.pin, "count": self.count}
        except Exception as exc:  # a GPIO error must reach the GUI, not kill the service
            return {"ok": False, "error": f"LED driver error: {exc}"}
        return {"ok": False, "error": f"unknown command: {cmd!r}"}

    def disconnect(self, client: int) -> None:
        self.wants_on.discard(client)
        self._apply()

    def shutdown(self) -> None:
        self.wants_on.clear()
        self._apply(force=True)


def serve(service: LedService, path: str, group: str | None) -> None:
    if os.path.exists(path):
        os.unlink(path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(path)
    os.chmod(path, 0o660)
    if group:
        import grp  # Linux only

        os.chown(path, 0, grp.getgrnam(group).gr_gid)
    server.listen(4)
    server.setblocking(False)
    sel = selectors.DefaultSelector()
    sel.register(server, selectors.EVENT_READ)
    buffers: dict[int, bytearray] = {}
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    signal.signal(signal.SIGINT, lambda *_: stop.append(1))

    def drop(conn):
        fd = conn.fileno()
        sel.unregister(conn)
        conn.close()
        buffers.pop(fd, None)
        service.disconnect(fd)

    try:
        while not stop:
            for key, _ in sel.select(timeout=0.5):
                if key.fileobj is server:
                    conn, _ = server.accept()
                    conn.setblocking(False)
                    sel.register(conn, selectors.EVENT_READ)
                    buffers[conn.fileno()] = bytearray()
                    continue
                conn = key.fileobj
                try:
                    data = conn.recv(1024)
                except OSError:
                    data = b""
                if not data:
                    drop(conn)
                    continue
                buf = buffers[conn.fileno()]
                buf.extend(data)
                if len(buf) > MAX_LINE and b"\n" not in buf:
                    drop(conn)
                    continue
                while b"\n" in buf:
                    line, _, rest = bytes(buf).partition(b"\n")
                    buf[:] = rest
                    reply = service.handle(conn.fileno(), line)
                    try:
                        conn.sendall((json.dumps(reply) + "\n").encode())
                    except OSError:
                        drop(conn)
                        break
    finally:
        service.shutdown()
        server.close()
        if os.path.exists(path):
            os.unlink(path)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=str(Path(__file__).resolve().parent.parent
                                           / "config" / "device.toml"))
    p.add_argument("--group", default="colorimetri", help="group allowed to use the socket")
    p.add_argument("--fake", action="store_true", help="print instead of driving GPIO")
    a = p.parse_args(argv)
    light = tomllib.loads(Path(a.config).read_text(encoding="utf-8"))["light"]
    strip = FakeStrip(light) if a.fake else Strip(light)
    serve(LedService(strip, light), light.get("socket", "/run/colorimetri-led.sock"),
          None if a.fake else a.group)
    return 0


if __name__ == "__main__":
    sys.exit(main())
