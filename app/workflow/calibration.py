"""On-device calibration (design doc section 5.2)."""
from __future__ import annotations

import numpy as np

from app.core import quant
from app.workflow import capture
from app.workflow.incubation import TimerBook
from app.workflow.measurement import CHANNEL_INDEX

PAPER_TEMPLATE = list(quant.PAPER_STANDARDS_MM)


class CalibrationService:
    def __init__(self, ctx, timers: TimerBook):
        self.ctx = ctx
        self.db = ctx.db
        self.timers = timers

    @property
    def n_blanks(self) -> int:
        return int(self.ctx.assay.get("blank_replicates", quant.MIN_BLANKS))

    # session ------------------------------------------------------------------
    def start(self, reagent_batch: str, operator: str | None, concentrations) -> int:
        batch = reagent_batch.strip()
        if not batch:
            raise ValueError("batch_required")
        conc = [float(c) for c in concentrations]
        if len(conc) < quant.MIN_POINTS or len(set(conc)) < 2:
            raise ValueError("cal_need_points")
        if any(c < 0 for c in conc):
            raise ValueError("conc_negative")
        prof = self.ctx.profile()
        sid = self.db.create_session(prof["id"], batch, operator or None)
        for c in conc:
            self.add_standard(sid, c)
        self.db.create_run(kind="blank", label="blank", operator=operator or None, dilution=1,
                           session_id=sid, app_version=self.ctx.version,
                           profile_id=prof["id"])
        return sid

    def add_standard(self, sid: int, conc_mM: float) -> int:
        sess = self.db.session(sid)
        return self.db.create_run(kind="standard", label=f"{conc_mM:g} mM",
                                  operator=sess["operator"], std_conc_mM=float(conc_mM),
                                  dilution=1, session_id=sid, app_version=self.ctx.version,
                                  profile_id=sess["profile_id"])

    def session_problem(self, sid: int) -> str | None:
        sess = self.db.session(sid)
        if sess is None or sess["state"] != "open":
            return "session_closed"
        if sess["profile_id"] != self.ctx.profile()["id"]:
            return "session_profile_changed"
        return None

    def abandon(self, sid: int) -> None:
        self.db.abandon_session(sid)

    def exclude(self, run_id: int, reason: str) -> None:
        if not reason.strip():
            raise ValueError("exclude_reason_required")
        self.db.update_run(run_id, excluded_reason=reason.strip())

    def include(self, run_id: int) -> None:
        self.db.update_run(run_id, excluded_reason=None)

    # captures -----------------------------------------------------------------
    def blank_count(self, run_id: int) -> int:
        return len(self.db.replicate_means(run_id))

    def capture(self, run_id: int, progress=None) -> dict:
        """Blocking. Standards take one set of photos; the blank takes one replicate."""
        run = self.db.run(run_id)
        problem = self.session_problem(run["session_id"])
        if problem:
            raise RuntimeError(problem)
        params = self.ctx.profile()["params"]
        if run["kind"] == "blank":
            self.ctx.rig.reinsert_cuvette()  # physical step on the device, simulated here
        try:
            outcome = capture.take(self.ctx, params, int(self.ctx.assay["photos"]),
                                   progress=progress)
        except capture.MetadataMismatch:
            self.db.merge_qc(run_id, attempt=capture.attempt_record(self.ctx, None, "qc_meta"))
            return {"ok": False, "reason": "qc_meta"}
        if not outcome.report.passed:
            reason = outcome.report.first_failure()
            self.db.merge_qc(run_id, attempt=capture.attempt_record(self.ctx, outcome, reason))
            return {"ok": False, "reason": reason, "outcome": outcome}
        replicate = self.blank_count(run_id) + 1 if run["kind"] == "blank" else 1
        capture.save(self.ctx, run_id, outcome, replicate=replicate)
        done = run["kind"] == "standard" or replicate >= self.n_blanks
        fields = {"captured_at": self.ctx.clock.utc_iso()}
        if done:
            fields["status"] = "captured"
        self.db.update_run(run_id, **fields)
        return {"ok": True, "run_id": run_id, "replicate": replicate, "done": done}

    # curve --------------------------------------------------------------------
    def points(self, sid: int, channel: str = "R") -> list[dict]:
        ch = "rgb"[CHANNEL_INDEX[channel]]
        out = []
        for run in self.db.session_runs(sid):
            if run["kind"] != "standard" or run["status"] != "captured":
                continue
            caps = self.db.captures(run["id"])
            out.append({"run_id": run["id"], "conc": run["std_conc_mM"],
                        "value": float(np.mean([c[ch] for c in caps])),
                        "excluded": run["excluded_reason"]})
        return out

    def blank_values(self, sid: int, channel: str = "R") -> list[float]:
        ch = "rgb"[CHANNEL_INDEX[channel]]
        blank = next((r for r in self.db.session_runs(sid) if r["kind"] == "blank"), None)
        if blank is None:
            return []
        return [float(m[ch]) for m in self.db.replicate_means(blank["id"])]

    def fit(self, sid: int, channel: str = "R") -> tuple[quant.Calibration | None, list[str]]:
        """Current curve (a preview while points or blanks are missing) and what blocks it."""
        pts = [p for p in self.points(sid, channel) if not p["excluded"]]
        blanks = self.blank_values(sid, channel)
        if len({p["conc"] for p in pts}) < 2:
            return None, quant.activation_problems(None, len(blanks))
        x = [p["conc"] for p in pts]
        y = [p["value"] for p in pts]
        if len(pts) >= quant.MIN_POINTS and len(blanks) >= 2:
            cal = quant.fit(x, y, blanks)
        else:
            cal = _preview_fit(x, y, blanks)
        enough = cal if len(pts) >= quant.MIN_POINTS else None
        return cal, quant.activation_problems(enough, len(blanks))

    def reference_rgb(self, sid: int) -> np.ndarray:
        caps = []
        for run in self.db.session_runs(sid):
            if run["kind"] == "standard" and run["status"] == "captured" \
                    and not run["excluded_reason"]:
                caps.extend(self.db.captures(run["id"]))
        if not caps:
            raise ValueError("cal_need_points")
        return np.array([[c["ref_r"], c["ref_g"], c["ref_b"]] for c in caps]).mean(axis=0)

    def activate(self, sid: int, channel: str = "R") -> int:
        problem = self.session_problem(sid)
        if problem:
            raise ValueError(problem)
        cal, problems = self.fit(sid, channel)
        if problems or cal is None or cal.sd_blank == 0:
            raise ValueError(problems[0] if problems else "cal_need_blanks")
        return self.db.activate_calibration(sid, channel, cal.to_dict(),
                                            self.reference_rgb(sid),
                                            float(self.ctx.assay.get("basis_factor", 1.0)))


def _preview_fit(x, y, blanks) -> quant.Calibration:
    """Same regression as quant.fit, allowed with fewer points for the live chart."""
    xs = np.asarray(x, float)
    ys = np.asarray(y, float)
    sxx = float(((xs - xs.mean()) ** 2).sum())
    slope = float(((xs - xs.mean()) * (ys - ys.mean())).sum() / sxx)
    intercept = float(ys.mean() - slope * xs.mean())
    sse = float(((ys - (slope * xs + intercept)) ** 2).sum())
    sst = float(((ys - ys.mean()) ** 2).sum())
    dof = max(1, len(xs) - 2)
    sd_blank = float(np.std(blanks, ddof=1)) if len(blanks) >= 2 else 0.0
    return quant.Calibration(slope, intercept, 1 - sse / sst if sst else 0.0,
                             (sse / dof) ** 0.5, len(xs), float(xs.mean()), sxx,
                             float(xs.min()), float(xs.max()), sd_blank)
