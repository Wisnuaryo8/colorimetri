"""End-to-end workflow on the simulator: setup, calibration, samples, failures."""
import time

import pytest

from app.hardware.base import CameraError
from app.storage import export
from app.workflow import setup
from app.workflow.calibration import PAPER_TEMPLATE
from app.workflow.incubation import INCUBATING, READY, TimerBook


def do_setup(ctx):
    params = dict(ctx.profile()["params"])
    ctx.rig.light_on()
    ctx.clock.sleep(40)
    ctx.rig.remove_cuvette()
    params["empty_rgb"] = setup.record_empty(ctx, params)
    return ctx.save_profile(params, "test setup")


def calibrate(ctx, meas, cal):
    sid = cal.start("A-07", "Dewi", PAPER_TEMPLATE)
    for run in ctx.db.session_runs(sid):
        meas.start_incubation(run["id"])
        ctx.rig.place_cuvette(run)
        shots = cal.n_blanks if run["kind"] == "blank" else 1
        for _ in range(shots):
            res = cal.capture(run["id"])
            assert res["ok"], res
    return sid


def test_full_flow(ctx, services, tmp_path):
    meas, cal, _ = services
    ok, problem = meas.can_measure()
    assert not ok and problem == "no_calibration"

    do_setup(ctx)
    sid = calibrate(ctx, meas, cal)
    curve, problems = cal.fit(sid)
    assert problems == []
    assert curve.slope == pytest.approx(-76.091, rel=0.06)
    assert curve.r2 > 0.99
    assert 0.005 < curve.lod < 0.05
    cid = cal.activate(sid)
    assert ctx.db.active_calibration()["id"] == cid
    assert meas.can_measure() == (True, None)

    ctx.rig.world.next_sample_mM = 0.5           # on the curve basis
    run_id = meas.new_sample(meas.next_code(), 20, "Dewi", None)
    assert ctx.db.run(run_id)["label"] == "U-001"
    meas.start_prereaction(run_id)
    meas.skip_timer(run_id)
    ctx.rig.place_cuvette(ctx.db.run(run_id))
    assert meas.capture(run_id)["ok"]
    run = ctx.db.run(run_id)
    assert run["status"] == "ok"
    assert run["sample_mM"] == pytest.approx(10.0, abs=3.5)
    assert run["u_mM"] == pytest.approx(1.0, abs=0.3)
    assert "qc_timing_early" in run["qc"]["warnings"]
    assert len(ctx.db.captures(run_id)) == 3
    assert (ctx.data_dir / ctx.db.captures(run_id)[0]["image_path"]).exists()

    again = meas.repeat(run_id, same_cuvette=True)
    assert ctx.db.run(again)["repeat_of"] == run_id
    assert ctx.db.run(run_id)["sample_mM"] == run["sample_mM"]  # never overwritten

    usb = tmp_path / "usb"
    usb.mkdir()
    out = export.export(ctx.db, ctx.data_dir, usb, ctx.db.sample_history())
    lines = (out / "results.csv").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and lines[1].split(",")[1] == "U-001"
    assert len(list((out / "images").glob("*.png"))) == 3
    assert (out / "calibrations.csv").exists()
    assert not list(usb.glob(".*partial"))


def _measure(ctx, meas, conc=0.8):
    ctx.rig.world.next_sample_mM = conc
    rid = meas.new_sample(meas.next_code(), 1, None, None)
    meas.skip_timer(rid)
    ctx.rig.place_cuvette(ctx.db.run(rid))
    return rid, meas.capture(rid)


def test_failures_are_reported(ctx, services):
    meas, cal, _ = services
    do_setup(ctx)
    cal.activate(calibrate(ctx, meas, cal))

    for failure, reason in (("bubble", "qc_uniformity"), ("saturated", "qc_saturated"),
                            ("empty", "qc_presence")):
        ctx.rig.world.set_failure(failure, True)
        rid, res = _measure(ctx, meas)
        ctx.rig.world.set_failure(failure, False)
        assert not res["ok"] and res["reason"] == reason, (failure, res.get("reason"))
        run = ctx.db.run(rid)
        assert run["status"] is None and run["qc"]["attempts"][0]["reason"] == reason
        ctx.rig.place_cuvette(run)
        assert meas.capture(rid)["ok"], "retry after fixing the cuvette should pass"

    ctx.rig.world.set_failure("drift", True)
    ctx.clock.sleep(60)
    rid, res = _measure(ctx, meas)
    assert res["ok"] and ctx.db.run(rid)["status"] == "qc_hold"
    assert ctx.db.run(rid)["sample_mM"] is None
    ctx.rig.world.set_failure("drift", False)

    ctx.rig.world.set_failure("camera", True)
    with pytest.raises(CameraError):
        _measure(ctx, meas)


def test_profile_change_invalidates_calibration(ctx, services):
    meas, cal, _ = services
    prof = do_setup(ctx)
    cal.activate(calibrate(ctx, meas, cal))
    params = dict(prof["params"])
    params["roi_sample"] = [270, 180, 40, 90]
    ctx.save_profile(params, "moved ROI")
    assert meas.can_measure() == (False, "calibration_profile_changed")


def test_calibration_rules(ctx, services):
    meas, cal, _ = services
    with pytest.raises(ValueError):
        cal.start("A-07", None, [0, 0.5, 1.0])
    with pytest.raises(ValueError):
        cal.start("  ", None, PAPER_TEMPLATE)
    sid = cal.start("B-01", None, [0, 0.4, 0.8, 1.2, 1.6, 2.0])
    std = [r for r in ctx.db.session_runs(sid) if r["kind"] == "standard"]
    assert cal.capture(std[0]["id"])["reason"] == "qc_lamp"   # lamp still off
    ctx.rig.light_on()
    ctx.clock.sleep(40)
    for r in std:
        ctx.rig.place_cuvette(r)
        assert cal.capture(r["id"])["ok"]
    _, problems = cal.fit(sid)
    assert problems == ["cal_need_blanks"]
    with pytest.raises(ValueError):
        cal.exclude(std[0]["id"], " ")
    cal.exclude(std[0]["id"], "pipetting error")
    assert len([p for p in cal.points(sid) if p["excluded"]]) == 1
    assert ctx.db.run(std[0]["id"])["excluded_reason"] == "pipetting error"
    with pytest.raises(ValueError):
        cal.activate(sid)


def test_timers_survive_restart(ctx, services):
    meas, _, timers = services
    rid = meas.new_sample("U-100", 1, None, None)
    meas.start_incubation(rid)
    assert timers.phase(ctx.db.run(rid)).name == INCUBATING
    time.sleep(1.3)  # 1200 s at simulator speed 1000
    assert timers.phase(ctx.db.run(rid)).name == READY
    fresh = TimerBook(ctx.clock, 300, 1200)
    assert fresh.phase(ctx.db.run(rid)).name == READY
