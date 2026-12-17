import copy

import pytest

from app import config
from app.clock import Clock
from app.hardware import rig as rig_mod
from app.storage.db import Database
from app.workflow.calibration import CalibrationService
from app.workflow.context import AppContext
from app.workflow.incubation import TimerBook
from app.workflow.measurement import MeasurementService

# A quarter-size frame keeps the simulator fast; ROIs are scaled to match.
SMALL = {"main_size": [578, 434], "sample": [264, 175, 50, 100], "reference": [475, 187, 50, 50]}


@pytest.fixture
def cfg(tmp_path):
    c = config.for_simulator(config.load(), str(tmp_path / "data"), speed=1000)
    c = copy.deepcopy(c)
    c["camera"]["main_size"] = SMALL["main_size"]
    c["roi"]["sample"] = SMALL["sample"]
    c["roi"]["reference"] = SMALL["reference"]
    return c


@pytest.fixture
def ctx(cfg):
    clock = Clock(cfg["_sim_speed"])
    db = Database(config.data_dir(cfg) / "colorimetri.db")
    placeholder = AppContext(cfg, db, rig=None, clock=clock)
    prof = placeholder.profile()["params"]
    rig = rig_mod.build(cfg, prof, clock, simulate=True, seed=1)
    rig.start()
    c = AppContext(cfg, db, rig, clock)
    yield c
    rig.close()
    db.close()


@pytest.fixture
def services(ctx):
    timers = TimerBook(ctx.clock, ctx.assay["pre_reaction_s"], ctx.assay["reaction_s"])
    return MeasurementService(ctx, timers), CalibrationService(ctx, timers), timers
