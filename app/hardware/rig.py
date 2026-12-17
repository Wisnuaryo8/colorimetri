"""Hardware facade used by the workflow: camera + light (+ simulator world)."""
from __future__ import annotations

import threading

from app.hardware.base import CameraError, LightError


class Rig:
    def __init__(self, camera, light, clock, world=None):
        self.camera = camera
        self.light = light
        self.clock = clock
        self.world = world            # SimWorld in simulator mode, else None
        self.lock = threading.Lock()  # one camera user at a time
        self.light_on_since: float | None = None
        self.camera_error: str | None = None

    @property
    def simulated(self) -> bool:
        return self.world is not None

    def start(self) -> None:
        try:
            self.camera.start()
            self.camera_error = None
        except CameraError as exc:
            self.camera_error = str(exc)
        try:
            self.light.off()   # WS2812B keeps its last colour; start dark
        except LightError:
            pass

    def light_on(self) -> None:
        self.light.on()
        if self.light_on_since is None:
            self.light_on_since = self.clock.mono()

    def light_off(self) -> None:
        self.light_on_since = None
        self.light.off()

    def grab(self, n: int):
        with self.lock:
            return self.camera.capture(n)

    def apply_profile(self, params: dict) -> None:
        with self.lock:
            self.camera.apply(params)

    # cuvette handling: physical on the device, simulated here
    def place_cuvette(self, run: dict) -> None:
        if self.world is not None:
            self.world.place(run)

    def reinsert_cuvette(self) -> None:
        if self.world is not None:
            self.world.reinsert()

    def remove_cuvette(self) -> None:
        if self.world is not None:
            self.world.remove()

    def close(self) -> None:
        for fn in (self.light.off, self.light.close, self.camera.close):
            try:
                fn()
            except (CameraError, LightError, OSError):
                pass


def build(cfg: dict, profile: dict, clock, simulate: bool, seed: int | None = None) -> Rig:
    if simulate:
        from app.hardware.sim import SimCamera, SimLight, SimWorld
        world = SimWorld(clock, seed=seed)
        return Rig(SimCamera(world, profile), SimLight(world), clock, world)
    from app.hardware.camera import PiCamera
    from app.hardware.light import SocketLight
    return Rig(PiCamera(cfg["camera"], profile), SocketLight(cfg["light"]["socket"]), clock)
