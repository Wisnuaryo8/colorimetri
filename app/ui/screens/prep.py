"""Step 2 of 4: pre-reaction and incubation timers for one cuvette."""
from __future__ import annotations

from app.ui.text import fmt, mmss, run_title, t
from app.ui.widgets import Header, Screen, button, card, confirm, hbox, label, set_state, vbox
from app.workflow.incubation import AWAIT_SAMPLE, IDENTITY, INCUBATING, PREREACTION, READY


class PrepScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.run_id = None
        self.back = "home"
        self.header = Header("", back=t("home"), on_back=self.go_back)
        self.mark1, self.mark2 = label("", "title", wrap=False), label("", "title", wrap=False)
        self.mark1.setFixedWidth(28)
        self.mark2.setFixedWidth(28)
        self.step1 = label("")
        self.step2 = label("")
        self.btn1 = button(t("start_pre"), "primary", self.on_pre, min_w=200)
        self.btn2 = button(t("start_reaction"), "primary", self.on_reaction, min_w=200)
        self.timer = label("", "timer", wrap=False)
        self.timer_caption = label("", "muted", wrap=False)
        self.add_other = button(t("add_other"), None, lambda: win.go("identity"))
        self.cancel_btn = button(t("cancel_cuvette"), "quiet", self.on_cancel)
        self.skip_btn = button(t("skip") + "…", None, self.on_skip)
        self.photo_btn = button(t("go_photo") + " ›", "primary", self.on_photo, min_w=220)

        steps = card()
        steps.setLayout(vbox(hbox(self.mark1, self.step1, self.btn1, spacing=10),
                             hbox(self.mark2, self.step2, self.btn2, spacing=10),
                             spacing=10, margins=(14, 10, 14, 10)))
        timer_box = vbox(self.timer, self.timer_caption, spacing=0)
        body = vbox(steps, hbox(None, timer_box, None), None,
                    hbox(self.add_other, self.cancel_btn, None, self.skip_btn, self.photo_btn),
                    spacing=8, margins=(16, 10, 16, 10))
        self.setLayout(vbox(self.header, body, spacing=0))

    def go_back(self) -> None:
        self.win.go(self.back)

    def enter(self, run_id: int, back: str = "home", **kw):
        self.run_id, self.back = run_id, back
        run = self.ctx.db.run(run_id)
        self.header.back.setText("‹ " + (t("calibration") if back == "calibration" else t("home")))
        self.header.set_title(run_title(run))
        self.header.set_right(t("step", n=2) if run["kind"] == "sample" else "")
        self.step1.setText(t("prep_step1", pre=fmt(self.ctx.assay["pre_reaction_s"] / 60, 0)))
        what = {"sample": t("what_sample"), "blank": t("what_blank"),
                "standard": t("what_standard", conc=fmt(run["std_conc_mM"] or 0, 2))}[run["kind"]]
        self.step2.setText(t("prep_step2", what=what))
        self.btn2.setText(t("start_reaction_n", n=fmt(self.ctx.assay["reaction_s"] / 60, 0)))
        self.btn1.setText(t("start_pre_n", n=fmt(self.ctx.assay["pre_reaction_s"] / 60, 0)))
        self.add_other.setVisible(run["kind"] == "sample")
        self.tick()

    def tick(self) -> None:
        if self.run_id is None:
            return
        run = self.ctx.db.run(self.run_id)
        if run is None or run["status"] is not None:
            return
        ph = self.win.timers.phase(run)
        pre_done = ph.name in (AWAIT_SAMPLE, INCUBATING, READY)
        self.mark1.setText("✓" if pre_done else "●")
        self.mark2.setText("✓" if ph.name in (INCUBATING, READY) else
                           ("●" if pre_done else "○"))
        self.btn1.setVisible(ph.name == IDENTITY)
        self.btn2.setVisible(ph.name in (AWAIT_SAMPLE, IDENTITY, PREREACTION))
        self.btn2.setEnabled(ph.name == AWAIT_SAMPLE)
        ready = ph.name == READY
        self.photo_btn.setVisible(ready)
        self.skip_btn.setVisible(not ready)
        if ph.name == PREREACTION:
            self.timer.setText(mmss(ph.remaining_s))
            self.timer_caption.setText(t("pre_left"))
        elif ph.name == INCUBATING:
            self.timer.setText(mmss(ph.remaining_s))
            self.timer_caption.setText(t("reaction_left"))
        elif ready:
            self.timer.setText(t("ready_photo"))
            late = ph.elapsed_s is not None and ph.elapsed_s > self.ctx.limits.late_after_s
            self.timer_caption.setText(t("ready_late") if late else
                                       (t("ready_skipped") if run["timing_skipped"] else ""))
            set_state(self.timer_caption, "warn" if late or run["timing_skipped"] else None)
        else:
            self.timer.setText(mmss(self.ctx.assay["reaction_s"]))
            self.timer_caption.setText(t("reaction_time"))
            set_state(self.timer_caption, None)

    def on_pre(self) -> None:
        self.win.measurement.start_prereaction(self.run_id)
        self.tick()

    def on_reaction(self) -> None:
        self.win.measurement.start_incubation(self.run_id)
        self.tick()

    def on_skip(self) -> None:
        if confirm(self, t("skip_title"), t("skip_text"), t("skip_confirm"), "primary"):
            self.win.measurement.skip_timer(self.run_id)
            self.on_photo()

    def on_photo(self) -> None:
        self.win.go("photo", run_id=self.run_id, back=self.back)

    def on_cancel(self) -> None:
        run = self.ctx.db.run(self.run_id)
        if confirm(self, t("cancel_cuvette"), t("cancel_text", code=run_title(run)),
                   t("cancel_cuvette"), None):
            self.win.measurement.cancel(self.run_id)
            self.go_back()
