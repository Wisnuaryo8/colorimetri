"""Step 1 of 4: sample code, dilution, operator."""
from __future__ import annotations

from app.ui.qt import QtWidgets, exec_dialog
from app.ui.text import fmt, t
from app.ui.widgets import (
    ChoiceRow,
    Dialog,
    Header,
    Screen,
    TouchLineEdit,
    ask_number,
    ask_text,
    button,
    hbox,
    label,
    set_state,
    vbox,
)


def pick_operator(parent, ctx, current: str | None) -> str | None:
    """Recent operators as buttons, plus a new name typed on the keyboard."""
    d = Dialog(parent, t("operator"))
    lay = vbox(label(t("operator_pick"), "title"), spacing=10, margins=(20, 16, 20, 16))
    grid = QtWidgets.QGridLayout()
    grid.setSpacing(8)
    names = ctx.db.recent_operators()
    for i, name in enumerate(names):
        grid.addWidget(button(name, "choice" if name != current else "primary",
                              lambda n=name: d.finish(n)), i // 3, i % 3)
    lay.addLayout(grid)
    if not names:
        lay.addWidget(label(t("operator_none"), "muted"))
    lay.addStretch(1)

    def new_name():
        value = ask_text(d, t("operator_new"), "")
        if value and value.strip():
            d.finish(value.strip())

    lay.addLayout(hbox(None, button(t("cancel"), None, d.reject),
                       button(t("operator_new"), "primary", new_name)))
    d.setLayout(lay)
    exec_dialog(d)
    return d.result_value


class IdentityScreen(Screen):
    def __init__(self, win):
        super().__init__(win)
        self.header = Header(t("new_sample"), back=t("cancel"), on_back=lambda: win.go("home"))
        self.header.set_right(t("step", n=1))
        kb = bool(self.ctx.cfg["display"].get("onscreen_keyboard", True))
        self.code = TouchLineEdit(t("sample_code"), keyboard=kb)
        dil = [int(d) for d in self.ctx.assay.get("dilutions", [1, 10, 20])]
        self.dilution = ChoiceRow([(d, f"{d}×") for d in dil] + [("other", t("other"))])
        self.dilution.changed.connect(self.on_dilution)
        self.custom_dilution: float | None = None
        self.operator_btn = button(t("operator_pick_short"), None, self.on_operator)
        self.operator: str | None = None
        self.note = TouchLineEdit(t("note"), keyboard=kb)
        self.error = label("")
        self.next = button(t("next") + " ›", "primary", self.on_next, min_w=220)

        form = QtWidgets.QGridLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(8)
        rows = [(t("sample_code"), hbox(self.code, label(t("code_auto"), "muted", wrap=False))),
                (t("dilution"), self.dilution),
                (t("operator"), hbox(self.operator_btn, None)),
                (t("note"), self.note)]
        for r, (name, field) in enumerate(rows):
            form.addWidget(label(name, wrap=False), r, 0)
            if isinstance(field, QtWidgets.QLayout):
                form.addLayout(field, r, 1)
            else:
                form.addWidget(field, r, 1)
        form.setColumnStretch(1, 1)
        body = vbox(form, None, hbox(self.error, self.next, spacing=12), spacing=8,
                    margins=(18, 8, 18, 8))
        self.setLayout(vbox(self.header, body, spacing=0))

    def enter(self, **kw):
        self.code.setText(self.win.measurement.next_code())
        default = int(self.ctx.assay.get("default_dilution", 1))
        self.custom_dilution = None
        self.dilution.set_value(default)
        self.dilution.buttons["other"].setText(t("other"))
        self.note.clear()
        self.error.clear()
        self.set_operator(self.operator or (self.ctx.db.recent_operators(1) or [None])[0])

    def set_operator(self, name: str | None) -> None:
        self.operator = name
        self.operator_btn.setText(name or t("operator_pick_short"))

    def on_operator(self) -> None:
        name = pick_operator(self, self.ctx, self.operator)
        if name:
            self.set_operator(name)

    def on_dilution(self, value) -> None:
        if value != "other":
            self.custom_dilution = None
            self.dilution.buttons["other"].setText(t("other"))
            return
        v = ask_number(self, t("dilution_other"), self.custom_dilution)
        if v is None or v < 1:
            if v is not None:
                self.error.setText(t("dilution_invalid"))
                set_state(self.error, "fail")
            self.dilution.set_value(int(self.ctx.assay.get("default_dilution", 1)))
            return
        self.custom_dilution = v
        self.dilution.buttons["other"].setText(f"{fmt(v, 0 if v == int(v) else 1)}×")

    def current_dilution(self) -> float:
        v = self.dilution.value()
        return float(self.custom_dilution if v == "other" else v)

    def on_next(self) -> None:
        try:
            run_id = self.win.measurement.new_sample(self.code.text(), self.current_dilution(),
                                                     self.operator, self.note.text())
        except ValueError as exc:
            self.error.setText(t(str(exc)))
            set_state(self.error, "fail")
            return
        self.win.go("prep", run_id=run_id, back="home")
