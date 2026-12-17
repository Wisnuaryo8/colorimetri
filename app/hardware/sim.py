"""Simulator: synthetic cuvette photos from the paper's R, G and B curves.

The simulator lets the GUI and the workflow run on a laptop without the
device. Colours follow Saputra et al. 2025 (Fig. 10c); the cuvette-to-cuvette
scatter is derived from the paper's R2 values. It can also trigger the failure
cases the GUI must handle: lamp drift, bubbles, saturated image, empty
chamber, and a disconnected camera.
"""
from __future__ import annotations

import math
import threading

import numpy as np

from app.core.quant import PAPER_CURVES, paper_residual_sd
from app.hardware.base import CameraError, Frame

FAILURES = ("drift", "bubble", "saturated", "empty", "camera")

# Lamp output with the "drift" failure on, relative to calibration. A step and
# not a ramp: a real lamp changes far more slowly than the second it takes to
# shoot three photos, but in the sped-up simulator a ramp in assay time would
# move between those photos by an amount that depends on how fast the
# computer renders them.
_DRIFT_FACTOR = 0.95

_BASE_EXPOSURE = 20000.0
_BASE_GAINS = (1.6, 1.8)
_BEST_LENS = 10.3
_REF_WHITE = np.array([234.0, 232.0, 228.0])
_BACKGROUND = np.array([30.0, 30.0, 33.0])


def curve_rgb(conc_mM: float) -> np.ndarray:
    return np.array([s * conc_mM + b for s, b, _ in
                     (PAPER_CURVES["R"], PAPER_CURVES["G"], PAPER_CURVES["B"])])


class SimWorld:
    """State of the simulated chamber: lamp, cuvette, failure switches."""

    def __init__(self, clock, seed: int | None = None):
        self.clock = clock
        self.rng = np.random.default_rng(seed)
        self.lock = threading.Lock()
        self.light_on = False
        self.light_on_since = 0.0
        self.cuvette: float | None = None      # concentration on the curve basis
        self.cuvette_offset = np.zeros(3)      # pipetting and reaction scatter
        self.insert_offset = np.zeros(3)       # changes each time the cuvette is reinserted
        self.failures: set[str] = set()
        self.next_sample_mM: float | None = None   # None = random
        self.sample_truth: dict[int, float] = {}
        self._offsets: dict[int, np.ndarray] = {}
        self.residual_sd = np.array([paper_residual_sd(c) for c in "RGB"])

    def set_failure(self, name: str, enabled: bool) -> None:
        with self.lock:
            if enabled:
                self.failures.add(name)
            else:
                self.failures.discard(name)

    def place(self, run: dict) -> None:
        """Put the cuvette of this run into the chamber."""
        with self.lock:
            if run["kind"] == "blank":
                conc = 0.0
            elif run["kind"] == "standard":
                conc = float(run["std_conc_mM"])
            else:
                conc = self.sample_truth.get(run["id"])
                if conc is None:
                    conc = (self.next_sample_mM if self.next_sample_mM is not None
                            else float(self.rng.uniform(0.1, 1.9)))
                    self.sample_truth[run["id"]] = conc
            key = run.get("repeat_of") or run["id"]
            if key not in self._offsets:
                self._offsets[key] = self.rng.normal(0, self.residual_sd)
            self.cuvette = conc
            self.cuvette_offset = self._offsets[key]
            self.insert_offset = self.rng.normal(0, 0.38, 3)

    def reinsert(self) -> None:
        with self.lock:
            self.insert_offset = self.rng.normal(0, 0.38, 3)

    def remove(self) -> None:
        with self.lock:
            self.cuvette = None

    def lamp_factor(self) -> float:
        if not self.light_on:
            return 0.0
        t = self.clock.mono() - self.light_on_since
        factor = 1 - 0.012 * math.exp(-t / 10.0)
        if "drift" in self.failures:
            factor *= _DRIFT_FACTOR
        return factor


class SimLight:
    def __init__(self, world: SimWorld):
        self.world = world

    def on(self) -> None:
        with self.world.lock:
            if not self.world.light_on:
                self.world.light_on = True
                self.world.light_on_since = self.world.clock.mono()

    def off(self) -> None:
        with self.world.lock:
            self.world.light_on = False

    def status(self) -> dict:
        return {"ok": True, "on": self.world.light_on, "pin": "sim"}

    def close(self) -> None:
        self.off()


