"""History list, export to USB, and the per-result detail view."""
from __future__ import annotations

from pathlib import Path

from app.core import roi as roi_mod
from app.storage import export, png
from app.ui.chart import Histogram
from app.ui.qt import Qt, QtGui, QtWidgets
from app.ui.screens.calibration import equation
from app.ui.screens.photo import PreviewView
from app.ui.text import conc_text, date_text, fmt, t, tr_or
from app.ui.widgets import (
    ChoiceRow,
    Header,
    Screen,
    ask,
    button,
    hbox,
    info,
    label,
    set_state,
    touch_scroll,
    vbox,
)
from app.ui.worker import Task

ATTENTION = ("below_loq", "below_lod", "above_range", "qc_hold")
STATUS_SHORT = {"ok": "st_ok", "below_loq": "st_below_loq", "below_lod": "st_below_lod",
                "above_range": "st_above", "qc_hold": "st_hold"}


def result_short(ctx, run: dict) -> str:
    s = run["status"]
    if s == "qc_hold":
        return t("held")
    if s in ("below_lod", "above_range"):
        return t(STATUS_SHORT[s])
    if run["sample_mM"] is None:
        return "–"
    return f"{conc_text(ctx, run['sample_mM'])} ± {conc_text(ctx, run['u_mM'], with_unit=False)}"


class HistoryScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.task = None
        self.header = Header(t("history"), back=t("home"), on_back=lambda: win.go("home"))
        self.period = ChoiceRow([(1, t("today")), (7, t("days7")), (None, t("all_dates"))], 7)
        self.period.changed.connect(lambda _: self.refresh())
        self.status = ChoiceRow([("all", t("all_status")), ("attention", t("attention"))], "all")
        self.status.changed.connect(lambda _: self.refresh())
        self.export_btn = button(t("export_usb"), None, self.on_export)
        self.state = label("", "muted")
        self.state.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.rows = QtWidgets.QVBoxLayout()
        self.rows.setSpacing(6)
        holder = QtWidgets.QWidget()
        holder.setLayout(self.rows)
        area = QtWidgets.QScrollArea()
        area.setWidget(holder)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        touch_scroll(area)
        body = vbox(hbox(self.period, self.status, None, spacing=12),
                    hbox(self.state, self.export_btn, spacing=12), area,
                    spacing=6, margins=(14, 8, 14, 8))
        self.setLayout(vbox(self.header, body, spacing=0))
        self.runs: list[dict] = []

    def enter(self, **kw):
        self.refresh()

    def refresh(self) -> None:
        statuses = ATTENTION if self.status.value() == "attention" else None
        self.runs = self.ctx.db.sample_history(days=self.period.value(), statuses=statuses)
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
        for run in self.runs:
            text = (f"{date_text(run['captured_at'])}   {run['label']}   "
                    f"{result_short(self.ctx, run)}\n{t(STATUS_SHORT.get(run['status'], 'st_ok'))}"
                    f"   ·   {t('dilution')} {fmt(run['dilution'], 0)}×   ·   "
                    f"{run['operator'] or t('no_operator')}")
            b = button(text, "row", lambda r=run["id"]: self.win.go("detail", run_id=r,
                                                                   back="history"))
            b.setMinimumHeight(68)
            self.rows.addWidget(b)
        self.rows.addStretch(1)
        self.state.setText(t("history_empty") if not self.runs else
                           t("history_count", n=len(self.runs)))
        self.export_btn.setEnabled(bool(self.runs))

    def targets(self) -> list[Path]:
        roots = self.ctx.cfg["storage"].get("usb_roots", ["/media"])
        if self.ctx.rig.simulated:
            Path(roots[0]).mkdir(parents=True, exist_ok=True)
            return [Path(roots[0])]
        return export.find_targets(roots)

    def on_export(self) -> None:
        targets = self.targets()
        if not targets:
            info(self, t("export_usb"), t("usb_none"))
            return
        target = targets[0]
        if len(targets) > 1:
            choice = ask(self, t("export_usb"), t("usb_pick"),
                         [("cancel", t("cancel"), None)] +
                         [(str(i), p.name, None) for i, p in enumerate(targets[:3])])
            if choice in (None, "cancel"):
                return
            target = targets[int(choice)]
        self.state.setText(t("exporting", n=len(self.runs)))
        set_state(self.state, None)
        self.export_btn.setEnabled(False)
        self.task = Task(export.export, self.ctx.db, self.ctx.data_dir, target, self.runs,
                         with_progress=False)
        self.task.done.connect(lambda folder: self.export_done(folder))
        self.task.failed.connect(lambda _k, msg: self.export_failed(msg))
        self.task.start()

    def export_done(self, folder) -> None:
        self.export_btn.setEnabled(True)
        folder = Path(folder)
        self.state.setText(t("export_done", folder=f"{folder.parent.name}/{folder.name}"))
        set_state(self.state, "ok")

    def export_failed(self, msg: str) -> None:
        self.export_btn.setEnabled(True)
        self.state.setText(t("export_failed", msg=msg))
        set_state(self.state, "fail")


class DetailScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.back = "history"
        self.back_kw: dict = {}
        self.run = None
        self.caps: list[dict] = []
        self.task = None
        self.header = Header("", back=t("back"), on_back=lambda: win.go(self.back, **self.back_kw))
        self.view = PreviewView()
        self.view.setMinimumSize(360, 270)
        self.crop = QtWidgets.QLabel()
        self.crop.setFixedSize(90, 130)
        self.crop.setAlignment(Qt.AlignCenter)
        self.crop.setAccessibleName(t("roi_crop"))
        self.photos = ChoiceRow([(i, str(i + 1)) for i in range(3)], 0)
        self.photos.changed.connect(self.show_photo)
        self.hist = Histogram()
        self.values = label("")
        self.values.setTextFormat(Qt.RichText)
        self.calib = label("", "muted")
        self.qc = label("")
        right = QtWidgets.QWidget()
        right.setLayout(vbox(hbox(self.crop, vbox(label(t("roi_hist"), "section"), self.hist),
                                  spacing=8),
                             self.values, self.calib, self.qc, None, spacing=8))
        area = QtWidgets.QScrollArea()
        area.setWidget(right)
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        touch_scroll(area)
        left = vbox(self.view, hbox(label(t("photo"), wrap=False), self.photos, None), spacing=6)
        self.setLayout(vbox(self.header, hbox(left, area, spacing=10, margins=(10, 8, 10, 8)),
                            spacing=0))

    def enter(self, run_id: int, back: str = "history", **kw):
        self.back = back
        self.back_kw = {"run_id": run_id} if back == "result" else {}
        self.run = self.ctx.db.run(run_id)
        self.caps = self.ctx.db.captures(run_id)
        prof = self.ctx.db.profile(self.run["profile_id"]) if self.run["profile_id"] else None
        self.params = prof["params"] if prof else self.ctx.profile()["params"]
        self.header.set_title(t("detail_title", code=self.run["label"]))
        for i, b in self.photos.buttons.items():
            b.setVisible(i < len(self.caps))
        self.fill_text()
        if self.caps:
            self.photos.set_value(0)
            self.show_photo(0)
        else:
            self.view.set_message(t("no_photos"))

    def fill_text(self) -> None:
        rows = "".join(
            f"<tr><td>{c['seq']}</td><td>{fmt(c['r'], 2)}</td><td>{fmt(c['g'], 2)}</td>"
            f"<td>{fmt(c['b'], 2)}</td><td>{fmt(c['sd_r'] or 0, 2)}</td>"
            f"<td>{fmt(c['ref_r'] or 0, 2)}</td></tr>" for c in self.caps)
        head = "".join(f"<th align='left'>{h}</th>" for h in
                       ("#", "R", "G", "B", t("col_sd_r"), t("col_ref_r")))
        self.values.setText(f"<table cellspacing='6'><tr>{head}</tr>{rows}</table>")
        cal = self.ctx.db.calibration(self.run["calibration_id"]) if self.run["calibration_id"] else None
        if cal:
            self.calib.setText(t("detail_cal", eq=equation(cal["channel"], cal["slope"],
                                                          cal["intercept"]),
                                 batch=cal["reagent_batch"], date=date_text(cal["created_at"])))
        checks = self.run["qc"].get("checks", [])
        lines = []
        for c in checks:
            if c["state"] == "skip":
                continue
            word = {"pass": t("pass"), "warn": t("warn"), "fail": t("fail")}[c["state"]]
            lines.append(f"{tr_or(c['key'] + '_name', c['key'])}: {word}")
        self.qc.setText("\n".join(lines))
        set_state(self.qc, None)

    def show_photo(self, idx) -> None:
        if idx is None or idx >= len(self.caps):
            return
        path = self.ctx.data_dir / self.caps[idx]["image_path"]
        if not path.exists():
            self.view.set_message(t("photo_missing", path=str(path)))
            return
        img = QtGui.QImage(str(path))
        self.view.set_frame(img, (img.width(), img.height()))
        self.view.set_rois([(tuple(self.params["roi_sample"]), t("roi_sample"), True),
                            (tuple(self.params["roi_reference"]), t("roi_reference"), False)])
        x, y, w, h = self.params["roi_sample"]
        self.crop.setPixmap(QtGui.QPixmap.fromImage(img.copy(x, y, w, h)).scaled(
            self.crop.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.task = Task(lambda p: roi_mod.histogram(png.read(p), tuple(self.params["roi_sample"])),
                         path, with_progress=False)
        self.task.done.connect(self.hist.set_hist)
        self.task.start()
