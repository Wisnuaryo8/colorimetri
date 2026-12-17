"""Start the touchscreen app.

    python -m app               # on the Raspberry Pi
    python -m app --sim         # on a laptop, with the simulator
    python -m app --sim --speed 60   # timers 60 times faster
"""
from __future__ import annotations

import argparse
import sys

from app import config


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="colorimetri", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sim", action="store_true", help="use the simulator instead of the device")
    p.add_argument("--speed", type=float, default=1.0,
                   help="simulator only: run timers this many times faster")
    p.add_argument("--config", help="path to device.toml")
    p.add_argument("--data", help="data folder (database, photos)")
    p.add_argument("--lang", choices=["id", "en"], help="UI language for this run")
    p.add_argument("--windowed", action="store_true", help="do not go full screen")
    p.add_argument("--seed", type=int, help="simulator only: random seed")
    return p.parse_args(argv)


def build(args):
    """Create the context and services (no window yet)."""
    from app.clock import Clock
    from app.hardware import rig as rig_mod
    from app.storage.db import Database
    from app.workflow.calibration import CalibrationService
    from app.workflow.context import AppContext
    from app.workflow.incubation import TimerBook
    from app.workflow.measurement import MeasurementService

    try:
        cfg = config.load(args.config)
    except (OSError, ValueError) as exc:   # tomllib.TOMLDecodeError is a ValueError
        raise SystemExit(f"colorimetri: cannot read the config file: {exc}") from None
    if args.sim:
        cfg = config.for_simulator(cfg, args.data, args.speed)
    elif args.data:
        cfg["storage"]["data_dir"] = args.data
    if args.windowed:
        cfg["display"]["fullscreen"] = False
    clock = Clock(cfg.get("_sim_speed", 1.0))
    db = Database(config.data_dir(cfg) / "colorimetri.db")
    ctx = AppContext(cfg, db, rig=None, clock=clock)
    ctx.rig = rig_mod.build(cfg, ctx.profile()["params"], clock, simulate=args.sim,
                            seed=args.seed)
    ctx.rig.start()
    timers = TimerBook(clock, cfg["assay"]["pre_reaction_s"], cfg["assay"]["reaction_s"])
    return ctx, timers, MeasurementService(ctx, timers), CalibrationService(ctx, timers)


def main(argv=None) -> int:
    args = parse_args(argv)
    from app.ui import theme
    from app.ui.qt import QtGui, QtWidgets, exec_app
    from app.ui.text import set_language

    app = QtWidgets.QApplication(sys.argv[:1])
    font = QtGui.QFont()
    if hasattr(font, "setFamilies"):
        font.setFamilies(theme.FONT_FAMILIES)
    font.setPixelSize(18)
    app.setFont(font)
    app.setStyleSheet(theme.QSS)

    ctx, timers, meas, cal = build(args)
    set_language(args.lang or ctx.db.get_setting("language", ctx.cfg["display"]["language"]))

    from app.ui.main_window import MainWindow
    win = MainWindow(ctx, timers, meas, cal)
    w, h = ctx.cfg["display"].get("size", [800, 480])
    if ctx.cfg["display"].get("fullscreen", True):
        win.showFullScreen()
    else:
        win.setFixedSize(int(w), int(h))   # same size as the device screen
        win.show()
    win.go("home")
    return exec_app(app)


if __name__ == "__main__":
    sys.exit(main())
