"""Device: status, lamp and ROI, first-time setup, drift test, display, system."""
from __future__ import annotations

import os
import subprocess
import sys

from app.core import roi as roi_mod
from app.hardware.base import LightError
from app.hardware.sim import FAILURES
from app.ui import qt
from app.ui.chart import CHANNEL_COLOURS, XYChart
from app.ui.qt import Qt, QtWidgets
from app.ui.screens.photo import PreviewView
from app.ui.text import date_text, fmt, t
from app.ui.widgets import (
    ChoiceRow,
    Header,
    Screen,
    ask_number,
    ask_pin,
    ask_text,
    button,
    card,
    confirm,
    hbox,
    info,
    label,
    set_state,
    vbox,
)
from app.ui.worker import PreviewLoop, Task
from app.workflow import setup

ROI_STEP = 10

TABS = ("status", "lamp", "setup", "drift", "display", "system", "sim")


class DeviceScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.loop = None
        self.task = None
        self.unlocked = False
        self.header = Header(t("device"), back=t("home"), on_back=lambda: win.go("home"))
        self.pages = QtWidgets.QStackedWidget()
        tab_col = QtWidgets.QVBoxLayout()
        tab_col.setSpacing(4)
        self.tab_buttons = {}
        group = QtWidgets.QButtonGroup(self)
        names = [n for n in TABS if n != "sim" or self.ctx.rig.simulated]
        builders = {"status": self.page_status, "lamp": self.page_lamp, "setup": self.page_setup,
                    "drift": self.page_drift, "display": self.page_display,
                    "system": self.page_system, "sim": self.page_sim}
        self.page_index = {}
        for name in names:
            b = button(t("tab_" + name), "tab", lambda n=name: self.show_page(n))
            b.setCheckable(True)
            group.addButton(b)
            tab_col.addWidget(b)
            self.tab_buttons[name] = b
            self.page_index[name] = self.pages.addWidget(builders[name]())
        tab_col.addStretch(1)
        tabs_w = QtWidgets.QWidget()
        tabs_w.setLayout(tab_col)
        tabs_w.setFixedWidth(158)
        self.setLayout(vbox(self.header, hbox(tabs_w, self.pages, spacing=12,
                                              margins=(10, 8, 12, 8)), spacing=0))
        self.current_page = None

    # navigation ----------------------------------------------------------------
    def enter(self, **kw):
        self.unlocked = False
        self.show_page("status")

    def leave(self) -> None:
        self.stop_camera()

    def show_page(self, name: str) -> None:
        if name in ("setup",) and not self.unlocked:
            if not ask_pin(self, self.ctx):
                if self.current_page:
                    self.tab_buttons[self.current_page].setChecked(True)
                return
            self.unlocked = True
        self.stop_camera()
        self.current_page = name
        self.tab_buttons[name].setChecked(True)
        self.pages.setCurrentIndex(self.page_index[name])
        getattr(self, "show_" + name, lambda: None)()

    def start_camera(self, view: PreviewView, light: bool = True) -> None:
        self.stop_camera()
        if light:
            try:
                self.ctx.rig.light_on()
            except LightError as exc:
                self.win.notify(t("lamp_service_down") + f" ({exc})", "fail")
        if self.ctx.rig.camera_error:
            view.set_message(t("camera_lost"))
            return
        params = self.draft if self.current_page == "setup" else self.roi_params
        self.loop = PreviewLoop(self.ctx, params)
        self.loop.frame.connect(lambda img, st: view.set_frame(img, st["size"]))
        self.loop.camera_lost.connect(lambda _m: view.set_message(t("camera_lost")))
        self.loop.start()

    def stop_camera(self) -> None:
        if self.loop is not None:
            self.loop.stop()
            self.loop = None
        try:
            self.ctx.rig.light_off()
        except LightError:
            pass

    # status --------------------------------------------------------------------
    def page_status(self):
        self.status_text = label("")
        self.status_text.setTextFormat(Qt.RichText)
        w = card()
        w.setLayout(vbox(self.status_text, None, hbox(None, button(t("refresh"), None,
                                                                    self.show_status)),
                         margins=(14, 10, 14, 10)))
        return w

    def show_status(self) -> None:
        ctx = self.ctx
        cam = ctx.rig.camera.info()
        try:
            light = ctx.rig.light.status()
            light_txt = t("light_status", on=t("on") if light.get("on") else t("off"),
                          pin=light.get("pin", "?"))
        except LightError as exc:
            light_txt = f"<span style='color:#A3201B'>{t('lamp_service_down')}</span> ({exc})"
        prof = ctx.profile()
        cal, problem = ctx.calibration_state()
        cam_txt = (cam.get("model", "?") if cam.get("connected") and not ctx.rig.camera_error
                   else f"<span style='color:#A3201B'>{t('camera_lost')}</span> "
                        f"{ctx.rig.camera_error or ''}")
        if cam.get("unknown_tuning"):
            cam_txt += "<br>" + t("tuning_unknown", keys=", ".join(cam["unknown_tuning"]))
        rows = [(t("st_camera"), cam_txt), (t("st_light"), light_txt),
                (t("st_profile"), f"#{prof['id']} · {prof['params_sha256'][:12]} · "
                                  f"{date_text(prof['created_at'])}"),
                (t("st_calibration"), t(problem) if problem else t("cal_valid")),
                (t("st_storage"), t("free_gb", gb=fmt(ctx.free_gb(), 1))),
                (t("st_version"), f"{ctx.version} · {qt.BINDING}"),
                (t("st_mode"), t("mode_sim") if ctx.rig.simulated else t("mode_device"))]
        self.status_text.setText("<table cellspacing='6'>" + "".join(
            f"<tr><td><b>{a}</b></td><td>{b}</td></tr>" for a, b in rows) + "</table>")

    # lamp and ROI ----------------------------------------------------------------
    def page_lamp(self):
        self.roi_view = PreviewView()
        self.roi_view.setMinimumSize(280, 210)
        self.roi_which = ChoiceRow([("roi_sample", t("roi_sample")),
                                    ("roi_reference", t("roi_reference"))], "roi_sample")
        self.roi_which.changed.connect(lambda _: self.draw_rois())
        pad = QtWidgets.QGridLayout()
        pad.setSpacing(6)
        keys = [("←", (-1, 0, 0, 0), "roi_left"), ("↑", (0, -1, 0, 0), "roi_up"),
                ("↓", (0, 1, 0, 0), "roi_down"), ("→", (1, 0, 0, 0), "roi_right"),
                ("↔ −", (0, 0, -1, 0), "roi_narrower"), ("↔ +", (0, 0, 1, 0), "roi_wider"),
                ("↕ −", (0, 0, 0, -1), "roi_shorter"), ("↕ +", (0, 0, 0, 1), "roi_taller")]
        for i, (text, d, name) in enumerate(keys):
            b = button(text, "key", lambda d=d: self.nudge(*d))
            b.setAccessibleName(t(name))
            b.setToolTip(t(name))
            pad.addWidget(b, i // 4, i % 4)
        self.roi_info = label("", "muted")
        self.roi_save = button(t("roi_save"), "primary", self.save_roi)
        self.roi_edit = button(t("roi_edit") + "…", None, self.unlock_roi)
        self.lamp_toggle = button(t("lamp_on"), None, self.toggle_lamp)
        self.roi_tools = QtWidgets.QWidget()
        self.roi_tools.setLayout(vbox(self.roi_which, pad, self.roi_info,
                                      self.roi_save, spacing=6))
        self.roi_tools.setVisible(False)
        side = vbox(self.lamp_toggle, self.roi_edit, self.roi_tools, None, spacing=6)
        side_w = QtWidgets.QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(290)
        w = QtWidgets.QWidget()
        w.setLayout(hbox(self.roi_view, side_w, spacing=10))
        return w

    def show_lamp(self) -> None:
        self.roi_params = dict(self.ctx.profile()["params"])
        # hide before show, so the page never needs both at once
        (self.roi_edit if self.unlocked else self.roi_tools).setVisible(False)
        (self.roi_tools if self.unlocked else self.roi_edit).setVisible(True)
        self.lamp_toggle.setText(t("lamp_on"))
        self.roi_view.set_message(t("preview_off"))
        self.draw_rois()

    def toggle_lamp(self) -> None:
        if self.loop is not None:
            self.stop_camera()
            self.roi_view.set_message(t("preview_off"))
            self.lamp_toggle.setText(t("lamp_on"))
        else:
            self.start_camera(self.roi_view, True)
            self.lamp_toggle.setText(t("lamp_off"))

    def unlock_roi(self) -> None:
        if ask_pin(self, self.ctx):
            self.unlocked = True
            self.show_lamp()

    def draw_rois(self) -> None:
        which = self.roi_which.value()
        p = self.roi_params
        self.roi_view.main_size = tuple(p["main_size"])
        self.roi_view.set_rois([(tuple(p["roi_sample"]), t("roi_sample"), which == "roi_sample"),
                                (tuple(p["roi_reference"]), t("roi_reference"),
                                 which == "roi_reference")])
        x, y, w, h = p[which]
        self.roi_info.setText(t("roi_info", x=x, y=y, w=w, h=h))

    def nudge(self, dx, dy, dw, dh) -> None:
        which = self.roi_which.value()
        x, y, w, h = self.roi_params[which]
        W, H = self.roi_params["main_size"]
        w = max(20, min(W, w + dw * ROI_STEP))
        h = max(20, min(H, h + dh * ROI_STEP))
        x = max(0, min(W - w, x + dx * ROI_STEP))
        y = max(0, min(H - h, y + dy * ROI_STEP))
        self.roi_params[which] = [x, y, w, h]
        if self.loop:
            self.loop.params = self.roi_params
        self.draw_rois()

    def save_roi(self) -> None:
        if self.roi_params == self.ctx.profile()["params"]:
            self.win.notify(t("no_change"), "info")
            return
        if confirm(self, t("roi_save"), t("profile_change_text"), t("save"), "primary"):
            self.ctx.save_profile(self.roi_params, "ROI")
            self.win.notify(t("profile_saved"), "warn")

    # first-time setup ------------------------------------------------------------
    def page_setup(self):
        self.setup_view = PreviewView()
        self.setup_view.setFixedSize(232, 174)
        self.s_expo = label("", "muted")
        self.s_focus = label("", "muted")
        self.s_empty = label("", "muted")
        self.s_bright = label("", "muted")
        self.s_status = label("")
        focus = hbox(button("−", "key", lambda: self.lens(-0.1)),
                     button("+", "key", lambda: self.lens(0.1)), spacing=6)
        focus_w = QtWidgets.QWidget()
        focus_w.setLayout(focus)
        rows = [(button(t("setup_auto"), None, self.run_auto), self.s_expo),
                (focus_w, self.s_focus),
                (button(t("setup_empty"), None, self.run_empty), self.s_empty),
                (button(t("setup_bright"), None, self.run_bright), self.s_bright)]
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        for i, (control, result) in enumerate(rows):
            control.setFixedWidth(190)
            grid.addWidget(control, i, 0)
            grid.addWidget(result, i, 1)
        grid.setColumnStretch(1, 1)
        right = vbox(self.setup_view, self.s_status, None,
                     button(t("setup_save"), "primary", self.save_setup), spacing=6)
        w = QtWidgets.QWidget()
        w.setLayout(hbox(vbox(label(t("setup_intro"), "muted"), grid, None, spacing=6),
                         right, spacing=10))
        return w

    def show_setup(self) -> None:
        self.draft = dict(self.ctx.profile()["params"])
        self.s_expo.setText(t("setup_expo_now", e=self.draft["exposure_us"],
                              g=fmt(self.draft["gain"], 2),
                              cg=" / ".join(fmt(v, 3) for v in self.draft["colour_gains"])))
        self.s_focus.setText(t("lens_now", v=fmt(self.draft["lens_position"], 2)))
        self.s_empty.setText(t("empty_now", rgb=self._rgb(self.draft.get("empty_rgb"))))
        self.s_bright.setText("")
        self.s_status.setText("")
        self.start_camera(self.setup_view, True)

    @staticmethod
    def _rgb(v) -> str:
        return " / ".join(fmt(x, 1) for x in v) if v else t("not_set")

    def _busy(self, fn, done, *args) -> None:
        if self.task is not None and self.task.isRunning():
            return
        self.s_status.setText(t("working"))
        set_state(self.s_status, None)
        self.task = Task(fn, *args, with_progress=False)
        self.task.done.connect(done)
        self.task.failed.connect(lambda _k, m: (self.s_status.setText(t("error_generic", msg=m)),
                                                set_state(self.s_status, "fail")))
        self.task.start()

    def run_auto(self) -> None:
        def done(res):
            self.draft.update(exposure_us=res["exposure_us"], gain=res["gain"],
                              colour_gains=res["colour_gains"])
            self.ctx.rig.apply_profile(self.draft)
            self.s_expo.setText(t("setup_expo_now", e=res["exposure_us"], g=fmt(res["gain"], 2),
                                  cg=" / ".join(fmt(v, 3) for v in res["colour_gains"])))
            self.s_status.setText(t("setup_expo_done"))
        self._busy(setup.propose_exposure, done, self.ctx)

    def lens(self, delta: float) -> None:
        self.draft["lens_position"] = round(self.draft["lens_position"] + delta, 2)
        self.ctx.rig.camera.set_lens(self.draft["lens_position"])
        self._busy(setup.focus_score, lambda score: self.s_focus.setText(
            t("lens_score", v=fmt(self.draft["lens_position"], 2), s=fmt(score, 1))),
            self.ctx, self.draft)

    def run_empty(self) -> None:
        if not confirm(self, t("setup_empty"), t("setup_empty_text"), t("setup_empty_go")):
            return
        self.ctx.rig.remove_cuvette()

        def done(rgb):
            self.draft["empty_rgb"] = rgb
            self.s_empty.setText(t("empty_now", rgb=self._rgb(rgb)))
            self.s_status.setText("")
        self._busy(setup.record_empty, done, self.ctx, self.draft)

    def run_bright(self) -> None:
        if not confirm(self, t("setup_bright"), t("setup_bright_text"), t("setup_bright_go")):
            return
        self.ctx.rig.place_cuvette({"id": -1, "kind": "blank", "std_conc_mM": 0})

        def done(res):
            self.s_bright.setText(t("bright_result", r=fmt(res["sample_r"], 1),
                                    ref=fmt(res["reference_max"], 1)))
            self.s_status.setText(t("bright_ok") if res["ok"] else t("bright_adjust"))
            set_state(self.s_status, "ok" if res["ok"] else "warn")
        self._busy(setup.brightness_check, done, self.ctx, self.draft)

    def save_setup(self) -> None:
        if self.draft == self.ctx.profile()["params"]:
            self.win.notify(t("no_change"), "info")
            return
        if confirm(self, t("setup_save"), t("profile_change_text"), t("save"), "primary"):
            self.ctx.save_profile(self.draft, "setup")
            self.win.notify(t("profile_saved"), "warn")

    # drift test ----------------------------------------------------------------
    def page_drift(self):
        self.drift_chart = XYChart(t("minutes"), "count")
        self.drift_text = label("", "muted")
        self.drift_btn = button(t("drift_start"), "primary", self.toggle_drift)
        self.drift_stop = False
        w = QtWidgets.QWidget()
        w.setLayout(vbox(label(t("drift_intro"), "muted"), self.drift_chart, self.drift_text,
                         hbox(None, self.drift_btn), spacing=6))
        return w

    def show_drift(self) -> None:
        if not (self.task and self.task.isRunning()):
            self.drift_chart.set_data(empty_text=t("drift_empty"))

    def toggle_drift(self) -> None:
        if self.task is not None and self.task.isRunning():
            self.drift_stop = True
            return
        self.drift_stop = False
        self.drift_points = {"r": [], "ref": []}
        params = dict(self.ctx.profile()["params"])
        self.ctx.rig.light_on()
        self.ctx.rig.place_cuvette({"id": -1, "kind": "blank", "std_conc_mM": 0})

        def run(progress):
            for minute in range(61):
                if self.drift_stop:
                    break
                img = self.ctx.rig.grab(1)[0][0]
                s = roi_mod.roi_stats(img, tuple(params["roi_sample"]))
                r = roi_mod.roi_stats(img, tuple(params["roi_reference"]))
                self.drift_points["r"].append((minute, float(s["mean"][0])))
                self.drift_points["ref"].append((minute, float(r["mean"][0])))
                progress(minute, 60)
                if minute < 60:
                    self.ctx.clock.sleep(60)
            return self.drift_points

        self.task = Task(run)
        self.task.progress.connect(self.drift_progress)
        self.task.done.connect(self.drift_done)
        self.task.failed.connect(lambda _k, m: self.drift_text.setText(t("error_generic", msg=m)))
        self.task.finished.connect(lambda: (self.drift_btn.setText(t("drift_start")),
                                            self.stop_camera()))
        self.drift_btn.setText(t("drift_cancel"))
        self.task.start()

    def drift_progress(self, minute, total) -> None:
        self.drift_chart.set_data(series=[(list(self.drift_points["r"]), CHANNEL_COLOURS["R"]),
                                          (list(self.drift_points["ref"]), "#55524C")])
        self.drift_text.setText(t("drift_progress", m=minute, n=total))

    def drift_done(self, pts) -> None:
        after = [v for m, v in pts["r"] if m >= 10]
        if len(after) >= 2:
            span = max(after) - min(after)
            ok = span <= self.ctx.limits.drift_warn
            self.drift_text.setText(t("drift_result", d=fmt(span, 2),
                                      limit=fmt(self.ctx.limits.drift_warn, 1)))
            set_state(self.drift_text, "ok" if ok else "fail")
        else:
            self.drift_text.setText(t("drift_short"))

    # display -------------------------------------------------------------------
    def page_display(self):
        self.lang = ChoiceRow([("id", "Bahasa Indonesia"), ("en", "English")])
        self.lang.changed.connect(self.set_lang)
        self.unit_row = ChoiceRow([("mM", "mM"), ("mg/dL", "mg/dL")])
        self.unit_row.changed.connect(lambda u: (self.ctx.db.set_setting("unit", u),
                                                 self.win.notify(t("unit_saved"), "ok")))
        self.restart = button(t("restart_app"), None, self.restart_app)
        w = QtWidgets.QWidget()
        w.setLayout(vbox(label(t("language"), "section"), self.lang, self.restart,
                         label(t("unit"), "section"), self.unit_row,
                         label(t("unit_hint"), "muted"), None, spacing=8))
        return w

    def show_display(self) -> None:
        from app.ui.text import current_language, unit
        self.lang.set_value(current_language())
        self.unit_row.set_value(unit(self.ctx))
        self.restart.setVisible(False)

    def set_lang(self, lang: str) -> None:
        self.ctx.db.set_setting("language", lang)
        self.restart.setVisible(True)
        self.win.notify(t("lang_saved"), "info")

    def restart_app(self) -> None:
        self.win.close()
        os.execv(sys.executable, [sys.executable, "-m", "app", *sys.argv[1:]])

    # system --------------------------------------------------------------------
    def page_system(self):
        self.sys_time = label("", "title")
        w = QtWidgets.QWidget()
        w.setLayout(vbox(label(t("date_time"), "section"), self.sys_time,
                         label(t("date_hint"), "muted"),
                         hbox(button(t("set_time"), None, self.set_time), None),
                         20, label(t("power"), "section"),
                         hbox(button(t("exit_desktop"), None, self.exit_desktop),
                              button(t("shutdown"), "primary", self.shutdown), None),
                         None, spacing=8))
        return w

    def show_system(self) -> None:
        self.sys_time.setText(date_text(None))

    def tick(self) -> None:
        if self.current_page == "system":
            self.show_system()

    def run_command(self, key: str, *extra) -> bool:
        cmd = list(self.ctx.cfg["system"].get(key, [])) + list(extra)
        if self.ctx.rig.simulated:
            self.win.notify(t("sim_command", cmd=" ".join(cmd)), "info")
            return True
        try:
            subprocess.run(cmd, check=True, timeout=20, capture_output=True)
            return True
        except (OSError, subprocess.SubprocessError) as exc:
            info(self, t("error"), t("command_failed", cmd=" ".join(cmd), msg=str(exc)))
            return False

    def set_time(self) -> None:
        if not ask_pin(self, self.ctx):
            return
        value = ask_text(self, t("set_time_prompt"), date_text(None, iso=True))
        if value:
            if self.run_command("set_time", value.strip()):
                self.show_system()

    def exit_desktop(self) -> None:
        if ask_pin(self, self.ctx):
            self.win.close()

    def shutdown(self) -> None:
        if confirm(self, t("shutdown"), t("shutdown_text"), t("shutdown"), "primary"):
            self.ctx.rig.close()
            if self.run_command("shutdown") and self.ctx.rig.simulated:
                self.win.close()

    # simulator -----------------------------------------------------------------
    def page_sim(self):
        self.sim_conc = button("", None, self.set_sim_conc)
        self.sim_random = button(t("sim_random"), None, self.clear_sim_conc)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(8)
        self.sim_toggles = {}
        for i, name in enumerate(FAILURES):
            b = button(t("sim_fail_" + name), "choice")
            b.setCheckable(True)
            b.toggled.connect(lambda on, n=name: self.ctx.rig.world.set_failure(n, on))
            grid.addWidget(b, i // 2, i % 2)
            self.sim_toggles[name] = b
        w = QtWidgets.QWidget()
        w.setLayout(vbox(label(t("sim_intro"), "muted"),
                         hbox(label(t("sim_next"), wrap=False), self.sim_conc, self.sim_random,
                              None),
                         label(t("sim_failures"), "section"), grid, None, spacing=8))
        return w

    def show_sim(self) -> None:
        v = self.ctx.rig.world.next_sample_mM
        self.sim_conc.setText(t("sim_random_on") if v is None else f"{fmt(v, 3)} mM")
        for name, b in self.sim_toggles.items():
            b.blockSignals(True)
            b.setChecked(name in self.ctx.rig.world.failures)
            b.blockSignals(False)

    def set_sim_conc(self) -> None:
        v = ask_number(self, t("sim_next"), self.ctx.rig.world.next_sample_mM)
        if v is not None and v >= 0:
            self.ctx.rig.world.next_sample_mM = v
        self.show_sim()

    def clear_sim_conc(self) -> None:
        self.ctx.rig.world.next_sample_mM = None
        self.show_sim()
