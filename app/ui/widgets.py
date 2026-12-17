"""Shared widgets: header, buttons, touch keyboard, dialogs."""
from __future__ import annotations

from app.ui import theme
from app.ui.qt import Qt, QtCore, QtWidgets, Signal, exec_dialog
from app.ui.text import t

W = QtWidgets


def restyle(widget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def label(text: str = "", role: str | None = None, state: str | None = None,
          wrap: bool = True) -> W.QLabel:
    lab = W.QLabel(text)
    lab.setWordWrap(wrap)
    if role:
        lab.setProperty("role", role)
    if state:
        lab.setProperty("state", state)
    return lab


def set_state(lab: W.QLabel, state: str | None) -> None:
    lab.setProperty("state", state or "")
    restyle(lab)


def button(text: str, role: str | None = None, on=None, min_w: int | None = None) -> W.QPushButton:
    b = W.QPushButton(text.replace("&", "&&"))
    if role:
        b.setProperty("role", role)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.StrongFocus)
    if on:
        b.clicked.connect(lambda _=False: on())
    if min_w:
        b.setMinimumWidth(min_w)
    return b


def card() -> W.QFrame:
    f = W.QFrame()
    f.setObjectName("card")
    return f


def hbox(*items, spacing=10, margins=(0, 0, 0, 0)) -> W.QHBoxLayout:
    lay = W.QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for it in items:
        _add(lay, it)
    return lay


def vbox(*items, spacing=10, margins=(0, 0, 0, 0)) -> W.QVBoxLayout:
    lay = W.QVBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for it in items:
        _add(lay, it)
    return lay


def _add(lay, it):
    if it is None:
        lay.addStretch(1)
    elif isinstance(it, int):
        lay.addSpacing(it)
    elif isinstance(it, W.QLayout):
        lay.addLayout(it)
    else:
        lay.addWidget(it)


def touch_scroll(area: W.QAbstractScrollArea) -> None:
    """Drag-to-scroll with a finger; the wide scrollbar stays for gloves."""
    W.QScroller.grabGesture(area.viewport(), W.QScroller.LeftMouseButtonGesture)


