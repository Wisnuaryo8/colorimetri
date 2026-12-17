"""The only module that imports a Qt binding.

PyQt5 is the default on the device (python3-pyqt5 from apt). PySide6 works
too; set COLORIMETRI_QT=pyside6 to force it.
"""
from __future__ import annotations

import os

_want = os.environ.get("COLORIMETRI_QT", "").lower()

if _want != "pyside6":
    try:
        from PyQt5 import QtCore, QtGui, QtWidgets  # noqa: F401
        Signal = QtCore.pyqtSignal
        BINDING = "PyQt5"
    except ImportError:
        if _want == "pyqt5":
            raise
        _want = "pyside6"

if _want == "pyside6":
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401
    Signal = QtCore.Signal
    BINDING = "PySide6"

Qt = QtCore.Qt


def exec_dialog(dialog) -> int:
    fn = getattr(dialog, "exec", None) or dialog.exec_
    return fn()


def exec_app(app) -> int:
    fn = getattr(app, "exec", None) or app.exec_
    return fn()
