"""First-time setup of the capture profile (design doc section 7.1).

The technician runs these steps from the Device screen. Every change creates
a new capture profile, which invalidates calibrations made with the old one.
"""
from __future__ import annotations

import numpy as np

from app.core import roi
from app.core.profile import round_exposure


def propose_exposure(ctx, seconds: float = 3.0) -> dict:
    """Steps 2 and 3: let AE/AWB settle, then lock gain 1.0 and an exposure on the PWM grid."""
    with ctx.rig.lock:
        meta = ctx.rig.camera.auto_measure(seconds)
    exposure = round_exposure(meta["ExposureTime"] * meta["AnalogueGain"])
    return {"measured": meta, "exposure_us": exposure, "gain": 1.0,
            "colour_gains": [round(float(g), 3) for g in meta["ColourGains"]]}


def brightness_check(ctx, params: dict) -> dict:
    """Blank R near 200 and reference below 245 (section 7.1, last step)."""
    frames = ctx.rig.grab(1)
    img = frames[0][0]
    s = roi.roi_stats(img, tuple(params["roi_sample"]))
    r = roi.roi_stats(img, tuple(params["roi_reference"]))
    return {"sample_r": float(s["mean"][0]), "reference_max": float(np.max(r["mean"])),
            "ok": 185 <= s["mean"][0] <= 215 and np.max(r["mean"]) <= 245}


def focus_score(ctx, params: dict) -> float:
    img = ctx.rig.grab(1)[0][0]
    x, y, w, h = params["roi_sample"]
    # include the cuvette edge to the left of the sample ROI: edges show focus best
    W = img.shape[1]
    edge = (max(0, x - w), y, min(W - max(0, x - w), 2 * w), h)
    return roi.sharpness(img, edge)


def record_empty(ctx, params: dict, n: int = 3) -> list[float]:
    """Mean of the sample ROI with no cuvette, for the 'cuvette inserted' check."""
    frames = ctx.rig.grab(n)
    means = [roi.roi_stats(f, tuple(params["roi_sample"]))["mean"] for f, _ in frames]
    return [round(float(v), 2) for v in np.mean(means, axis=0)]
