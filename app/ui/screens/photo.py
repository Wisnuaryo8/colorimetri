"""Step 3 of 4: lamp warm-up, cuvette check, and the photos."""
from __future__ import annotations

import numpy as np

from app.core import qc
from app.hardware.base import LightError
from app.ui.qt import Qt, QtCore, QtGui, QtWidgets
from app.ui.text import fmt, run_title, t, tr_or
from app.ui.widgets import Header, Screen, button, card, hbox, label, set_state, vbox
from app.ui.worker import PreviewLoop, Task
from app.workflow.incubation import READY


class PreviewView(QtWidgets.QWidget):
    """Camera frame with the sample and reference ROIs drawn on top."""

    def __init__(self):
        super().__init__()
        self.image: QtGui.QImage | None = None
        self.main_size = (2312, 1736)
        self.rois: list[tuple[tuple, str, bool]] = []   # roi, label, highlighted
        self.message = ""
        self.setMinimumSize(320, 240)
        self.setAccessibleName("camera preview")

    def set_frame(self, image, main_size) -> None:
        self.image, self.main_size = image, main_size
        self.message = ""
        self.update()

    def set_rois(self, rois) -> None:
        self.rois = rois
        self.update()

    def set_message(self, text: str) -> None:
        self.image, self.message = None, text
        self.update()

    def target_rect(self) -> QtCore.QRectF:
        w, h = self.width(), self.height()
        mw, mh = self.main_size
        scale = min(w / mw, h / mh)
        return QtCore.QRectF((w - mw * scale) / 2, (h - mh * scale) / 2, mw * scale, mh * scale)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("#202124"))
        if self.image is None:
            p.setPen(QtGui.QColor("white"))
            p.drawText(self.rect().adjusted(16, 16, -16, -16), Qt.AlignCenter | Qt.TextWordWrap,
                       self.message)
            return
        r = self.target_rect()
        p.drawImage(r, self.image)
        scale = r.width() / self.main_size[0]
        font = p.font()
        font.setPixelSize(15)
        font.setBold(True)
        p.setFont(font)
        for (x, y, w, h), name, hot in self.rois:
            rect = QtCore.QRectF(r.x() + x * scale, r.y() + y * scale, w * scale, h * scale)
            p.setPen(QtGui.QPen(QtGui.QColor("#FFD84D" if hot else "white"), 3 if hot else 2))
            p.setBrush(Qt.NoBrush)
            p.drawRect(rect)
            metrics = QtGui.QFontMetrics(font)
            tag_w = metrics.horizontalAdvance(name) + 10
            tag_x = min(max(rect.x(), r.x()), r.right() - tag_w)
            tag_y = rect.y() - 22 if rect.y() - 22 >= r.y() else rect.bottom() + 2
            tag = QtCore.QRectF(tag_x, tag_y, tag_w, 20)
            p.fillRect(tag, QtGui.QColor(0, 0, 0, 170))
            p.setPen(QtGui.QColor("white"))
            p.drawText(tag.adjusted(5, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter, name)


class CheckRow(QtWidgets.QWidget):
    def __init__(self, name: str):
        super().__init__()
        self.name = label(name, wrap=False)
        self.state = label("", wrap=False)
        self.state.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.setLayout(hbox(self.name, None, self.state, spacing=6))

    def set(self, text: str, state: str | None) -> None:
        self.state.setText(text)
        set_state(self.state, state)


class PhotoScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.run_id = None
        self.back = "home"
        self.loop: PreviewLoop | None = None
        self.task: Task | None = None
        self.samples: list[tuple[float, float]] = []
        self.stab_started = 0.0
        self.last_stats = None
        self.light_error = None
        self.camera_error = None
        self.after_capture = None   # message shown after a standard/blank capture

        self.header = Header("", back=t("back"), on_back=self.go_back)
        self.preview = PreviewView()
        self.row_cuvette = CheckRow(t("chk_cuvette"))
        self.row_lamp = CheckRow(t("chk_lamp"))
        self.row_locked = CheckRow(t("chk_locked"))
        self.note = label("", "muted")
        self.message = label("")
        self.shoot = button("", "primary", self.on_capture)
        self.shoot.setMinimumHeight(72)
        self.retry = button(t("try_again"), None, self.on_retry)
        self.next_btn = button("", None, self.on_next_run)
        side = card()
        side.setFixedWidth(300)
        side.setLayout(vbox(self.row_cuvette, self.row_lamp, self.row_locked, self.note,
                            self.message, None, self.retry, self.next_btn, self.shoot,
                            spacing=8, margins=(12, 10, 12, 12)))
        body = hbox(self.preview, side, spacing=10, margins=(10, 10, 10, 10))
        self.setLayout(vbox(self.header, body, spacing=0))

    # lifecycle -----------------------------------------------------------------
    def go_back(self) -> None:
        if self.task is not None and self.task.isRunning():
            return
        self.win.go(self.back)

    def enter(self, run_id: int, back: str = "home", **kw):
        self.back = back
        self.header.back.setText("‹ " + (t("calibration") if back == "calibration" else t("back")))
        self.light_error = self.camera_error = None
        self.samples = []
        self.stab_started = self.ctx.clock.mono()
        try:
            self.ctx.rig.light_on()
        except LightError as exc:
            self.light_error = str(exc)
        self.load_run(run_id)
        self.start_loop()

    def load_run(self, run_id: int) -> None:
        self.run_id = run_id
        self.after_capture = None
        run = self.ctx.db.run(run_id)
        self.ctx.rig.place_cuvette(run)
        self.params = self.ctx.profile()["params"]
        self.header.set_title(f"{run_title(run)} · {t('photo')}")
        self.header.set_right(t("step", n=3) if run["kind"] == "sample" else "")
        self.preview.set_rois([(tuple(self.params["roi_sample"]), t("roi_sample"), True),
                               (tuple(self.params["roi_reference"]), t("roi_reference"), False)])
        self.message.clear()
        self.refresh()

    def start_loop(self) -> None:
        self.stop_loop()
        if self.ctx.rig.camera_error:
            self.on_camera_lost(self.ctx.rig.camera_error)
            return
        self.loop = PreviewLoop(self.ctx, self.params)
        self.loop.frame.connect(self.on_frame)
        self.loop.camera_lost.connect(self.on_camera_lost)
        self.loop.start()

    def stop_loop(self) -> None:
        if self.loop is not None:
            self.loop.stop()
            self.loop = None

    def leave(self) -> None:
        self.stop_loop()
        try:
            self.ctx.rig.light_off()
        except LightError:
            pass

    # live checks ---------------------------------------------------------------
    def on_frame(self, image, stats) -> None:
        self.preview.set_frame(image, stats["size"])
        self.last_stats = stats
        if "reference" in stats:
            self.samples.append((stats["t"], float(stats["reference"]["mean"][0])))
            self.samples = self.samples[-400:]
        self.refresh()

    def on_camera_lost(self, msg: str) -> None:
        self.camera_error = msg
        self.preview.set_message(t("camera_lost"))
        self.refresh()

    def checks(self) -> dict:
        st = self.last_stats or {}
        out = {}
        if self.camera_error or st.get("roi_error"):
            return {"blocked": t("camera_lost") if self.camera_error else t("roi_bad")}
        empty = self.params.get("empty_rgb")
        if "sample" not in st:
            out["cuvette"] = (t("waiting"), None, False)
        elif empty is None:
            out["cuvette"] = (t("not_set_up"), "warn", True)
        else:
            dist = float(np.linalg.norm(np.asarray(st["sample"]["mean"]) - np.asarray(empty)))
            ok = dist >= self.ctx.limits.min_presence
            out["cuvette"] = (t("yes") if ok else t("not_yet"), "ok" if ok else "fail", ok)
        if self.light_error:
            out["lamp"] = (t("lamp_service_down"), "fail", False)
        else:
            on_since = self.ctx.rig.light_on_since or self.ctx.clock.mono()
            state, sd = qc.lamp_state(self.samples, on_since, self.ctx.clock.mono(),
                                      self.ctx.stability)
            if state == "stable":
                out["lamp"] = (t("stable"), "ok", True)
            elif self.ctx.clock.mono() - self.stab_started > self.ctx.stability.timeout_s:
                out["lamp"] = (t("unstable"), "fail", False)
                out["timeout"] = True
            elif state == "warming":
                left = max(0, self.ctx.stability.min_on_s - (self.ctx.clock.mono() - on_since))
                out["lamp"] = (t("warming", s=int(left)), None, False)
            else:
                out["lamp"] = (t("settling", sd=fmt(sd or 0, 2)), None, False)
        meta_ok = st.get("meta_ok")
        out["locked"] = ((t("yes"), "ok", True) if meta_ok else
                         ((t("waiting"), None, False) if meta_ok is None else
                          (t("no"), "fail", False)))
        return out

    def refresh(self) -> None:
        if self.run_id is None:
            return
        run = self.ctx.db.run(self.run_id)
        busy = self.task is not None and self.task.isRunning()
        c = self.checks()
        self.retry.setVisible(False)
        self.next_btn.setVisible(False)
        if "blocked" in c:
            for row in (self.row_cuvette, self.row_lamp, self.row_locked):
                row.set("", None)
            self.note.setText(c["blocked"])
            self.retry.setVisible(True)
            self.shoot.setEnabled(False)
            self.update_shoot_text(run)
            return
        self.row_cuvette.set(c["cuvette"][0], c["cuvette"][1])
        self.row_lamp.set(c["lamp"][0], c["lamp"][1])
        self.row_locked.set(c["locked"][0], c["locked"][1])
        notes = []
        if c.get("timeout") and run["status"] is None:
            notes.append(t("lamp_timeout", s=int(self.ctx.stability.timeout_s)))
            self.retry.setVisible(True)
        if c["locked"][1] == "fail":
            notes.append(t("settings_mismatch"))
        if c["cuvette"][1] == "warn":
            notes.append(t("presence_not_set"))
        if run["kind"] == "blank":
            notes.append(t("blank_reinsert"))
        self.note.setText("\n".join(notes))
        if self.after_capture:
            nxt = self.next_ready_standard()
            if nxt:
                self.next_btn.setText(t("next_standard", label=run_title(self.ctx.db.run(nxt))))
                self.next_btn.setVisible(True)
        ready = all(c[k][2] for k in ("cuvette", "lamp", "locked"))
        self.shoot.setEnabled(ready and not busy and run["status"] is None)
        self.update_shoot_text(run)

    def update_shoot_text(self, run) -> None:
        if run["status"] is not None and run["kind"] != "sample":
            self.shoot.setText(t("back_to_cal"))
            self.shoot.setEnabled(True)
            return
        n = int(self.ctx.assay["photos"])
        if run["kind"] == "blank":
            k = self.win.calibration.blank_count(run["id"]) + 1
            self.shoot.setText(t("take_replicate", k=k, n=self.win.calibration.n_blanks))
        else:
            self.shoot.setText(t("take_photos", n=n))

    def tick(self) -> None:
        if self.loop is None and self.run_id is not None:
            self.refresh()

    # actions -------------------------------------------------------------------
    def on_retry(self) -> None:
        self.stab_started = self.ctx.clock.mono()
        self.samples = []
        if self.camera_error:
            self.camera_error = None
            self.ctx.rig.start()
            self.start_loop()
        if self.light_error:
            self.light_error = None
            try:
                self.ctx.rig.light_on()
            except LightError as exc:
                self.light_error = str(exc)
        self.refresh()

    def on_capture(self) -> None:
        run = self.ctx.db.run(self.run_id)
        if run["status"] is not None and run["kind"] != "sample":
            self.win.go("calibration")
            return
        service = self.win.measurement if run["kind"] == "sample" else self.win.calibration
        if self.loop:
            self.loop.paused = True
        self.message.setText(t("capturing", i=0, n=int(self.ctx.assay["photos"])))
        set_state(self.message, None)
        self.task = Task(service.capture, self.run_id)
        self.task.progress.connect(lambda i, n: self.message.setText(t("capturing", i=i, n=n)))
        self.task.done.connect(self.on_captured)
        self.task.failed.connect(self.on_capture_failed)
        self.task.finished.connect(self.on_task_finished)
        self.refresh()
        self.task.start()

    def on_task_finished(self) -> None:
        if self.loop:
            self.loop.paused = False
        # The preview was paused during capture, so the stability window starts again.
        self.stab_started = self.ctx.clock.mono()
        self.refresh()

    def on_captured(self, res: dict) -> None:
        run = self.ctx.db.run(self.run_id)
        if not res["ok"]:
            key = res["reason"]
            self.message.setText(f"{t('qc_failed')}: {tr_or(key + '_msg', key)}")
            set_state(self.message, "fail")
            return
        if run["kind"] == "sample":
            self.win.go("result", run_id=self.run_id)
            return
        if run["kind"] == "blank" and not res["done"]:
            self.message.setText(t("replicate_saved", k=res["replicate"],
                                   n=self.win.calibration.n_blanks))
        else:
            caps = self.ctx.db.captures(self.run_id)
            r = sum(c["r"] for c in caps) / len(caps)
            self.message.setText(t("standard_saved", r=fmt(r, 1)))
            self.after_capture = True
        set_state(self.message, "ok")
        self.refresh()

    def on_capture_failed(self, kind: str, msg: str) -> None:
        if kind == "camera":
            self.on_camera_lost(msg)
            self.message.setText(t("camera_lost"))
        else:
            self.message.setText(tr_or(msg, t("error_generic", msg=msg)))
        set_state(self.message, "fail")

    def next_ready_standard(self) -> int | None:
        run = self.ctx.db.run(self.run_id)
        if not run["session_id"]:
            return None
        for r in self.ctx.db.session_runs(run["session_id"]):
            if r["id"] != self.run_id and r["status"] is None and \
                    self.win.timers.phase(r).name == READY:
                return r["id"]
        return None

    def on_next_run(self) -> None:
        nxt = self.next_ready_standard()
        if nxt:
            self.load_run(nxt)
            if self.loop:
                self.loop.params = self.params
