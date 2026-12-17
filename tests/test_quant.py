import numpy as np
import pytest

from app.core import quant
from app.core.quant import Calibration, Status, fit, quantify


def paper_r_calibration() -> Calibration:
    """Paper R curve; sd_blank chosen so LoD and LoQ match the paper (0.016 / 0.053 mM)."""
    x = np.asarray(quant.PAPER_STANDARDS_MM)
    slope, intercept, r2 = quant.PAPER_CURVES["R"]
    return Calibration(slope=slope, intercept=intercept, r2=r2,
                       s_yx=quant.paper_residual_sd("R"), n=len(x), x_mean=float(x.mean()),
                       sxx=float(((x - x.mean()) ** 2).sum()), x_min=0.0, x_max=2.0,
                       sd_blank=0.016 * abs(slope) / 3)


@pytest.mark.parametrize("r, expected_mM, status", [
    (201.27, 0.000, Status.BELOW_LOD),
    (198.00, 0.043, Status.BELOW_LOQ),
    (182.2473, 0.250, Status.OK),
    (125.179, 1.000, Status.OK),
    (40.00, 2.119, Status.ABOVE_RANGE),
])
def test_design_doc_values(r, expected_mM, status):
    res = quantify(paper_r_calibration(), [r, r, r])
    assert res.curve_mM == pytest.approx(expected_mM, abs=5e-4)
    assert res.status is status


def test_paper_lod_loq():
    cal = paper_r_calibration()
    assert cal.lod == pytest.approx(quant.PAPER_LOD_MM, abs=1e-6)
    assert cal.loq == pytest.approx(quant.PAPER_LOQ_MM, abs=5e-4)


def test_residual_and_uncertainty_match_design_doc():
    # Section 2.2: about 3.7 count of scatter and about +-0.05 mM for one cuvette.
    assert quant.paper_residual_sd("R") == pytest.approx(3.7, abs=0.1)
    u = quantify(paper_r_calibration(), [125.179]).u_mM
    assert u == pytest.approx(0.05, abs=0.005)


def test_dilution_and_basis_scale_result_and_uncertainty():
    cal = paper_r_calibration()
    one = quantify(cal, [125.179])
    twenty = quantify(cal, [125.179], dilution=20, basis_factor=1.0)
    assert twenty.sample_mM == pytest.approx(20 * one.curve_mM)
    assert twenty.u_mM == pytest.approx(20 * one.u_mM)
    assert quantify(cal, [125.179], basis_factor=3.2).sample_mM == pytest.approx(3.2, abs=1e-3)


def test_fit_recovers_exact_line():
    slope, intercept, _ = quant.PAPER_CURVES["R"]
    x = quant.PAPER_STANDARDS_MM
    y = [slope * c + intercept for c in x]
    cal = fit(x, y, [201.0, 201.5, 200.8, 201.2])
    assert cal.slope == pytest.approx(slope)
    assert cal.intercept == pytest.approx(intercept)
    assert cal.r2 == pytest.approx(1.0)
    assert cal.n == 12 and cal.x_max == 2.0


@pytest.mark.parametrize("x", [[0, 0.5, 1, 1.5], [1, 1, 1, 1, 1]])
def test_fit_rejects_too_few_or_identical_points(x):
    with pytest.raises(ValueError):
        fit(x, [200 - 70 * v for v in x], [200, 201])


def test_quantify_rejects_bad_input():
    cal = paper_r_calibration()
    with pytest.raises(ValueError):
        quantify(cal, [])
    with pytest.raises(ValueError):
        quantify(cal, [150], dilution=0.5)


def test_activation_rules():
    cal = paper_r_calibration()
    assert quant.activation_problems(cal, 10) == []
    assert "cal_need_blanks" in quant.activation_problems(cal, 9)
    assert "cal_need_points" in quant.activation_problems(None, 10)
    low = Calibration(**{**cal.to_dict(), "r2": 0.95})
    assert "cal_low_r2" in quant.activation_problems(low, 10)
