"""Step 4 of 4: the result, saved as soon as the photos pass QC."""
from __future__ import annotations

from app.ui.chart import RangeBar
from app.ui.text import conc_text, date_text, fmt, t
from app.ui.widgets import Header, Screen, ask, button, card, hbox, label, set_state, vbox
from app.workflow.measurement import calibration_from_row, result_view

STATUS_TEXT = {"ok": ("st_ok", "ok"), "below_loq": ("st_below_loq", "warn"),
               "below_lod": ("st_below_lod", "warn"), "above_range": ("st_above", "warn"),
               "qc_hold": ("st_hold", "fail")}
ADVICE = {"below_loq": "adv_less_dilution", "below_lod": "adv_less_dilution",
          "above_range": "adv_more_dilution", "qc_hold": "adv_recalibrate"}


def standard_colours(ctx, cal: dict | None):
    """Mean RGB of the lowest and highest standard of the calibration's session."""
    if not cal or not cal.get("session_id"):
        return None, None
    runs = [r for r in ctx.db.session_runs(cal["session_id"])
            if r["kind"] == "standard" and r["status"] == "captured" and not r["excluded_reason"]]
    if not runs:
        return None, None

    def mean(run):
        caps = ctx.db.captures(run["id"])
        return [sum(c[k] for c in caps) / len(caps) for k in ("r", "g", "b")]

    runs.sort(key=lambda r: r["std_conc_mM"])
    return mean(runs[0]), mean(runs[-1])


class ResultScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.run_id = None
        self.header = Header("")
        self.value = label("", "big", wrap=False)
        self.uncert = label("")
        self.bar = RangeBar()
        self.cuvette = label("", "muted")
        self.rgb = label("", "muted")
        self.calib = label("", "muted")
        self.status = label("")
        self.qc = label("")
        self.advice = label("")
        right = card()
        right.setFixedWidth(270)
        right.setLayout(vbox(self.status, self.qc, self.advice, None, spacing=8,
                             margins=(12, 10, 12, 10)))
        left = vbox(self.value, self.uncert, self.bar, self.cuvette, self.rgb, self.calib,
                    None, spacing=4)
        footer = hbox(button(t("photo_detail"), None, self.on_detail),
                      button(t("repeat"), None, self.on_repeat), None,
                      button(t("next_sample") + " ›", "primary", self.on_next, min_w=240))
        body = vbox(hbox(left, right, spacing=14), footer, spacing=8, margins=(18, 8, 18, 10))
        self.setLayout(vbox(self.header, body, spacing=0))

    def enter(self, run_id: int, **kw):
        self.run_id = run_id
        run = self.ctx.db.run(run_id)
        v = result_view(self.ctx, run)
        self.header.set_title(run["label"])
        self.header.set_right(t("step", n=4))
        status = run["status"]
        if status == "qc_hold":
            self.value.setText(t("held"))
            self.uncert.setText("")
        elif status == "below_lod":
            self.value.setText(f"< {conc_text(self.ctx, v['lod_sample'])}")
            self.uncert.setText(t("lod_note"))
        elif status == "above_range":
            self.value.setText(f"> {conc_text(self.ctx, v['upper_sample'])}")
            self.uncert.setText(t("upper_note"))
        else:
            self.value.setText(conc_text(self.ctx, run["sample_mM"]))
            note = t("estimate") if v["is_estimate"] else t("std_uncertainty")
            self.uncert.setText(f"± {conc_text(self.ctx, run['u_mM'], with_unit=True)} ({note})")
        cal = v["calibration"]
        lo, hi = standard_colours(self.ctx, cal)
        if cal:
            c = calibration_from_row(cal)
            self.bar.set_data(run["curve_mM"], c.x_max, c.lod, c.loq, lo, hi)
        self.bar.setVisible(bool(cal) and run["curve_mM"] is not None)
        if run["curve_mM"] is not None:
            d = run["dilution"]
            self.cuvette.setText(t("in_cuvette", conc=fmt(run["curve_mM"], 3),
                                   dil=fmt(d, 0 if d == int(d) else 1)))
        else:
            self.cuvette.setText("")
        rgb = v.get("rgb")
        sd = v.get("photo_sd_r")
        self.rgb.setText(t("rgb_line", r=fmt(rgb[0], 1), g=fmt(rgb[1], 1), b=fmt(rgb[2], 1),
                           sd=fmt(sd or 0, 2)) if rgb else "")
        self.calib.setText(t("cal_used", batch=cal["reagent_batch"],
                             date=date_text(cal["created_at"], with_time=False)) if cal else "")
        key, state = STATUS_TEXT.get(status, ("", None))
        self.status.setText(t(key) if key else "")
        set_state(self.status, state)
        warns = v["warnings"]
        if warns:
            self.qc.setText(t("qc_passed_with") + "\n" + "\n".join("• " + t(w + "_warn") for w in warns))
            set_state(self.qc, "warn")
        else:
            self.qc.setText(t("qc_passed") if status != "qc_hold" else t("qc_drift_msg"))
            set_state(self.qc, "ok" if status != "qc_hold" else "fail")
        self.advice.setText(t(ADVICE[status]) if status in ADVICE else "")

    def on_detail(self) -> None:
        self.win.go("detail", run_id=self.run_id, back="result")

    def on_repeat(self) -> None:
        choice = ask(self, t("repeat"), t("repeat_text"),
                     [("cancel", t("cancel"), None), ("new", t("repeat_new"), None),
                      ("same", t("repeat_same"), "primary")])
        if choice == "same":
            rid = self.win.measurement.repeat(self.run_id, same_cuvette=True)
            self.win.go("photo", run_id=rid, back="home")
        elif choice == "new":
            rid = self.win.measurement.repeat(self.run_id, same_cuvette=False)
            self.win.go("prep", run_id=rid, back="home")

    def on_next(self) -> None:
        ok, _ = self.win.measurement.can_measure()
        self.win.go("identity" if ok else "home")
