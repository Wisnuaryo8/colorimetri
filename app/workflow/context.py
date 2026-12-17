"""Shared application state passed to the workflow services and the UI."""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app import __version__
from app.clock import Clock
from app.config import data_dir
from app.core import profile as profile_mod
from app.core.qc import QcLimits, StabilityRule
from app.storage.db import Database


@dataclass
class AppContext:
    cfg: dict
    db: Database
    rig: object
    clock: Clock
    limits: QcLimits = field(init=False)
    stability: StabilityRule = field(init=False)
    version: str = __version__

    def __post_init__(self):
        self.limits = QcLimits.from_config(self.cfg["qc"], self.cfg["assay"])
        self.stability = StabilityRule.from_config(self.cfg["stabilization"])

    @property
    def data_dir(self) -> Path:
        return data_dir(self.cfg)

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"

    @property
    def assay(self) -> dict:
        return self.cfg["assay"]

    # profile ----------------------------------------------------------------
    def profile(self) -> dict:
        prof = self.db.active_profile()
        if prof is None:
            pid = self.db.save_profile(profile_mod.from_config(self.cfg), "device.toml")
            prof = self.db.profile(pid)
        return prof

    def save_profile(self, params: dict, name: str) -> dict:
        pid = self.db.save_profile(params, name)
        prof = self.db.profile(pid)
        self.rig.apply_profile(prof["params"])
        return prof

    # calibration state --------------------------------------------------------
    def calibration_state(self) -> tuple[dict | None, str | None]:
        """(active calibration, problem key or None)."""
        cal = self.db.active_calibration()
        if cal is None:
            return None, "no_calibration"
        if cal["profile_id"] != self.profile()["id"]:
            return cal, "calibration_profile_changed"
        return cal, None

    def calibration_age_days(self, cal: dict) -> float:
        made = datetime.fromisoformat(cal["created_at"])
        return (datetime.now(timezone.utc) - made).total_seconds() / 86400

    def free_gb(self) -> float:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        return shutil.disk_usage(self.data_dir).free / 1e9

    def clock_suspicious(self) -> bool:
        """No RTC on the Pi 4: a year before the app was written means the clock is unset."""
        return datetime.now(timezone.utc).year < 2025
