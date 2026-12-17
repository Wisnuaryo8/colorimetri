"""Click through the whole GUI on the simulator, pressing the real buttons.

    python -m tools.walkthrough --lang en --shots docs/screenshots/en

Used by tests/test_ui.py and to make the README screenshots. Every step is
logged as "element -> what happened" so the run doubles as a click-through
record.
"""
from __future__ import annotations

import argparse
import importlib
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _half_size_config(dst: Path) -> Path:
    """device.toml with half-size frames so the simulator runs fast."""
    text = (ROOT / "config" / "device.toml").read_text(encoding="utf-8")
    text = text.replace("main_size = [2312, 1736]", "main_size = [1156, 868]")
    text = text.replace("sample = [1056, 700, 200, 400]", "sample = [528, 350, 100, 200]")
    text = text.replace("reference = [1900, 750, 200, 200]", "reference = [950, 375, 100, 100]")
    dst.write_text(text, encoding="utf-8")
    return dst


class Driver:
    def __init__(self, lang: str, shots: Path | None, data: Path, speed: float):
        if sys.platform != "win32":
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from app.main import build, parse_args
        from app.ui import qt, theme
        from app.ui.text import set_language

        self.qt = qt
        self.QtTest = importlib.import_module(qt.BINDING + ".QtTest")
        self.app = qt.QtWidgets.QApplication.instance() or qt.QtWidgets.QApplication([])
        font = qt.QtGui.QFont()
        font.setFamilies(theme.FONT_FAMILIES)
        font.setPixelSize(18)
        self.app.setFont(font)
        self.app.setStyleSheet(theme.QSS)
        cfg_path = _half_size_config(data / "device.toml")
        args = parse_args(["--sim", "--speed", str(speed), "--data", str(data / "data"),
                           "--config", str(cfg_path), "--lang", lang, "--seed", "3"])
        self.ctx, timers, meas, cal = build(args)
        set_language(lang)
        from app.ui.main_window import MainWindow
        self.win = MainWindow(self.ctx, timers, meas, cal)
        self.win.setAttribute(qt.Qt.WA_DontShowOnScreen)
        self.win.setFixedSize(800, 480)
        self.win.show()
        self.win.go("home")
        self.shots = shots
        self.log: list[str] = []
        self.n = 0
        self.errors: list[str] = []
        def hook(*exc):
            text = "".join(__import__("traceback").format_exception(*exc))
            self.errors.append(text)
            sys.stderr.write(text)
        sys.excepthook = hook
        if shots:
            shots.mkdir(parents=True, exist_ok=True)

    # helpers -------------------------------------------------------------------
    def pump(self, ms: int = 30) -> None:
        end = time.monotonic() + ms / 1000
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.005)
        if self.errors:
            raise AssertionError("Exception inside the GUI:\n" + self.errors[0])

    def wait(self, cond, what: str, timeout: float = 20.0) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.pump(40)
            if cond():
                return
        raise AssertionError(f"Timed out waiting for: {what}")

    def screen(self):
        return self.win.current

    def buttons(self, root=None):
        root = root or self.win
        return [b for b in root.findChildren(self.qt.QtWidgets.QPushButton) if b.isVisible()]

    @staticmethod
    def label_of(b) -> str:
        return b.text().replace("\n", " ").replace("&&", "&")

    def find(self, text: str, root=None):
        """Visible button whose label equals text, else the first that starts with it."""
        want = text.removeprefix("‹ ")
        labels = [(b, self.label_of(b).removeprefix("‹ ")) for b in self.buttons(root)]
        for b, name in labels:
            if name == want:
                return b
        for b, name in labels:
            if name.startswith(want):
                return b
        raise AssertionError(f"No visible button '{text}'. Visible: {[n for _, n in labels]}")

    def click(self, target, effect: str, root=None) -> None:
        b = self.find(target, root) if isinstance(target, str) else target
        assert b.isEnabled(), f"Button '{b.text()}' is disabled"
        name = self.label_of(b)
        if self.in_scroll_area(b):
            # QScroller holds back a synthetic press/release pair while it decides
            # whether a drag starts, so send the click itself for buttons it owns.
            b.click()
        else:
            self.QtTest.QTest.mouseClick(b, self.qt.Qt.LeftButton)
        self.pump(60)
        self.log.append(f"{name} -> {effect}")
        self.overflow_check()
        if os.environ.get("WALK_VERBOSE"):
            print(self.log[-1], flush=True)

    def on_modal(self, action, kind=None, timeout: float = 10.0) -> None:
        """Run action(dialog) when a modal dialog (optionally of a class) appears.

        A failing action closes the dialog and is reported, so the run never hangs.
        """
        end = time.monotonic() + timeout

        def poll():
            w = self.app.activeModalWidget()
            if w is None or (kind and type(w).__name__ != kind):
                if time.monotonic() > end:
                    self.errors.append(f"No {kind or 'modal'} dialog appeared")
                    if w is not None:
                        w.reject()
                    return
                self.qt.QtCore.QTimer.singleShot(40, poll)
                return
            try:
                action(w)
            except Exception as exc:  # report and unblock
                self.errors.append(f"Dialog '{w.windowTitle()}': {exc}")
                w.reject()
        self.qt.QtCore.QTimer.singleShot(40, poll)

    def answer(self, text: str, kind="Dialog") -> None:
        def act(d):
            b = self.find(text, d)
            self.log.append(f"  dialog '{d.windowTitle()}': {b.text()}")
            b.click()
        self.on_modal(act, kind)

    def type_in(self, text: str) -> None:
        def act(d):
            d.edit.setText(text)
            self.log.append(f"  keyboard '{d.windowTitle()}': typed '{text}', OK")
            d.finish(text)
        self.on_modal(act, "KeyboardDialog")

    def shot(self, name: str) -> None:
        self.pump(80)
        self.n += 1
        if self.shots:
            self.win.grab().save(str(self.shots / f"{self.n:02d}_{name}.png"))

    def in_scroll_area(self, w) -> bool:
        p = w.parentWidget()
        while p is not None:
            if isinstance(p, self.qt.QtWidgets.QAbstractScrollArea):
                return True
            p = p.parentWidget()
        return False

    def phase_of(self, code: str) -> str:
        run = next(r for r in self.ctx.db.open_sample_runs() if r["label"] == code)
        return self.win.timers.phase(run).name

    def overflow_check(self) -> None:
        w = self.screen()
        hint = w.minimumSizeHint()
        assert hint.width() <= 800 and hint.height() <= 480, \
            f"{self.win.current_name} needs {hint.width()}x{hint.height()}"

    # the walk ------------------------------------------------------------------
    def run(self) -> list[str]:
        from app.ui.text import t
        ctx = self.ctx
        self.overflow_check()
        assert not self.win.screen("home").measure.isEnabled()
        self.log.append(f"{t('tile_measure')} -> disabled, no calibration yet")
        self.shot("home_no_calibration")

        # device: wrong PIN, then setup with the right PIN
        self.click(t("tile_device"), "device screen, status tab")
        self.overflow_check()
        self.shot("device_status")
        self.type_in("1111")
        self.answer(t("ok"))
        self.click(t("tab_setup"), "PIN asked, wrong PIN refused")
        assert self.screen().current_page == "status"
        self.type_in(str(ctx.cfg["security"]["technician_pin"]))
        self.click(t("tab_setup"), "PIN accepted, setup tab open")
        assert self.screen().current_page == "setup"
        dev = self.screen()
        self.click(t("setup_auto"), "AE/AWB measured and locked")
        self.wait(lambda: dev.s_status.text() == t("setup_expo_done"), "auto exposure")
        self.click("+", "lens +0.1, sharpness shown")
        self.wait(lambda: "," in dev.s_focus.text() or "." in dev.s_focus.text(), "focus score")
        self.click("−", "lens back to 10.3")
        self.answer(t("setup_empty_go"))
        self.click(t("setup_empty"), "empty chamber recorded")
        self.wait(lambda: "/" in dev.s_empty.text(), "empty chamber")
        self.answer(t("setup_bright_go"))
        self.click(t("setup_bright"), "brightness checked")
        self.wait(lambda: dev.s_bright.text() != "", "brightness")
        self.shot("device_setup")
        self.answer(t("save"))
        self.click(t("setup_save"), "new capture profile saved")
        self.click(t("tab_lamp"), "lamp and ROI tab")
        self.click(t("lamp_on"), "lamp on, live preview")
        self.wait(lambda: dev.roi_view.image is not None, "ROI preview")
        self.click("→", "sample ROI moved 10 px right")
        self.click("←", "sample ROI moved back")
        self.shot("device_roi")
        self.click(t("lamp_off"), "lamp off, preview stopped")
        self.click(t("tab_sim"), "simulator tab")
        self.shot("device_simulator")
        self.click("‹ " + t("home"), "home")

        # calibration
        self.click(t("tile_calibration"), "calibration overview")
        self.shot("calibration_overview")
        self.click(t("cal_new"), "new calibration form")
        self.overflow_check()
        form = self.screen()
        self.type_in("A-07")
        self.QtTest.QTest.mouseClick(form.batch, self.qt.Qt.LeftButton)
        self.pump(100)
        self.log.append("Reagent batch field -> on-screen keyboard")
        assert form.batch.text() == "A-07"
        self.on_modal(lambda d: self.find(t("operator_new"), d).click(), "Dialog")
        self.type_in("Dewi")
        self.click(t("operator_pick_short"), "operator picker, new name typed")
        assert form.operator == "Dewi"
        self.click(t("tpl_custom"), "own list field shown")
        self.click(t("tpl_paper"), "paper template again")
        self.shot("calibration_new")
        self.click(t("cal_start"), "session created, workspace open")
        ws = self.screen()
        self.overflow_check()
        sid = ws.sid
        runs = ctx.db.session_runs(sid)
        first = runs[0]
        self.answer(t("open_timer"))
        self.click(ws.row_buttons[first["id"]], "row actions, timer opened")
        prep = self.screen()
        self.overflow_check()
        self.click(prep.btn1, "5 min pre-reaction started")
        self.wait(lambda: prep.btn2.isEnabled(), "pre-reaction finished")
        self.click(prep.btn2, "20 min reaction started")
        self.shot("prep_incubating")
        self.click(prep.header.back, "back to the workspace")
        for r in runs[1:]:   # the same calls the two Start buttons make
            self.win.measurement.start_prereaction(r["id"])
            self.win.measurement.start_incubation(r["id"])
        self.log.append(f"other {len(runs) - 1} cuvettes started through the same service calls")
        self.wait(lambda: all(self.win.timers.phase(ctx.db.run(r["id"])).name == "ready"
                              for r in runs), "all cuvettes ready", timeout=30)
        self.pump(1100)
        self.shot("calibration_ready")
        self.answer(t("photo"), "Dialog")
        self.click(ws.row_buttons[first["id"]], "photo screen for the first standard")
        photo = self.screen()
        self.overflow_check()
        self.wait(lambda: photo.shoot.isEnabled(), "lamp stable and cuvette detected")
        self.shot("photo_ready")
        done = 0
        while True:
            run = ctx.db.run(photo.run_id)
            if run["status"] is None:
                self.wait(lambda: photo.shoot.isEnabled(), "ready to shoot")
                self.click(photo.shoot, f"{run['kind']} photographed")
                self.wait(lambda: photo.task is not None and not photo.task.isRunning(),
                          "capture finished")
                self.pump(60)
                done += 1
                if run["kind"] == "blank":
                    continue
            if photo.next_btn.isVisible():
                self.click(photo.next_btn, "next ready cuvette loaded")
                continue
            break
        self.log.append(f"{done} captures in the calibration")
        self.shot("photo_saved")
        self.click(photo.shoot, "back to calibration")
        ws = self.screen()
        self.click("G", "curve shown for the G channel")
        self.click("R", "back to the R channel")
        self.shot("calibration_curve")
        assert ws.activate_btn.isEnabled(), ws.problems.text()
        self.answer(t("activate"))
        self.click(ws.activate_btn, "calibration activated, home")
        assert self.win.current_name == "home"
        self.shot("home_calibrated")

        # samples
        ctx.rig.world.next_sample_mM = 0.6
        self.click(t("tile_measure"), "sample identity")
        self.overflow_check()
        self.shot("sample_identity")
        self.click(t("next"), "U-001 created, timers")
        prep = self.screen()
        self.click(prep.btn1, "pre-reaction started")
        self.wait(lambda: prep.btn2.isEnabled(), "pre-reaction finished")
        self.click(prep.btn2, "reaction started")
        self.shot("sample_incubating")
        self.click(t("add_other"), "second sample identity")
        self.click("10×", "dilution 10x chosen")
        self.click(t("next"), "U-002 created")
        prep = self.screen()
        self.click(prep.btn1, "pre-reaction started for U-002")
        self.wait(lambda: prep.btn2.isEnabled(), "pre-reaction finished")
        self.click(prep.btn2, "reaction started for U-002")
        self.click(prep.header.back, "home with two cuvettes in the queue")
        home = self.screen()
        self.shot("home_queue")
        self.wait(lambda: self.phase_of("U-001") == "ready", "U-001 ready", timeout=30)
        self.pump(1100)
        self.click(home.queue_buttons[0], "photo screen for U-001")
        photo = self.screen()
        self.wait(lambda: photo.shoot.isEnabled(), "ready to shoot")
        self.click(photo.shoot, "photos taken, result")
        self.wait(lambda: self.win.current_name == "result", "result screen")
        self.overflow_check()
        self.shot("result")
        self.click(t("photo_detail"), "detail with photo, ROI and histogram")
        detail = self.screen()
        self.wait(lambda: detail.hist.hist is not None, "histogram")
        self.click("2", "second photo shown", root=detail)
        self.shot("detail")
        self.click(detail.header.back, "back to result")
        self.click(t("next_sample"), "identity for the next sample")
        self.click(self.screen().header.back, "cancelled back to home")

        # failure case: bubbles
        self.click(t("tile_device"), "device")
        self.click(t("tab_sim"), "simulator tab")
        self.click(t("sim_fail_bubble"), "bubbles switched on")
        self.click("‹ " + t("home"), "home")
        home = self.screen()
        self.wait(lambda: any("U-002" in b.text() for b in home.queue_buttons), "U-002 chip")
        self.wait(lambda: self.phase_of("U-002") == "ready", "U-002 ready", timeout=30)
        chip = next(b for b in home.queue_buttons if "U-002" in b.text())
        self.click(chip, "photo screen for U-002")
        photo = self.screen()
        self.wait(lambda: photo.shoot.isEnabled(), "ready to shoot")
        self.click(photo.shoot, "photos rejected by QC")
        self.wait(lambda: t("qc_failed") in photo.message.text(), "QC failure message")
        self.shot("photo_qc_failed")
        ctx.rig.world.set_failure("bubble", False)
        self.log.append("bubbles switched off (simulator)")
        self.wait(lambda: photo.shoot.isEnabled(), "ready to shoot again")
        self.click(photo.shoot, "photos taken again, result")
        self.wait(lambda: self.win.current_name == "result", "result after retry")
        self.click(t("next_sample"), "identity")
        self.click(self.screen().header.back, "home")

        # history and export
        self.click(t("tile_history"), "history list")
        hist = self.screen()
        self.overflow_check()
        self.click(t("all_dates"), "all dates", root=hist)
        self.shot("history")
        self.click(t("export_usb"), "export started")
        self.wait(lambda: hist.task is not None and not hist.task.isRunning(), "export")
        assert "colorimetri-" in hist.state.text(), hist.state.text()
        self.log.append(f"export -> {hist.state.text()}")
        self.shot("history_exported")
        self.click(t("attention"), "filter: needs attention")
        self.click(hist.header.back, "home")
        self.win.close()
        self.pump(100)
        return self.log


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lang", default="id", choices=["id", "en"])
    p.add_argument("--shots", type=Path)
    p.add_argument("--speed", type=float, default=600)
    a = p.parse_args(argv)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        drv = Driver(a.lang, a.shots, Path(tmp), a.speed)
        try:
            log = drv.run()
        except BaseException:
            print("\n".join(drv.log), file=sys.stderr)
            raise
        finally:
            drv.ctx.db.close()
    print("\n".join(log))
    print(f"\n{len(log)} steps, no exceptions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
