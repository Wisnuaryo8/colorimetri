"""Raspberry Pi camera through Picamera2 with every automatic control locked.

Not tested on the device yet: the hardware was not available when this was
written. Check the three traps in docs/hardware-check.md (channel order,
adaptive ISP blocks, applied settings) before the first calibration.
"""
from __future__ import annotations

import threading
import time

from app.hardware.base import CameraError, Frame


def load_tuning(tuning_file: str, overrides: dict) -> tuple[dict | None, list[str]]:
    """Return (tuning, unknown_keys). Keys look like "rpi.contrast.ce_enable"."""
    from picamera2 import Picamera2

    if not tuning_file:
        return None, list(overrides)
    tuning = Picamera2.load_tuning_file(tuning_file)
    unknown = []
    for key, value in overrides.items():
        algo, _, param = key.rpartition(".")
        params = Picamera2.find_tuning_algo(tuning, algo) if algo else None
        if params is None:
            unknown.append(key)
            continue
        params[param] = value
    return tuning, unknown


class PiCamera:
    def __init__(self, cfg: dict, profile: dict):
        self.cfg = cfg
        self.profile = profile
        self.cam = None
        self.unknown_tuning: list[str] = []
        self._lock = threading.Lock()

    def start(self) -> None:
        try:
            from libcamera import controls
            from picamera2 import Picamera2
        except ImportError as exc:  # pragma: no cover - only on the device
            raise CameraError(f"Picamera2 is not installed: {exc}") from exc
        tuning, self.unknown_tuning = load_tuning(self.cfg.get("tuning_file", ""),
                                                  self.profile.get("tuning_overrides", {}))
        try:
            self.cam = Picamera2(tuning=tuning)
        except (IndexError, RuntimeError) as exc:
            raise CameraError(f"No camera found: {exc}") from exc
        p = self.profile
        self._af_manual = controls.AfModeEnum.Manual
        cfg = self.cam.create_still_configuration(
            main={"size": tuple(p["main_size"]), "format": "BGR888"},  # array = R, G, B
            lores={"size": (640, 480), "format": "YUV420"},
            buffer_count=3,
            controls=self._locked_controls(p, controls))
        self.cam.configure(cfg)
        self.cam.start()

    @staticmethod
    def _locked_controls(p: dict, controls) -> dict:
        return {
            "AeEnable": False, "AwbEnable": False,
            "ExposureTime": int(p["exposure_us"]), "AnalogueGain": float(p["gain"]),
            "ColourGains": tuple(p["colour_gains"]),
            "AfMode": controls.AfModeEnum.Manual, "LensPosition": float(p["lens_position"]),
            "Sharpness": 0.0,
            "NoiseReductionMode": controls.draft.NoiseReductionModeEnum.Off,
        }

    def apply(self, profile: dict) -> None:
        from libcamera import controls
        self.profile = profile
        with self._lock:
            self._require().set_controls(self._locked_controls(profile, controls))

    def capture(self, n: int) -> list[Frame]:
        """Call from a worker thread. flush=True drops frames already in the buffer."""
        out = []
        with self._lock:
            cam = self._require()
            for _ in range(n):
                try:
                    with cam.captured_request(flush=True) as req:
                        out.append((req.make_array("main"), req.get_metadata()))
                except Exception as exc:  # libcamera raises several types on timeout
                    raise CameraError(f"Capture failed: {exc}") from exc
        return out

    def auto_measure(self, seconds: float = 3.0) -> dict:
        """Let AE and AWB settle once, read what they chose, then lock again."""
        with self._lock:
            cam = self._require()
            cam.set_controls({"AeEnable": True, "AwbEnable": True})
            time.sleep(seconds)
            meta = cam.capture_metadata()
            cam.set_controls({"AeEnable": False, "AwbEnable": False})
        return {"ExposureTime": meta["ExposureTime"], "AnalogueGain": meta["AnalogueGain"],
                "ColourGains": list(meta["ColourGains"])}

    def set_lens(self, position: float) -> None:
        with self._lock:
            self._require().set_controls({"AfMode": self._af_manual,
                                          "LensPosition": float(position)})

    def info(self) -> dict:
        if self.cam is None:
            return {"connected": False}
        props = self.cam.camera_properties
        return {"connected": True, "model": props.get("Model", "?"),
                "unknown_tuning": self.unknown_tuning}

    def close(self) -> None:
        if self.cam is not None:
            self.cam.stop()
            self.cam.close()
            self.cam = None

    def _require(self):
        if self.cam is None:
            raise CameraError("Camera is not started")
        return self.cam
