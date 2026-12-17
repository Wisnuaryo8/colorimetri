"""Main window: a stack of screens, a one-second tick, and a notice strip."""
from __future__ import annotations

from app.ui.qt import Qt, QtCore, QtWidgets
from app.ui.widgets import label, set_state

SCREENS = {
    "home": ("app.ui.screens.home", "HomeScreen"),
    "identity": ("app.ui.screens.sample", "IdentityScreen"),
    "prep": ("app.ui.screens.prep", "PrepScreen"),
    "photo": ("app.ui.screens.photo", "PhotoScreen"),
    "result": ("app.ui.screens.result", "ResultScreen"),
    "calibration": ("app.ui.screens.calibration", "CalibrationScreen"),
    "cal_new": ("app.ui.screens.calibration", "NewCalibrationScreen"),
    "history": ("app.ui.screens.history", "HistoryScreen"),
    "detail": ("app.ui.screens.history", "DetailScreen"),
    "device": ("app.ui.screens.device", "DeviceScreen"),
}


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, ctx, timers, measurement, calibration):
        super().__init__()
        self.ctx, self.timers = ctx, timers
        self.measurement, self.calibration = measurement, calibration
        self.setWindowTitle("Colorimetri")
        self.stack = QtWidgets.QStackedWidget()
        self.setCentralWidget(self.stack)
        self.screens: dict[str, QtWidgets.QWidget] = {}
        self.current = None
        self.current_name = None
        self.notice = label("", wrap=True)
        self.notice.setObjectName("banner")
        self.notice.setParent(self)
        self.notice.setAlignment(Qt.AlignVCenter | Qt.AlignLeft)
        self.notice.mousePressEvent = lambda _e: self.notice.hide()
        self.notice.hide()
        self._notice_timer = QtCore.QTimer(self, singleShot=True, timeout=self.notice.hide)
        self.ticker = QtCore.QTimer(self, interval=1000, timeout=self._tick)
        self.ticker.start()

    def screen(self, name: str):
        if name not in self.screens:
            import importlib
            mod, cls = SCREENS[name]
            widget = getattr(importlib.import_module(mod), cls)(self)
            self.screens[name] = widget
            self.stack.addWidget(widget)
        return self.screens[name]

    def go(self, name: str, **kw) -> None:
        if self.current is not None:
            self.current.leave()
        self.notice.hide()
        target = self.screen(name)
        self.current, self.current_name = target, name
        self.stack.setCurrentWidget(target)
        target.enter(**kw)

    def notify(self, text: str, state: str = "warn", ms: int = 5000) -> None:
        """Short message over the header title, so no button or reading is covered.

        The back button stays free. A tap or the next screen change hides it.
        """
        self.notice.setText(text)
        set_state(self.notice, state)
        header = getattr(self.current, "header", None)
        top = header.height() if header is not None else 56
        left = 170
        self.notice.setGeometry(left, 4, self.width() - left - 12, max(44, top - 8))
        self.notice.raise_()
        self.notice.show()
        self._notice_timer.start(ms)

    def _tick(self) -> None:
        if self.current is not None:
            self.current.tick()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        if self.current is not None:
            self.current.leave()
        self.ticker.stop()
        self.ctx.rig.close()
        super().closeEvent(event)
