"""Client for services/led_service.py over a Unix socket.

The GUI never drives GPIO itself and cannot send a colour: the service reads
colour and brightness from device.toml. If this connection drops, the service
turns the LEDs off.
"""
from __future__ import annotations

import json
import socket
import threading

from app.hardware.base import LightError


class SocketLight:
    def __init__(self, path: str, timeout: float = 2.0):
        self.path = path
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._file = None
        self._lock = threading.Lock()

    def _connect(self) -> None:
        if not hasattr(socket, "AF_UNIX"):
            raise LightError("Unix sockets are not available on this system")
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        try:
            s.connect(self.path)
        except OSError as exc:
            s.close()
            raise LightError(f"LED service not reachable at {self.path}: {exc}") from exc
        self._sock, self._file = s, s.makefile("rwb")

    def _send(self, cmd: str) -> dict:
        with self._lock:
            for attempt in (1, 2):
                try:
                    if self._sock is None:
                        self._connect()
                    self._file.write((json.dumps({"cmd": cmd}) + "\n").encode())
                    self._file.flush()
                    line = self._file.readline()
                    if not line:
                        raise OSError("connection closed")
                    reply = json.loads(line)
                    break
                except (OSError, ValueError) as exc:
                    self._drop()
                    if attempt == 2:
                        raise LightError(f"LED command '{cmd}' failed: {exc}") from exc
        if not reply.get("ok"):
            raise LightError(reply.get("error", f"LED command '{cmd}' refused"))
        return reply

    def _drop(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        self._sock = self._file = None

    def on(self) -> None:
        self._send("on")

    def off(self) -> None:
        self._send("off")

    def status(self) -> dict:
        return self._send("status")

    def close(self) -> None:
        with self._lock:
            self._drop()
