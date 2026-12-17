"""Load config/device.toml and fill in defaults."""
from __future__ import annotations

import copy
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config" / "device.toml"


def load(path: str | Path | None = None) -> dict:
    p = Path(path) if path else DEFAULT_CONFIG
    with open(p, "rb") as f:
        cfg = tomllib.load(f)
    for section in ("light", "camera", "roi", "display", "assay", "stabilization",
                    "qc", "storage", "security", "system"):
        cfg.setdefault(section, {})
    cfg["camera"].setdefault("tuning_overrides", {})
    cfg["_path"] = str(p)
    return cfg


def for_simulator(cfg: dict, data_dir: str | None, speed: float) -> dict:
    """Copy of the config adjusted for the laptop simulator."""
    c = copy.deepcopy(cfg)
    c["storage"]["data_dir"] = data_dir or str(ROOT / "data-sim")
    c["storage"]["usb_roots"] = [str(Path(c["storage"]["data_dir"]) / "usb")]
    c["display"]["fullscreen"] = False
    c["_sim_speed"] = max(1.0, float(speed))
    if c["_sim_speed"] > 1:
        # The stability window counts in assay seconds. A faster clock packs fewer
        # preview frames into it, so widen it until it holds a few frames again.
        st = c["stabilization"]
        st["poll_s"] = 0.15
        st["window_s"] = max(float(st.get("window_s", 5)), 0.6 * c["_sim_speed"])
        st["min_on_s"] = max(float(st.get("min_on_s", 30)), st["window_s"])
        st["timeout_s"] = max(float(st.get("timeout_s", 120)), 4 * st["window_s"])
    return c


def data_dir(cfg: dict) -> Path:
    return Path(cfg["storage"]["data_dir"]).expanduser()
