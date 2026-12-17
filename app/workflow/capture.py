"""Capture pipeline shared by samples, standards and blanks.

Runs in a worker thread: takes the photos, checks the metadata, computes ROI
statistics and QC, and saves lossless PNG files. It never touches Qt.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from app.core import qc, roi
from app.hardware.base import CameraError
from app.storage import png


@dataclass
class CaptureOutcome:
    photos: list[qc.PhotoStats]
    report: qc.QcReport
    frames: list[np.ndarray] = field(repr=False)
    meta_retry: bool = False

    @property
    def mean_rgb(self) -> np.ndarray:
        return np.array([p.sample["mean"] for p in self.photos]).mean(axis=0)

    @property
    def ref_rgb(self) -> np.ndarray:
        return np.array([p.reference["mean"] for p in self.photos]).mean(axis=0)

    @property
    def photo_sd_r(self) -> float:
        r = [p.sample["mean"][0] for p in self.photos]
        return float(np.std(r, ddof=1)) if len(r) > 1 else 0.0


class MetadataMismatch(CameraError):
    """The camera did not apply the locked settings, even after one retry."""


def analyse(frames, params: dict) -> list[qc.PhotoStats]:
    out = []
    for img, meta in frames:
        out.append(qc.PhotoStats(
            sample=roi.roi_stats(img, tuple(params["roi_sample"])),
            reference=roi.roi_stats(img, tuple(params["roi_reference"])),
            exposure_us=float(meta.get("ExposureTime", 0)),
            gain=float(meta.get("AnalogueGain", 0))))
    return out


def take(ctx, params: dict, n: int, *, calibration_ref=None, progress=None) -> CaptureOutcome:
    """Take n photos and run QC. Retries once if the metadata does not match."""
    retry = False
    for attempt in (1, 2):
        frames = []
        for i in range(n):
            frames.extend(ctx.rig.grab(1))
            if progress:
                progress(i + 1, n)
        stats = analyse(frames, params)
        if all(qc.metadata_ok(p.exposure_us, p.gain, params, ctx.limits) for p in stats):
            break
        if attempt == 2:
            raise MetadataMismatch("Camera settings were not applied")
        retry = True
    report = qc.evaluate(stats, ctx.limits, empty_rgb=params.get("empty_rgb"),
                         calibration_ref=calibration_ref)
    return CaptureOutcome(stats, report, [f[0] for f in frames], retry)


def save(ctx, run_id: int, outcome: CaptureOutcome, replicate: int = 1) -> None:
    """Write the PNG files and the capture rows."""
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    start = len(ctx.db.captures(run_id))
    rows = []
    for i, (img, p) in enumerate(zip(outcome.frames, outcome.photos), start=1):
        rel = f"images/{month}/{run_id}_{start + i}.png"
        png.write(ctx.data_dir / rel, img)
        s, ref = p.sample, p.reference
        rows.append({"replicate": replicate,
                     "r": float(s["mean"][0]), "g": float(s["mean"][1]), "b": float(s["mean"][2]),
                     "sd_r": float(s["sd"][0]), "sd_g": float(s["sd"][1]), "sd_b": float(s["sd"][2]),
                     "ref_r": float(ref["mean"][0]), "ref_g": float(ref["mean"][1]),
                     "ref_b": float(ref["mean"][2]), "exposure_us": int(p.exposure_us),
                     "analogue_gain": p.gain, "image_path": rel})
    ctx.db.add_captures(run_id, rows)


def attempt_record(ctx, outcome: CaptureOutcome | None, reason: str) -> dict:
    rec = {"at": ctx.clock.utc_iso(), "reason": reason}
    if outcome is not None:
        rec["rgb"] = [round(float(v), 3) for v in outcome.mean_rgb]
        rec["checks"] = outcome.report.to_dict()["checks"]
    return rec
