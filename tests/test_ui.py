"""GUI checks. The walkthrough presses the real buttons on the simulator."""
from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

pytest.importorskip("PyQt5" if os.environ.get("COLORIMETRI_QT", "pyqt5") == "pyqt5"
                    else "PySide6")


def _keys_used() -> set[str]:
    keys = set()
    for p in list((ROOT / "app").rglob("*.py")) + list((ROOT / "tools").rglob("*.py")):
        src = p.read_text(encoding="utf-8")
        keys |= set(re.findall(r'\bt\("([a-z0-9_]+)"', src))
        keys |= set(re.findall(r'\btr_or\("([a-z0-9_]+)"', src))
    return keys


def test_every_text_key_exists_in_both_languages():
    from app.ui import text

    used = {k for k in _keys_used() if not k.endswith("_")}   # "tab_" + name is built at runtime
    missing = sorted(k for k in used if k not in text.S)
    assert not missing, f"keys used in code but not in app/ui/text.py: {missing}"
    empty = sorted(k for k, (id_, en) in text.S.items() if not id_.strip() or not en.strip())
    assert not empty, f"keys with an empty translation: {empty}"


def test_status_qc_and_problem_codes_have_text():
    """Every status, QC check and error code the lower layers return has words on screen."""
    from app.core import quant
    from app.hardware.sim import FAILURES
    from app.ui import text
    from app.ui.screens.device import TABS
    from app.ui.screens.history import STATUS_SHORT
    from app.ui.screens.result import STATUS_TEXT

    for st in [*quant.Status, "qc_hold"]:
        value = getattr(st, "value", st)
        assert STATUS_TEXT[value][0] in text.S and STATUS_SHORT[value] in text.S, value
    for name in TABS:
        assert f"tab_{name}" in text.S, name
    for key in FAILURES:
        assert f"sim_fail_{key}" in text.S, key
    qc_src = (ROOT / "app" / "core" / "qc.py").read_text(encoding="utf-8")
    for key in set(re.findall(r'Check\("(qc_[a-z_]+)"', qc_src)):
        assert f"{key}_name" in text.S, key
    wf = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "app" / "workflow").glob("*.py"))
    codes = set(re.findall(r'(?:ValueError|RuntimeError)\("([a-z_]+)"\)', wf))
    codes |= set(re.findall(r'return "([a-z_]+)"', wf))
    codes |= set(re.findall(r'"(cal_[a-z_]+|no_calibration)"', wf))
    missing = sorted(c for c in codes if c not in text.S and f"{c}_msg" not in text.S)
    assert not missing, missing


def test_no_em_dash_in_ui_text():
    from app.ui import text

    bad = [k for k, v in text.S.items() if any("\u2014" in s for s in v)]
    assert not bad, bad


@pytest.mark.parametrize("lang", ["id", "en"])
def test_walkthrough(lang):
    if sys.platform != "win32":
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from tools.walkthrough import Driver

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        drv = Driver(lang, None, Path(tmp), speed=600)
        try:
            log = drv.run()
        finally:
            drv.ctx.db.close()
    assert len(log) > 100
    assert not drv.errors