class Screen(W.QWidget):
    """Base for every page in the stacked main window."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.ctx = win.ctx
        self.setObjectName("screen")
        self.setAttribute(Qt.WA_StyledBackground, True)

    def enter(self, **kw) -> None:
        pass

    def leave(self) -> None:
        pass

    def tick(self) -> None:
        pass


class Header(W.QFrame):
    def __init__(self, title: str, back: str | None = None, on_back=None):
        super().__init__()
        self.setObjectName("header")
        self.setFixedHeight(64)
        self.back = button("‹ " + back, "quiet", on_back) if back else None
        self.title = label(title, "title", wrap=False)
        self.right = label("", "muted", wrap=False)
        lay = hbox(spacing=12, margins=(8, 0, 16, 0))
        if self.back:
            self.back.setMinimumWidth(120)
            lay.addWidget(self.back)
        else:
            lay.addSpacing(8)
        lay.addWidget(self.title, 1)
        lay.addWidget(self.right)
        self.setLayout(lay)

    def set_title(self, text: str) -> None:
        self.title.setText(text)

    def set_right(self, text: str) -> None:
        self.right.setText(text)


class ChoiceRow(W.QWidget):
    """Exclusive row of toggle buttons; emits the chosen value."""
    changed = Signal(object)

    def __init__(self, options: list[tuple[object, str]], value=None):
        super().__init__()
        self.group = W.QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[object, W.QPushButton] = {}
        lay = hbox(spacing=8)
        for val, text in options:
            b = button(text, "choice")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, v=val: self.changed.emit(v))
            self.group.addButton(b)
            self.buttons[val] = b
            lay.addWidget(b)
        self.setLayout(lay)
        if value is not None:
            self.set_value(value)

    def set_value(self, value) -> None:
        for v, b in self.buttons.items():
            b.setChecked(v == value)

    def value(self):
        for v, b in self.buttons.items():
            if b.isChecked():
                return v
        return None


class Dialog(W.QDialog):
    """Modal dialog sized for the 800 x 480 screen, closes with Escape."""

    def __init__(self, parent, title: str, full: bool = False):
        super().__init__(parent.window() if parent else None)
        self.setWindowTitle(title)
        self.setModal(True)
        host = parent.window() if parent else None
        if host is not None:
            size = host.size()
            if full:
                self.setFixedSize(size)
            else:
                self.setFixedSize(min(size.width() - 60, 680), min(size.height() - 40, 400))
        self.result_value = None

    def finish(self, value) -> None:
        self.result_value = value
        self.accept()


def ask(parent, title: str, text: str, options: list[tuple[str, str, str | None]]):
    """Show a message with buttons. options: (key, label, role). Returns key or None."""
    d = Dialog(parent, title)
    body = vbox(label(title, "title"), label(text), None, spacing=14, margins=(24, 20, 24, 20))
    row = hbox(spacing=10)
    row.addStretch(1)
    for key, text_, role in options:
        row.addWidget(button(text_, role, lambda k=key: d.finish(k)))
    body.addLayout(row)
    d.setLayout(body)
    exec_dialog(d)
    return d.result_value


def info(parent, title: str, text: str) -> None:
    ask(parent, title, text, [("ok", t("ok"), "primary")])


def confirm(parent, title: str, text: str, yes: str, role: str = "primary") -> bool:
    return ask(parent, title, text, [("no", t("cancel"), None), ("yes", yes, role)]) == "yes"


KEY_ROWS = ["1234567890", "qwertyuiop", "asdfghjkl-", "zxcvbnm.,/"]


class KeyboardDialog(Dialog):
    """On-screen keyboard so the app does not depend on a desktop keyboard."""

    def __init__(self, parent, prompt: str, text: str, numeric: bool = False):
        super().__init__(parent, prompt, full=True)
        self.numeric = numeric
        self.upper = not numeric
        self.edit = W.QLineEdit(text)
        self.edit.setMaxLength(40)
        lay = vbox(spacing=6, margins=(10, 8, 10, 8))
        lay.addLayout(hbox(label(prompt, "section", wrap=False), self.edit, spacing=12))
        self.letter_buttons = []
        rows = ["123", "456", "789", ".0,"] if numeric else KEY_ROWS
        grid = W.QGridLayout()
        grid.setSpacing(6)
        for r, keys in enumerate(rows):
            for c, ch in enumerate(keys):
                b = button(ch, "key", lambda ch=ch: self.type(ch))
                b.setFocusPolicy(Qt.NoFocus)
                if ch.isalpha():
                    self.letter_buttons.append(b)
                grid.addWidget(b, r, c)
        lay.addLayout(grid)
        bottom = hbox(spacing=6)
        if not numeric:
            self.shift = button(t("kb_shift"), "key", self.toggle_case)
            bottom.addWidget(self.shift)
            bottom.addWidget(button(t("kb_space"), "key", lambda: self.type(" ")), 3)
        bottom.addWidget(button(t("kb_delete"), "key", self.edit.backspace))
        bottom.addWidget(button(t("cancel"), "key", self.reject))
        ok = button(t("ok"), "primary", lambda: self.finish(self.edit.text()))
        ok.setProperty("role", "primary")
        bottom.addWidget(ok)
        lay.addLayout(bottom)
        self.setLayout(lay)
        self.refresh_case()
        self.edit.setFocus()
        self.edit.returnPressed.connect(lambda: self.finish(self.edit.text()))

    def type(self, ch: str) -> None:
        self.edit.insert(ch.upper() if self.upper and ch.isalpha() else ch)

    def toggle_case(self) -> None:
        self.upper = not self.upper
        self.refresh_case()

    def refresh_case(self) -> None:
        for b in self.letter_buttons:
            b.setText(b.text().upper() if self.upper else b.text().lower())


class TouchLineEdit(W.QLineEdit):
    """Line edit that opens the on-screen keyboard when tapped."""

    def __init__(self, prompt: str, numeric: bool = False, keyboard: bool = True):
        super().__init__()
        self.prompt = prompt
        self.numeric = numeric
        self.keyboard = keyboard
        self.setAccessibleName(prompt)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if self.keyboard and event.button() == Qt.LeftButton:
            QtCore.QTimer.singleShot(0, self.open_keyboard)

    def open_keyboard(self) -> None:
        d = KeyboardDialog(self, self.prompt, self.text(), self.numeric)
        if exec_dialog(d) and d.result_value is not None:
            self.setText(d.result_value.strip())
            self.editingFinished.emit()


def ask_text(parent, prompt: str, text: str = "", numeric: bool = False) -> str | None:
    d = KeyboardDialog(parent, prompt, text, numeric)
    exec_dialog(d)
    return d.result_value


def ask_pin(parent, ctx) -> bool:
    pin = str(ctx.cfg["security"].get("technician_pin", ""))
    value = ask_text(parent, t("pin_prompt"), "", numeric=True)
    if value is None:
        return False
    if value != pin:
        info(parent, t("pin_wrong_title"), t("pin_wrong"))
        return False
    return True


def ask_number(parent, prompt: str, value: float | None = None) -> float | None:
    raw = ask_text(parent, prompt, "" if value is None else f"{value:g}", numeric=True)
    if raw is None:
        return None
    try:
        return float(raw.replace(",", "."))
    except ValueError:
        info(parent, prompt, t("not_a_number"))
        return None


def set_min_touch(widget) -> None:
    widget.setMinimumHeight(theme.TOUCH)
