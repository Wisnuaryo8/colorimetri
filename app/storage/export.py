"""Export results, calibrations and photos to a USB stick.

Everything is written into a temporary folder first and renamed when
complete, so a stick pulled out early never holds a half-written export that
looks finished.
"""
from __future__ import annotations

import csv
import os
import shutil
from datetime import datetime
from pathlib import Path

RESULT_COLUMNS = ["run_id", "code", "captured_at_utc", "operator", "dilution", "r", "g", "b",
                  "photo_sd_r", "curve_mM", "sample_mM", "u_mM", "status", "warnings",
                  "calibration_id", "reagent_batch", "repeat_of", "note", "images"]
CAL_COLUMNS = ["id", "created_at_utc", "reagent_batch", "operator", "channel", "slope",
               "intercept", "r2", "s_yx", "n", "x_min", "x_max", "sd_blank", "lod_mM",
               "loq_mM", "ref_r", "ref_g", "ref_b", "basis_factor", "profile_id", "is_active"]


def find_targets(roots) -> list[Path]:
    """Writable mount points one or two levels below the roots (/media/<user>/<stick>)."""
    found = set()
    for root in roots:
        base = Path(root).expanduser()
        if not base.is_dir():
            continue
        level1 = [p for p in base.iterdir() if p.is_dir()]
        for c in level1 + [q for p in level1 for q in p.iterdir() if q.is_dir()]:
            if os.path.ismount(c) and os.access(c, os.W_OK):
                found.add(c)
    return sorted(found)


def export(db, data_dir: Path, target: Path, runs: list[dict], include_images=True) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    final = target / f"colorimetri-{stamp}"
    tmp = target / f".colorimetri-{stamp}.partial"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    try:
        cal_ids = set()
        with open(tmp / "results.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(RESULT_COLUMNS)
            for run in runs:
                full = db.run(run["id"])
                caps = db.captures(run["id"])
                rel_imgs = []
                if include_images:
                    for c in caps:
                        if c["image_path"] and (data_dir / c["image_path"]).exists():
                            dest = tmp / "images" / Path(c["image_path"]).name
                            dest.parent.mkdir(exist_ok=True)
                            shutil.copy2(data_dir / c["image_path"], dest)
                            rel_imgs.append(f"images/{dest.name}")
                cal = db.calibration(full["calibration_id"]) if full["calibration_id"] else None
                if cal:
                    cal_ids.add(cal["id"])
                mean = [sum(c[k] for c in caps) / len(caps) if caps else None
                        for k in ("r", "g", "b")]
                w.writerow([full["id"], full["label"], full["captured_at"], full["operator"] or "",
                            full["dilution"], *_fmt(mean), _fmt1(full["qc"].get("photo_sd_r")),
                            _fmt1(full["curve_mM"]), _fmt1(full["sample_mM"]),
                            _fmt1(full["u_mM"]), full["status"],
                            ";".join(full["qc"].get("warnings", [])),
                            full["calibration_id"] or "", cal["reagent_batch"] if cal else "",
                            full["repeat_of"] or "", full["note"] or "", ";".join(rel_imgs)])
        with open(tmp / "calibrations.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(CAL_COLUMNS)
            for cid in sorted(cal_ids):
                c = db.calibration(cid)
                lod = 3 * c["sd_blank"] / abs(c["slope"])
                w.writerow([c["id"], c["created_at"], c["reagent_batch"], c["operator"] or "",
                            c["channel"], c["slope"], c["intercept"], c["r2"], c["s_yx"], c["n"],
                            c["x_min"], c["x_max"], c["sd_blank"], lod, lod * 10 / 3,
                            c["ref_r"], c["ref_g"], c["ref_b"], c["basis_factor"],
                            c["profile_id"], c["is_active"]])
        if hasattr(os, "sync"):
            os.sync()
        os.replace(tmp, final)
        if hasattr(os, "sync"):
            os.sync()
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return final


def _fmt1(v):
    return "" if v is None else f"{v:.6g}"


def _fmt(values):
    return [_fmt1(v) for v in values]
