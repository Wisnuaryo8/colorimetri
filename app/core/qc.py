"""Quality checks for every capture (design doc section 9).

The limits are starting values. Set them again after the drift test on the
real device; they live in config/device.toml under [qc].
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

PASS, WARN, FAIL, SKIP = "pass", "warn", "fail", "skip"


@dataclass(frozen=True)
class QcLimits:
    meta_tolerance: float = 0.01      # exposure and gain, relative
    max_saturated: float = 0.001      # fraction of ROI pixels >= 254
    max_roi_sd: float = 8.0           # pixel SD inside the sample ROI (count)
    max_photo_sd: float = 1.0         # SD of R across the photos of one cuvette
    drift_warn: float = 1.0           # reference ROI vs calibration (count)
    drift_hold: float = 3.0
    min_presence: float = 15.0        # RGB distance from the empty chamber
    min_reference: float = 120.0      # reference ROI darker than this: lamp is off
    max_cal_age_days: float = 7.0
    late_after_s: float = 1800.0      # capture later than this after mixing

    @classmethod
    def from_config(cls, qc: dict, assay: dict | None = None) -> "QcLimits":
        known = {k: float(v) for k, v in qc.items() if k in cls.__dataclass_fields__}
        if assay and "late_warning_s" in assay:
            known["late_after_s"] = float(assay["late_warning_s"])
        return cls(**known)


@dataclass
class PhotoStats:
    """Statistics of one photo, computed by core.roi.roi_stats."""
    sample: dict
    reference: dict
    exposure_us: float
    gain: float


@dataclass
class Check:
    key: str          # message key, translated by the UI
    state: str        # pass / warn / fail / skip
    value: float | None = None
    limit: float | None = None


@dataclass
class QcReport:
    checks: list[Check] = field(default_factory=list)

    @property
    def failed(self) -> list[Check]:
        return [c for c in self.checks if c.state == FAIL]

    @property
    def warnings(self) -> list[Check]:
        return [c for c in self.checks if c.state == WARN]

    @property
    def hold(self) -> bool:
        """Photos are fine but the lamp drifted past the hold limit: keep no result."""
        failed = self.failed
        return bool(failed) and all(c.key == "qc_drift" for c in failed)

    @property
    def passed(self) -> bool:
        return not self.failed

    def first_failure(self) -> str | None:
        return self.failed[0].key if self.failed else None

    def to_dict(self) -> dict:
        return {"checks": [c.__dict__ for c in self.checks]}


def metadata_ok(exposure_us: float, gain: float, profile: dict, limits: QcLimits) -> bool:
    """True if the camera really applied the locked exposure and gain."""
    exp_want, gain_want = float(profile["exposure_us"]), float(profile["gain"])
    return (abs(exposure_us - exp_want) <= limits.meta_tolerance * exp_want
            and abs(gain - gain_want) <= limits.meta_tolerance * gain_want)


def evaluate(photos: list[PhotoStats], limits: QcLimits, *,
             empty_rgb=None, calibration_ref=None) -> QcReport:
    """Run the per-capture checks. calibration_ref is given for samples only."""
    rep = QcReport()
    means = np.array([p.sample["mean"] for p in photos], float)
    mean_rgb = means.mean(axis=0)
    refs = np.array([p.reference["mean"] for p in photos], float)

    lamp = float(refs.max(axis=1).min())
    rep.checks.append(Check("qc_lamp", PASS if lamp >= limits.min_reference else FAIL,
                            lamp, limits.min_reference))

    if empty_rgb is None:
        rep.checks.append(Check("qc_presence", SKIP))
    else:
        dist = float(np.linalg.norm(mean_rgb - np.asarray(empty_rgb, float)))
        rep.checks.append(Check("qc_presence", PASS if dist >= limits.min_presence else FAIL,
                                dist, limits.min_presence))

    sat = max(p.sample["saturated"] for p in photos)
    rep.checks.append(Check("qc_saturated", PASS if sat < limits.max_saturated else FAIL,
                            sat, limits.max_saturated))

    roi_sd = max(float(np.max(p.sample["sd"])) for p in photos)
    rep.checks.append(Check("qc_uniformity", PASS if roi_sd <= limits.max_roi_sd else FAIL,
                            roi_sd, limits.max_roi_sd))

    photo_sd = float(np.std(means[:, 0], ddof=1)) if len(photos) > 1 else 0.0
    rep.checks.append(Check("qc_repeat", PASS if photo_sd <= limits.max_photo_sd else FAIL,
                            photo_sd, limits.max_photo_sd))

    if calibration_ref is None:
        rep.checks.append(Check("qc_drift", SKIP))
    else:
        ref_now = refs.mean(axis=0)
        drift = float(np.max(np.abs(ref_now - np.asarray(calibration_ref, float))))
        if drift <= limits.drift_warn:
            state = PASS
        elif drift <= limits.drift_hold:
            state = WARN
        else:
            state = FAIL
        rep.checks.append(Check("qc_drift", state, drift, limits.drift_hold))
    return rep


def timing_check(elapsed_s: float | None, reaction_s: float, limits: QcLimits,
                 skipped: bool) -> Check:
    """Reaction time between adding the sample and the photo."""
    if elapsed_s is None:
        return Check("qc_timing", SKIP)
    if skipped or elapsed_s < reaction_s:
        return Check("qc_timing_early", WARN, elapsed_s, reaction_s)
    if elapsed_s > limits.late_after_s:
        return Check("qc_timing_late", WARN, elapsed_s, limits.late_after_s)
    return Check("qc_timing", PASS, elapsed_s, reaction_s)


@dataclass(frozen=True)
class StabilityRule:
    min_on_s: float = 30.0
    window_s: float = 5.0
    max_sd: float = 0.5
    timeout_s: float = 120.0

    @classmethod
    def from_config(cls, cfg: dict) -> "StabilityRule":
        return cls(**{k: float(v) for k, v in cfg.items() if k in cls.__dataclass_fields__})


def lamp_state(samples: list[tuple[float, float]], on_since: float, now: float,
               rule: StabilityRule) -> tuple[str, float | None]:
    """samples: (time_s, reference R mean). Returns (state, sd).

    state is "warming", "stable", "unstable" or "timeout".
    """
    on_for = now - on_since
    recent = [v for t, v in samples if t >= now - rule.window_s]
    sd = float(np.std(recent, ddof=1)) if len(recent) >= 3 else None
    if on_for >= rule.min_on_s and sd is not None and sd < rule.max_sd:
        return "stable", sd
    if on_for >= rule.timeout_s:
        return "timeout", sd
    return ("warming" if on_for < rule.min_on_s else "unstable"), sd
