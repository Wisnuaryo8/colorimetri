"""Guided sample measurement (design doc section 5.1)."""
from __future__ import annotations

import json

from app.core import qc
from app.core.quant import Calibration, Status, quantify
from app.workflow import capture
from app.workflow.incubation import TimerBook

CHANNEL_INDEX = {"R": 0, "G": 1, "B": 2}


def calibration_from_row(row: dict) -> Calibration:
    return Calibration(slope=row["slope"], intercept=row["intercept"], r2=row["r2"],
                       s_yx=row["s_yx"], n=row["n"], x_mean=row["x_mean"], sxx=row["sxx"],
                       x_min=row["x_min"], x_max=row["x_max"], sd_blank=row["sd_blank"])


class MeasurementService:
    def __init__(self, ctx, timers: TimerBook):
        self.ctx = ctx
        self.db = ctx.db
        self.timers = timers

    # gate --------------------------------------------------------------------
    def can_measure(self) -> tuple[bool, str | None]:
        cal, problem = self.ctx.calibration_state()
        return problem is None, problem

    # identity and timers ------------------------------------------------------
    def next_code(self) -> str:
        return self.db.next_sample_code(self.ctx.assay.get("sample_prefix", "U-"))

    def new_sample(self, code: str, dilution: float, operator: str | None,
                   note: str | None) -> int:
        code = code.strip()
        if not code:
            raise ValueError("sample_code_required")
        if dilution < 1:
            raise ValueError("dilution_invalid")
        return self.db.create_run(kind="sample", label=code, operator=operator or None,
                                  dilution=float(dilution), note=note or None,
                                  app_version=self.ctx.version,
                                  profile_id=self.ctx.profile()["id"])

    def start_prereaction(self, run_id: int) -> None:
        self.db.update_run(run_id, prereaction_start=self.ctx.clock.utc_iso())
        self.timers.mark_prereaction(run_id)

    def start_incubation(self, run_id: int) -> None:
        self.db.update_run(run_id, incubation_start=self.ctx.clock.utc_iso())
        self.timers.mark_incubation(run_id)

    def skip_timer(self, run_id: int) -> None:
        """Photo allowed early; the result is flagged as off-protocol timing."""
        run = self.db.run(run_id)
        if run["incubation_start"] is None:
            self.start_incubation(run_id)
        self.db.update_run(run_id, timing_skipped=1)

    def cancel(self, run_id: int) -> None:
        self.db.update_run(run_id, status="cancelled")

    def repeat(self, run_id: int, same_cuvette: bool) -> int:
        """New run for the same sample. Old results stay untouched."""
        old = self.db.run(run_id)
        kw = dict(kind="sample", label=old["label"], operator=old["operator"],
                  dilution=old["dilution"], note=old["note"], app_version=self.ctx.version,
                  profile_id=self.ctx.profile()["id"], repeat_of=old["repeat_of"] or run_id)
        if same_cuvette:
            kw.update(prereaction_start=old["prereaction_start"],
                      incubation_start=old["incubation_start"],
                      timing_skipped=old["timing_skipped"])
        return self.db.create_run(**kw)

    def queue(self) -> list[tuple[dict, object]]:
        """Open sample cuvettes with their phase, for the home screen strip."""
        return [(r, self.timers.phase(r)) for r in self.db.open_sample_runs()
                if r["prereaction_start"] or r["incubation_start"]]

    # capture ------------------------------------------------------------------
    def capture(self, run_id: int, progress=None) -> dict:
        """Blocking. Call from a worker thread. Returns a summary for the UI."""
        run = self.db.run(run_id)
        cal_row, problem = self.ctx.calibration_state()
        if problem:
            raise RuntimeError(problem)
        params = self.ctx.profile()["params"]
        ref = (cal_row["ref_r"], cal_row["ref_g"], cal_row["ref_b"])
        try:
            outcome = capture.take(self.ctx, params, int(self.ctx.assay["photos"]),
                                   calibration_ref=ref, progress=progress)
        except capture.MetadataMismatch:
            self.db.merge_qc(run_id, attempt=capture.attempt_record(self.ctx, None, "qc_meta"))
            return {"ok": False, "reason": "qc_meta"}

        elapsed = self.timers.incubation_elapsed(run)
        timing = qc.timing_check(elapsed, self.timers.reaction_s, self.ctx.limits,
                                 bool(run["timing_skipped"]))
        report = outcome.report
        if not report.passed and not report.hold:
            reason = report.first_failure()
            self.db.merge_qc(run_id, attempt=capture.attempt_record(self.ctx, outcome, reason))
            return {"ok": False, "reason": reason, "outcome": outcome}

        capture.save(self.ctx, run_id, outcome)
        cal = calibration_from_row(cal_row)
        ch = CHANNEL_INDEX[cal_row["channel"]]
        photos = [p.sample["mean"][ch] for p in outcome.photos]
        checks = report.to_dict()["checks"] + [timing.__dict__]
        age = self.ctx.calibration_age_days(cal_row)
        warnings = [c["key"] for c in checks if c["state"] == qc.WARN]
        if age > self.ctx.limits.max_cal_age_days:
            warnings.append("qc_cal_old")
        fields = dict(captured_at=self.ctx.clock.utc_iso(), calibration_id=cal_row["id"])
        if report.hold:
            fields["status"] = "qc_hold"
        else:
            res = quantify(cal, photos, dilution=run["dilution"],
                           basis_factor=cal_row["basis_factor"])
            fields.update(status=res.status.value, curve_mM=res.curve_mM,
                          sample_mM=res.sample_mM, u_mM=res.u_mM)
        qc_doc = run["qc"]
        qc_doc.update(checks=checks, warnings=warnings, elapsed_s=elapsed,
                      photo_sd_r=outcome.photo_sd_r, meta_retry=outcome.meta_retry)
        fields["qc_json"] = json.dumps(qc_doc)
        self.db.update_run(run_id, **fields)
        return {"ok": True, "run_id": run_id}


def result_view(ctx, run: dict) -> dict:
    """Numbers the result screen needs, all derived from stored data."""
    cal = ctx.db.calibration(run["calibration_id"]) if run["calibration_id"] else None
    caps = ctx.db.captures(run["id"])
    view = {"run": run, "calibration": cal, "captures": caps, "status": run["status"],
            "warnings": run["qc"].get("warnings", []), "photo_sd_r": run["qc"].get("photo_sd_r")}
    if caps:
        view["rgb"] = [sum(c[k] for c in caps) / len(caps) for k in ("r", "g", "b")]
    if cal:
        c = calibration_from_row(cal)
        k = run["dilution"] * cal["basis_factor"]
        view.update(lod_sample=c.lod * k, upper_sample=c.x_max * k, loq_sample=c.loq * k,
                    factor=k)
    view["is_estimate"] = run["status"] == Status.BELOW_LOQ.value
    return view
