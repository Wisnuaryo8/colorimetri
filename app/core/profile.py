"""Capture profile: every setting a calibration depends on, hashed.

A calibration is tied to the hash of the profile it was made with. When any
value changes (exposure, gain, white balance, focus, LED, resolution, ROI),
the hash changes and the old calibration stops applying.
"""
from __future__ import annotations

import hashlib
import json

PROFILE_KEYS = (
    "model", "main_size", "exposure_us", "gain", "colour_gains", "lens_position",
    "led_color", "led_brightness", "led_count", "roi_sample", "roi_reference",
    "empty_rgb", "tuning_overrides",
)


def canonical(params: dict) -> str:
    missing = [k for k in PROFILE_KEYS if k not in params]
    if missing:
        raise ValueError(f"Profile is missing: {', '.join(missing)}")
    clean = {k: params[k] for k in PROFILE_KEYS}
    return json.dumps(clean, sort_keys=True, separators=(",", ":"))


def profile_hash(params: dict) -> str:
    return hashlib.sha256(canonical(params).encode()).hexdigest()


def from_config(cfg: dict) -> dict:
    """Initial profile built from device.toml (the assumptions in section 3)."""
    cam, light, roi = cfg["camera"], cfg["light"], cfg["roi"]
    return {
        "model": cam["model"],
        "main_size": list(cam["main_size"]),
        "exposure_us": int(cam["exposure_us"]),
        "gain": float(cam["gain"]),
        "colour_gains": [float(g) for g in cam["colour_gains"]],
        "lens_position": float(cam["lens_position"]),
        "led_color": list(light["color"]),
        "led_brightness": int(light["brightness"]),
        "led_count": int(light["count"]),
        "roi_sample": list(roi["sample"]),
        "roi_reference": list(roi["reference"]),
        "empty_rgb": None,
        "tuning_overrides": dict(cam.get("tuning_overrides", {})),
    }


def round_exposure(exposure_us: float, step_us: int = 2500) -> int:
    """Round to a whole number of LED PWM periods (2.5 ms covers 400 Hz and 2 kHz)."""
    return max(step_us, int(round(exposure_us / step_us)) * step_us)
