import numpy as np
import pytest

from app import config
from app.core import qc, roi
from app.core.profile import from_config, profile_hash, round_exposure
from app.storage import png


def frame(rgb=(200, 30, 100), size=(60, 80)):
    img = np.zeros((*size, 3), np.uint8)
    img[:] = rgb
    return img


def test_roi_stats_keeps_channel_order():
    stats = roi.roi_stats(frame((201, 26, 98)), (10, 10, 20, 20))
    assert stats["mean"] == pytest.approx([201, 26, 98])
    swapped = roi.roi_stats(frame((98, 26, 201)), (10, 10, 20, 20))
    # a swapped R/B order must be visible, otherwise the R curve would read as B
    assert swapped["mean"][0] != stats["mean"][0]


@pytest.mark.parametrize("r", [(-1, 0, 5, 5), (0, 0, 0, 5), (70, 50, 20, 20), (0, 0, 81, 1)])
def test_roi_outside_image_raises(r):
    with pytest.raises(ValueError):
        roi.roi_stats(frame(), r)


def test_saturation_and_histogram():
    img = frame()
    img[10:12, 10:30] = 255
    stats = roi.roi_stats(img, (10, 10, 20, 20))
    assert stats["saturated"] == pytest.approx(0.1)
    assert roi.histogram(img, (10, 10, 20, 20)).shape == (3, 64)


def photo(rgb, ref=(232, 232, 228), sd=1.0, sat=0.0):
    return qc.PhotoStats(sample={"mean": np.array(rgb, float), "sd": np.array([sd] * 3),
                                 "saturated": sat, "dark": 0.0},
                         reference={"mean": np.array(ref, float), "sd": np.zeros(3),
                                    "saturated": 0.0, "dark": 0.0},
                         exposure_us=20000, gain=1.0)


def test_qc_pass_and_each_failure():
    lim = qc.QcLimits()
    good = [photo((150, 40, 105)), photo((150.2, 40, 105)), photo((149.9, 40, 105))]
    assert qc.evaluate(good, lim, empty_rgb=(30, 30, 33)).passed
    assert qc.evaluate(good, lim, empty_rgb=(150, 40, 105)).first_failure() == "qc_presence"
    sat = [photo((150, 40, 105), sat=0.01)] * 3
    assert qc.evaluate(sat, lim).first_failure() == "qc_saturated"
    bubbly = [photo((150, 40, 105), sd=12)] * 3
    assert qc.evaluate(bubbly, lim).first_failure() == "qc_uniformity"
    shaky = [photo((150, 40, 105)), photo((153, 40, 105)), photo((148, 40, 105))]
    assert qc.evaluate(shaky, lim).first_failure() == "qc_repeat"


def test_qc_drift_levels():
    lim = qc.QcLimits()
    photos = [photo((150, 40, 105), ref=(230, 232, 228))] * 3
    drift = {c.key: c.state for c in qc.evaluate(photos, lim, calibration_ref=(232, 232, 228)).checks}
    assert drift["qc_drift"] == qc.WARN
    rep = qc.evaluate(photos, lim, calibration_ref=(236, 232, 228))
    assert rep.hold and not rep.passed


def test_metadata_tolerance():
    lim = qc.QcLimits()
    prof = {"exposure_us": 20000, "gain": 1.0}
    assert qc.metadata_ok(20150, 1.0, prof, lim)
    assert not qc.metadata_ok(21000, 1.0, prof, lim)
    assert not qc.metadata_ok(20000, 1.2, prof, lim)


def test_timing_check():
    lim = qc.QcLimits()
    assert qc.timing_check(1250, 1200, lim, False).state == qc.PASS
    assert qc.timing_check(600, 1200, lim, True).key == "qc_timing_early"
    assert qc.timing_check(2000, 1200, lim, False).key == "qc_timing_late"


def test_lamp_state():
    rule = qc.StabilityRule()
    steady = [(t * 0.5, 232.0 + (0.1 if t % 2 else -0.1)) for t in range(80)]
    assert qc.lamp_state(steady, 0.0, 39.5, rule)[0] == "stable"
    assert qc.lamp_state(steady[:20], 0.0, 9.5, rule)[0] == "warming"
    noisy = [(t * 0.5, 232.0 + (2 if t % 2 else -2)) for t in range(260)]
    assert qc.lamp_state(noisy, 0.0, 60.0, rule)[0] == "unstable"
    assert qc.lamp_state(noisy, 0.0, 129.5, rule)[0] == "timeout"


def test_profile_hash_changes_with_any_setting():
    prof = from_config(config.load())
    h = profile_hash(prof)
    assert profile_hash(dict(prof)) == h
    for key, value in (("exposure_us", 22500), ("roi_sample", [0, 0, 10, 10]),
                       ("led_brightness", 200), ("lens_position", 10.0)):
        assert profile_hash({**prof, key: value}) != h


def test_round_exposure():
    assert round_exposure(20370) == 20000
    assert round_exposure(21300) == 22500
    assert round_exposure(100) == 2500


def test_png_roundtrip(tmp_path):
    rng = np.random.default_rng(0)
    img = rng.integers(0, 256, (37, 53, 3), dtype=np.uint8)
    png.write(tmp_path / "a.png", img)
    assert np.array_equal(png.read(tmp_path / "a.png"), img)
    assert not (tmp_path / "a.png.tmp").exists()
