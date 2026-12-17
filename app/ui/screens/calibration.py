"""Calibration: overview, new session form, and the session workspace."""
from __future__ import annotations

import re

from app.ui.chart import XYChart
from app.ui.qt import Qt, QtWidgets
from app.ui.screens.sample import pick_operator
from app.ui.text import date_text, fmt, mmss, run_title, signed, t
from app.ui.widgets import (
    ChoiceRow,
    Header,
    Screen,
    TouchLineEdit,
    ask,
    ask_number,
    ask_text,
    button,
    card,
    confirm,
    hbox,
    label,
    set_state,
    touch_scroll,
    vbox,
)
from app.workflow.calibration import PAPER_TEMPLATE
from app.workflow.incubation import AWAIT_SAMPLE, IDENTITY, INCUBATING, PREREACTION, READY


def parse_concentrations(text: str) -> list[float]:
    parts = [p for p in re.split(r"[;\s]+", text.strip()) if p]
    return [float(p.replace(",", ".")) for p in parts]


def conc_list_text(values) -> str:
    return "; ".join(fmt(v, 2).rstrip("0").rstrip(",.") if v else "0" for v in values)


def equation(channel: str, slope: float, intercept: float) -> str:
    return f"{channel} = {fmt(slope, 3)}·C {signed(intercept, 2)}"


class NewCalibrationScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.header = Header(t("cal_new"), back=t("calibration"),
                             on_back=lambda: win.go("calibration"))
        kb = bool(self.ctx.cfg["display"].get("onscreen_keyboard", True))
        note = label(t("cal_basis_note"))
        note.setObjectName("banner")
        self.batch = TouchLineEdit(t("reagent_batch"), keyboard=kb)
        self.operator = None
        self.operator_btn = button(t("operator_pick_short"), None, self.on_operator)
        self.template = ChoiceRow([("paper", t("tpl_paper")), ("custom", t("tpl_custom"))], "paper")
        self.template.changed.connect(lambda _: self.refresh())
        self.custom = TouchLineEdit(t("tpl_custom_prompt"), keyboard=kb)
        self.custom.textChanged.connect(lambda _: self.refresh())
        self.summary = label("", "muted")
        self.error = label("")
        form = QtWidgets.QGridLayout()
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.addWidget(label(t("reagent_batch"), wrap=False), 0, 0)
        form.addWidget(self.batch, 0, 1)
        form.addWidget(label(t("operator"), wrap=False), 0, 2)
        form.addWidget(self.operator_btn, 0, 3)
        form.addWidget(label(t("standards"), wrap=False), 1, 0)
        form.addWidget(self.template, 1, 1, 1, 3)
        form.addWidget(self.custom, 2, 1, 1, 3)
        form.setColumnStretch(1, 1)
        start = button(t("cal_start") + " ›", "primary", self.on_start, min_w=240)
        body = vbox(note, form, self.summary, None, hbox(self.error, start, spacing=12),
                    spacing=8, margins=(16, 8, 16, 8))
        self.setLayout(vbox(self.header, body, spacing=0))

    def enter(self, **kw):
        self.batch.clear()
        self.error.clear()
        self.template.set_value("paper")
        self.custom.setText(conc_list_text(PAPER_TEMPLATE))
        names = self.ctx.db.recent_operators(1)
        self.operator = names[0] if names else None
        self.operator_btn.setText(self.operator or t("operator_pick_short"))
        self.refresh()

    def on_operator(self) -> None:
        name = pick_operator(self, self.ctx, self.operator)
        if name:
            self.operator = name
            self.operator_btn.setText(name)

    def concentrations(self) -> list[float]:
        if self.template.value() == "paper":
            return PAPER_TEMPLATE
        return parse_concentrations(self.custom.text())

    def refresh(self) -> None:
        self.custom.setVisible(self.template.value() == "custom")
        try:
            conc = self.concentrations()
            self.summary.setText(t("cal_summary", n=len(conc), list=conc_list_text(conc),
                                   blanks=self.win.calibration.n_blanks))
        except ValueError:
            self.summary.setText(t("tpl_parse_error"))

    def on_start(self) -> None:
        try:
            sid = self.win.calibration.start(self.batch.text(), self.operator, self.concentrations())
        except ValueError as exc:
            key = str(exc)
            self.error.setText(t(key) if key in ("batch_required", "cal_need_points",
                                                 "conc_negative") else t("tpl_parse_error"))
            set_state(self.error, "fail")
            return
        self.win.go("calibration", session_id=sid)


class CalibrationScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.sid = None
        self.channel = "R"
        self.header = Header(t("calibration"), back=t("home"), on_back=lambda: win.go("home"))

        # overview
        self.active = label("")
        self.active_state = label("")
        active_card = card()
        active_card.setLayout(vbox(label(t("cal_active"), "section"), self.active,
                                   self.active_state, spacing=4, margins=(14, 10, 14, 10)))
        self.past = QtWidgets.QVBoxLayout()
        past_holder = QtWidgets.QWidget()
        past_holder.setLayout(self.past)
        past_area = QtWidgets.QScrollArea()
        past_area.setWidget(past_holder)
        past_area.setWidgetResizable(True)
        touch_scroll(past_area)
        self.overview = QtWidgets.QWidget()
        self.overview.setLayout(vbox(active_card, label(t("cal_history"), "section"), past_area,
                                     hbox(None, button(t("cal_new") + " ›", "primary",
                                                       lambda: win.go("cal_new"), min_w=260)),
                                     spacing=8, margins=(16, 10, 16, 10)))

        # workspace
        self.hint = label("", "section")
        self.rows = QtWidgets.QVBoxLayout()
        self.rows.setSpacing(6)
        rows_holder = QtWidgets.QWidget()
        rows_holder.setLayout(self.rows)
        rows_area = QtWidgets.QScrollArea()
        rows_area.setWidget(rows_holder)
        rows_area.setWidgetResizable(True)
        rows_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        touch_scroll(rows_area)
        self.row_buttons: dict[int, QtWidgets.QPushButton] = {}
        left = vbox(self.hint, rows_area,
                    hbox(button(t("add_point"), None, self.on_add_point),
                         button(t("cal_abandon_short"), "quiet", self.on_abandon), spacing=6),
                    spacing=6)
        self.channel_row = ChoiceRow([("R", "R"), ("G", "G"), ("B", "B")], "R")
        self.channel_row.changed.connect(self.on_channel)
        self.chart = XYChart(t("chart_x"), "R")
        self.stats = label("", "muted")
        self.problems = label("")
        self.activate_btn = button(t("activate"), "primary", self.on_activate, min_w=180)
        ws_right = vbox(hbox(label(t("channel"), wrap=False), self.channel_row, None),
                        self.chart, self.stats, hbox(self.problems, self.activate_btn, spacing=8),
                        spacing=6)
        ws_right.setStretch(1, 1)
        left_w = QtWidgets.QWidget()
        left_w.setLayout(left)
        left_w.setFixedWidth(320)
        self.workspace = QtWidgets.QWidget()
        self.workspace.setLayout(hbox(left_w, ws_right, spacing=12, margins=(12, 8, 12, 8)))

        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self.overview)
        self.stack.addWidget(self.workspace)
        self.setLayout(vbox(self.header, self.stack, spacing=0))

    # entering ------------------------------------------------------------------
    def enter(self, session_id: int | None = None, **kw):
        sess = self.ctx.db.session(session_id) if session_id else self.ctx.db.open_session()
        if sess and sess["state"] == "open":
            self.sid = sess["id"]
            self.header.set_title(t("cal_title_batch", batch=sess["reagent_batch"]))
            self.stack.setCurrentWidget(self.workspace)
            self.build_rows()
            self.refresh_curve()
        else:
            self.sid = None
            self.header.set_title(t("calibration"))
            self.stack.setCurrentWidget(self.overview)
            self.fill_overview()

    def fill_overview(self) -> None:
        cal, problem = self.ctx.calibration_state()
        if cal:
            c_lod = 3 * cal["sd_blank"] / abs(cal["slope"])
            self.active.setText(t("cal_active_detail",
                                  eq=equation(cal["channel"], cal["slope"], cal["intercept"]),
                                  r2=fmt(cal["r2"], 4), lod=fmt(c_lod, 3),
                                  loq=fmt(c_lod * 10 / 3, 3), n=cal["n"],
                                  batch=cal["reagent_batch"],
                                  date=date_text(cal["created_at"])))
        else:
            self.active.setText(t("no_calibration"))
        self.active_state.setText(t(problem) if problem and cal else "")
        set_state(self.active_state, "fail" if problem else None)
        while self.past.count():
            item = self.past.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        rows = self.ctx.db.calibrations()
        if not rows:
            self.past.addWidget(label(t("cal_history_empty"), "muted"))
        for c in rows:
            text = t("cal_history_row", date=date_text(c["created_at"]), batch=c["reagent_batch"],
                     ch=c["channel"], r2=fmt(c["r2"], 4))
            if c["is_active"]:
                text += " · " + t("active")
            self.past.addWidget(label(text))
        self.past.addStretch(1)

    # workspace -----------------------------------------------------------------
    def build_rows(self) -> None:
        for b in self.row_buttons.values():
            b.setParent(None)
        self.row_buttons = {}
        while self.rows.count():
            self.rows.takeAt(0)
        for run in self.ctx.db.session_runs(self.sid):
            b = button("", "row", lambda r=run["id"]: self.on_row(r))
            b.setMinimumHeight(64)
            self.rows.addWidget(b)
            self.row_buttons[run["id"]] = b
        self.rows.addStretch(1)
        self.tick()

    def row_state(self, run: dict) -> tuple[str, object]:
        ph = self.win.timers.phase(run)
        if run["kind"] == "blank":
            k = self.win.calibration.blank_count(run["id"])
            if run["status"] == "captured":
                return t("blank_done", k=k), ph
            base = t("blank_progress", k=k, n=self.win.calibration.n_blanks)
            if ph.name == READY:
                return base + " · " + t("row_ready"), ph
            if ph.name == INCUBATING:
                return base + " · " + mmss(ph.remaining_s), ph
            return base + " · " + self.phase_text(ph), ph
        if run["status"] == "captured":
            caps = self.ctx.db.captures(run["id"])
            ch = "rgb"["RGB".index(self.channel)]
            v = sum(c[ch] for c in caps) / len(caps)
            text = f"{self.channel} {fmt(v, 1)}"
            if run["excluded_reason"]:
                text += " · " + t("excluded", reason=run["excluded_reason"])
            return text, ph
        return self.phase_text(ph), ph

    def phase_text(self, ph) -> str:
        return {IDENTITY: t("row_not_started"), PREREACTION: t("row_pre", time=mmss(ph.remaining_s)),
                AWAIT_SAMPLE: t("row_add"), INCUBATING: t("row_incubating", time=mmss(ph.remaining_s)),
                READY: t("row_ready")}.get(ph.name, "")

    def tick(self) -> None:
        if self.sid is None:
            return
        ready, idle, waiting = [], [], []
        for run in self.ctx.db.session_runs(self.sid):
            b = self.row_buttons.get(run["id"])
            if b is None:
                continue
            text, ph = self.row_state(run)
            b.setText(f"{run_title(run)}\n{text}")
            if run["status"] is not None:
                continue
            if ph.name == READY:
                ready.append(run)
            elif ph.name == IDENTITY:
                idle.append(run)
            else:
                waiting.append(run)
        if ready:
            self.hint.setText(t("hint_photo", label=run_title(ready[0])))
        elif idle:
            self.hint.setText(t("hint_start", label=run_title(idle[0])))
        elif waiting:
            self.hint.setText(t("hint_wait"))
        else:
            self.hint.setText(t("hint_all_done"))

    def refresh_curve(self) -> None:
        cal_svc = self.win.calibration
        pts = cal_svc.points(self.sid, self.channel)
        fit, problems = cal_svc.fit(self.sid, self.channel)
        self.chart.y_label = f"{self.channel} (count)"
        self.chart.set_data([(p["conc"], p["value"], bool(p["excluded"])) for p in pts],
                            (fit.slope, fit.intercept) if fit else None,
                            empty_text=t("chart_empty"))
        if fit:
            text = f"{equation(self.channel, fit.slope, fit.intercept)}   R² {fmt(fit.r2, 4)}"
            if fit.sd_blank > 0:
                text += f"   LoD {fmt(fit.lod, 3)}   LoQ {fmt(fit.loq, 3)} mM"
            self.stats.setText(text)
        else:
            self.stats.setText("")
        session_problem = cal_svc.session_problem(self.sid)
        msgs = [t(p) for p in problems]
        if session_problem:
            msgs.insert(0, t(session_problem))
        if self.channel != "R" and not msgs:
            msgs.append(t("channel_note"))
        self.problems.setText(" ".join(msgs) if msgs else t("cal_ready"))
        set_state(self.problems, "fail" if session_problem else ("warn" if problems else "ok"))
        self.activate_btn.setEnabled(not problems and not session_problem)

    def on_channel(self, ch: str) -> None:
        self.channel = ch
        self.refresh_curve()
        self.tick()

    def on_row(self, run_id: int) -> None:
        run = self.ctx.db.run(run_id)
        ph = self.win.timers.phase(run)
        opts = [("cancel", t("close"), None)]
        if run["status"] == "captured" and run["kind"] == "standard":
            if run["excluded_reason"]:
                opts.append(("include", t("include"), None))
            else:
                opts.append(("exclude", t("exclude") + "…", None))
            opts.append(("again", t("add_cuvette"), "primary"))
        elif run["status"] is None:
            if ph.name == READY:
                opts.append(("timer", t("open_timer"), None))
                opts.append(("photo", t("photo"), "primary"))
            else:
                opts.append(("timer", t("open_timer"), "primary"))
        choice = ask(self, run_title(run), self.row_state(run)[0], opts)
        if choice == "timer":
            self.win.go("prep", run_id=run_id, back="calibration")
        elif choice == "photo":
            self.win.go("photo", run_id=run_id, back="calibration")
        elif choice == "exclude":
            reason = ask_text(self, t("exclude_reason"), "")
            if reason and reason.strip():
                self.win.calibration.exclude(run_id, reason)
        elif choice == "include":
            self.win.calibration.include(run_id)
        elif choice == "again":
            self.win.calibration.add_standard(self.sid, run["std_conc_mM"])
            self.build_rows()
        self.refresh_curve()
        self.tick()

    def on_add_point(self) -> None:
        v = ask_number(self, t("add_point_prompt"))
        if v is None:
            return
        if v < 0:
            self.win.notify(t("conc_negative"), "fail")
            return
        self.win.calibration.add_standard(self.sid, v)
        self.build_rows()

    def on_abandon(self) -> None:
        if confirm(self, t("cal_abandon"), t("cal_abandon_text"), t("cal_abandon"), None):
            self.win.calibration.abandon(self.sid)
            self.enter()

    def on_activate(self) -> None:
        if not confirm(self, t("activate"), t("activate_text"), t("activate")):
            return
        try:
            self.win.calibration.activate(self.sid, self.channel)
        except ValueError as exc:
            self.win.notify(t(str(exc)), "fail")
            return
        self.win.go("home")
        self.win.notify(t("activated"), "ok")
