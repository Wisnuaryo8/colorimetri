"""Hardware interfaces. The real device and the simulator both implement them."""
from __future__ import annotations

from typing import Protocol

import numpy as np

Frame = tuple[np.ndarray, dict]  # RGB uint8 H x W x 3, camera metadata


class CameraError(RuntimeError):
    """The camera is missing, disconnected, or did not deliver a frame."""


class LightError(RuntimeError):
    """The LED service cannot be reached or refused the command."""


class Camera(Protocol):
    def start(self) -> None: ...
    def apply(self, profile: dict) -> None: ...      # lock exposure, gain, WB, focus
    def capture(self, n: int) -> list[Frame]: ...      # blocking, call from a worker thread
    def auto_measure(self, seconds: float) -> dict: ...  # run AE/AWB once for the setup
    def set_lens(self, position: float) -> None: ...
    def info(self) -> dict: ...
    def close(self) -> None: ...


class Light(Protocol):
    def on(self) -> None: ...      # colour and brightness come from the service config
    def off(self) -> None: ...
    def status(self) -> dict: ...
    def close(self) -> None: ...
