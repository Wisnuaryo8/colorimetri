"""Home: active calibration, the four main actions, and the incubation strip."""
from __future__ import annotations

from app.ui.qt import Qt, QtWidgets
from app.ui.text import date_text, fmt, mmss, t
from app.ui.widgets import Header, Screen, button, hbox, label, set_state, touch_scroll, vbox
from app.workflow.incubation import AWAIT_SAMPLE, INCUBATING, PREREACTION, READY


class HomeScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.header = Header(t("app_title"))
        self.cal_line = label("")
        self.warning = label("")
        self.warning.setObjectName("banner")
        self.measure = button(t("tile_measure"), "tile", self.on_measure)
        self.measure.setProperty("accent", True)
        tiles = [self.measure,
                 button(t("tile_calibration"), "tile", lambda: win.go("calibration")),
                 button(t("tile_history"), "tile", lambda: win.go("history")),
                 button(t("tile_device"), "tile", lambda: win.go("device"))]
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(12)
        for i, b in enumerate(tiles):
            b.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
            grid.addWidget(b, i // 2, i % 2)

        self.queue_row = QtWidgets.QHBoxLayout()
        self.queue_row.setSpacing(8)
        self.queue_row.setContentsMargins(0, 2, 0, 2)
        holder = QtWidgets.QWidget()
        holder.setLayout(self.queue_row)
        self.queue_area = QtWidgets.QScrollArea()
        self.queue_area.setWidget(holder)
        self.queue_area.setWidgetResizable(True)
        self.queue_area.setFixedHeight(68)
        self.queue_area.setFrameShape(QtWidgets.QFrame.NoFrame)
        # Swipe to scroll (touch_scroll); a scroll bar would eat the chips' height.
        self.queue_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.queue_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        touch_scroll(self.queue_area)
        self.queue_label = label(t("incubation") + ":", "section", wrap=False)
        self.queue_empty = label(t("incubation_none"), "muted", wrap=False)
        self.queue_buttons: list = []

        queue = hbox(self.queue_label, self.queue_empty, self.queue_area, spacing=10)
        queue.setStretch(1, 1)   # only one of these two is visible at a time
        queue.setStretch(2, 1)
        body = vbox(self.cal_line, self.warning, grid, queue,
                    spacing=10, margins=(16, 10, 16, 10))
        body.setStretch(2, 1)
        self.setLayout(vbox(self.header, body, spacing=0))

    def enter(self, **kw):
        self.refresh()

    def refresh(self) -> None:
        ctx = self.ctx
        cal, problem = ctx.calibration_state()
        if cal and not problem:
            self.cal_line.setText(t("cal_active_line", batch=cal["reagent_batch"],
                                    date=date_text(cal["created_at"], with_time=False),
                                    r2=fmt(cal["r2"], 4)))
            set_state(self.cal_line, None)
        else:
            self.cal_line.setText(t(problem))
            set_state(self.cal_line, "fail")
        ok, _ = self.win.measurement.can_measure()
        self.measure.setEnabled(ok)
        notes = []
        if ctx.clock_suspicious():
            notes.append(t("warn_clock"))
        if cal and not problem and ctx.calibration_age_days(cal) > ctx.limits.max_cal_age_days:
            notes.append(t("warn_cal_old", days=int(ctx.calibration_age_days(cal))))
        if ctx.free_gb() < float(ctx.cfg["storage"].get("min_free_gb", 1)):
            notes.append(t("warn_disk", gb=fmt(ctx.free_gb(), 1)))
        if ctx.rig.camera_error:
            notes.append(t("warn_camera", msg=ctx.rig.camera_error))
        self.warning.setText("\n".join(notes))
        self.warning.setVisible(bool(notes))
        self.refresh_queue()
        self.tick()

    def refresh_queue(self) -> None:
        while self.queue_row.count():          # chips and the trailing stretch
            item = self.queue_row.takeAt(0)
            if item.widget() is not None:
                item.widget().setParent(None)
        self.queue_buttons = []
        items = self.win.measurement.queue()
        for run, _ in items:
            b = button("", "chip", lambda r=run["id"]: self.open_run(r))
            b.run_id = run["id"]
            self.queue_row.addWidget(b)
            self.queue_buttons.append(b)
        self.queue_row.addStretch(1)
        self.queue_empty.setVisible(not items)
        self.queue_area.setVisible(bool(items))

    def tick(self) -> None:
        self.header.set_right(date_text(None))
        for b in self.queue_buttons:
            run = self.ctx.db.run(b.run_id)
            if run is None or run["status"] is not None:
                continue
            ph = self.win.timers.phase(run)
            if ph.name == READY:
                text = t("queue_ready", code=run["label"])
            elif ph.name == INCUBATING:
                text = t("queue_left", code=run["label"], time=mmss(ph.remaining_s))
            elif ph.name == PREREACTION:
                text = t("queue_pre", code=run["label"], time=mmss(ph.remaining_s))
            elif ph.name == AWAIT_SAMPLE:
                text = t("queue_add", code=run["label"])
            else:
                text = run["label"]
            b.setText(text)

    def open_run(self, run_id: int) -> None:
        run = self.ctx.db.run(run_id)
        if self.win.timers.phase(run).name == READY:
            self.win.go("photo", run_id=run_id, back="home")
        else:
            self.win.go("prep", run_id=run_id, back="home")

    def on_measure(self) -> None:
        self.win.go("identity")
