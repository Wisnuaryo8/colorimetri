"""Clock used for timers.

Timers run on the monotonic clock while the app is open. Wall-clock UTC
timestamps go to the database and are used only to recover timers after a
restart. In the simulator, `speed` shortens every duration (speed 60 turns the
20 minute reaction into 20 seconds) so the full flow can be tried quickly.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone


class Clock:
    def __init__(self, speed: float = 1.0):
        self.speed = max(1.0, float(speed))

    def mono(self) -> float:
        """Monotonic time in assay seconds (scaled in the simulator)."""
        return time.monotonic() * self.speed

    def utc_now(self) -> datetime:
        return datetime.now(timezone.utc)

    def utc_iso(self) -> str:
        return self.utc_now().isoformat(timespec="seconds")

    def since(self, utc_iso: str) -> float:
        """Assay seconds elapsed since a stored UTC timestamp."""
        start = datetime.fromisoformat(utc_iso)
        return (self.utc_now() - start).total_seconds() * self.speed

    def sleep(self, assay_seconds: float) -> None:
        time.sleep(max(0.0, assay_seconds) / self.speed)


def local_text(utc_iso: str | None, fmt: str = "%d %b %Y %H:%M") -> str:
    if not utc_iso:
        return ""
    return datetime.fromisoformat(utc_iso).astimezone().strftime(fmt)