class SimCamera:
    def __init__(self, world: SimWorld, profile: dict):
        self.world = world
        self.profile = profile
        self.lens = float(profile["lens_position"])
        self.started = False
        h_w = profile["main_size"]
        self.w, self.h = int(h_w[0]), int(h_w[1])
        tile_rng = np.random.default_rng(7)
        self._noise = np.clip(tile_rng.normal(0, 2.0, (512, 512, 3)), -127, 127).astype(np.int8)
        self._cache_key = None
        self._cache = None

    def start(self) -> None:
        self.started = True

    def apply(self, profile: dict) -> None:
        self.profile = profile
        self.lens = float(profile["lens_position"])

    def set_lens(self, position: float) -> None:
        self.lens = float(position)

    def info(self) -> dict:
        return {"connected": "camera" not in self.world.failures,
                "model": "simulator (arducam_64mp layout)", "unknown_tuning": []}

    def close(self) -> None:
        self.started = False

    def auto_measure(self, seconds: float = 3.0) -> dict:
        self.world.clock.sleep(seconds)
        r = self.world.rng
        return {"ExposureTime": int(19400 + r.normal(0, 150)), "AnalogueGain": 1.05,
                "ColourGains": [round(1.6 + r.normal(0, 0.01), 3),
                                round(1.8 + r.normal(0, 0.01), 3)]}

    # frame synthesis -------------------------------------------------------
    def _layout(self):
        w, h = self.w, self.h
        sx, sy = w / 2312, h / 1736
        return {
            "cuvette": (int(900 * sx), int(200 * sy), int(1412 * sx), int(1600 * sy)),
            "wall": max(2, int(24 * sx)),
            "meniscus": (int(360 * sy), int(400 * sy)),
            "reference": (int(1850 * sx), int(650 * sy), int(2150 * sx), int(1050 * sy)),
        }

    def _base(self, liquid, empty, bubble):
        key = (tuple(np.round(liquid, 3)), empty, bubble, round(self.lens, 2), self.w, self.h)
        if key == self._cache_key:
            return self._cache
        lay = self._layout()
        img = np.empty((self.h, self.w, 3), np.float32)
        img[:] = _BACKGROUND
        x0, y0, x1, y1 = lay["reference"]
        img[y0:y1, x0:x1] = _REF_WHITE
        if not empty:
            x0, y0, x1, y1 = lay["cuvette"]
            wall = lay["wall"]
            img[y0:y1, x0:x1] = _BACKGROUND * 1.6 + 25
            m0, m1 = lay["meniscus"]
            img[m1:y1 - wall, x0 + wall:x1 - wall] = liquid
            img[m0:m1, x0 + wall:x1 - wall] = np.minimum(liquid * 1.25 + 30, 250)
            if bubble:
                yy, xx = np.ogrid[:self.h, :self.w]
                sx, sy = self.w / 2312, self.h / 1736
                cx0, cy0 = int(1080 * sx), int(760 * sy)
                for i in range(6):
                    cx, cy = cx0 + int(30 * i * sx), cy0 + int(55 * i * sy)
                    mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= (18 * sx) ** 2
                    img[mask] = 245
        blur = int(min(15, abs(self.lens - _BEST_LENS) * 25))
        if blur > 0:
            img = _box_blur(img, blur)
        self._cache_key, self._cache = key, img
        return img

    def _frame(self) -> Frame:
        wd = self.world
        p = self.profile
        with wd.lock:
            lamp = wd.lamp_factor()
            empty = wd.cuvette is None or "empty" in wd.failures
            liquid = (curve_rgb(wd.cuvette or 0.0) + wd.cuvette_offset + wd.insert_offset)
            bubble = "bubble" in wd.failures
            saturated = "saturated" in wd.failures
        base = self._base(liquid.astype(np.float32), empty, bubble)
        k = (p["exposure_us"] * p["gain"]) / _BASE_EXPOSURE
        if saturated:
            k *= 2.2
        gains = np.array([p["colour_gains"][0] / _BASE_GAINS[0], 1.0,
                          p["colour_gains"][1] / _BASE_GAINS[1]], np.float32)
        flicker = 1 + wd.rng.normal(0, 0.0006)
        img = base * (lamp * k * flicker) * gains + 2.0
        oy, ox = wd.rng.integers(0, 512, 2)
        reps = (self.h // 512 + 2, self.w // 512 + 2, 1)
        noise = np.tile(self._noise, reps)[oy:oy + self.h, ox:ox + self.w]
        out = np.clip(img + noise, 0, 255).astype(np.uint8)
        meta = {"ExposureTime": int(p["exposure_us"]), "AnalogueGain": float(p["gain"]),
                "ColourGains": tuple(p["colour_gains"]), "LensPosition": self.lens}
        return out, meta

    def capture(self, n: int) -> list[Frame]:
        if not self.started:
            raise CameraError("Camera is not started")
        frames = []
        for _ in range(n):
            if "camera" in self.world.failures:
                raise CameraError("Simulated camera disconnected")
            frames.append(self._frame())
            self.world.clock.sleep(0.2)
        return frames


def _box_blur(img: np.ndarray, r: int) -> np.ndarray:
    """Separable box blur with cumulative sums, edges clamped."""
    out = img
    for axis in (0, 1):
        pad = [(0, 0)] * 3
        pad[axis] = (r + 1, r)
        padded = np.pad(out, pad, mode="edge")
        c = np.cumsum(padded, axis=axis, dtype=np.float32)
        hi = np.take(c, range(2 * r + 1, c.shape[axis]), axis=axis)
        lo = np.take(c, range(0, c.shape[axis] - 2 * r - 1), axis=axis)
        out = (hi - lo) / (2 * r + 1)
    return out
