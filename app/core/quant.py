"""Linear calibration and quantification on one colour channel.

Model: intensity = slope * C + intercept, so C = (intensity - intercept) / slope.
C is on the curve basis (the concentration of the 1 mL standard that was
added). The reported sample concentration is C * dilution * basis_factor.

No Qt, camera, or GPIO imports here, so the module runs on any laptop.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import Enum

import numpy as np

MG_DL_PER_MM = 11.312  # creatinine, 113.12 g/mol

MIN_POINTS = 5
MIN_BLANKS = 10
MIN_R2 = 0.99


@dataclass(frozen=True)
class Calibration:
    slope: float        # count per mM
    intercept: float    # count
    r2: float
    s_yx: float         # residual standard deviation (count)
    n: int              # number of standard points
    x_mean: float
    sxx: float
    x_min: float        # standard range (mM)
    x_max: float
    sd_blank: float     # SD of the blank replicates (count)

    @property
    def lod(self) -> float:
        return 3 * self.sd_blank / abs(self.slope)

    @property
    def loq(self) -> float:
        return 10 * self.sd_blank / abs(self.slope)

    def to_dict(self) -> dict:
        return asdict(self)


def fit(conc_mM, intensity, blank_intensity) -> Calibration:
    x, y = np.asarray(conc_mM, float), np.asarray(intensity, float)
    b = np.asarray(blank_intensity, float)
    if len(x) != len(y):
        raise ValueError("Concentration and intensity lists differ in length")
    if len(x) < MIN_POINTS or np.ptp(x) == 0:
        raise ValueError(f"Need at least {MIN_POINTS} standards with different concentrations")
    if len(b) < 2:
        raise ValueError("Need at least 2 blank replicates for a standard deviation")
    sxx = float(((x - x.mean()) ** 2).sum())
    slope = float(((x - x.mean()) * (y - y.mean())).sum() / sxx)
    if slope == 0:
        raise ValueError("Slope is zero, the channel does not respond to concentration")
    intercept = float(y.mean() - slope * x.mean())
    sse = float(((y - (slope * x + intercept)) ** 2).sum())
    sst = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - sse / sst if sst > 0 else 0.0
    return Calibration(
        slope=slope, intercept=intercept, r2=r2,
        s_yx=(sse / (len(x) - 2)) ** 0.5, n=len(x),
        x_mean=float(x.mean()), sxx=sxx,
        x_min=float(x.min()), x_max=float(x.max()),
        sd_blank=float(np.std(b, ddof=1)),
    )


def activation_problems(cal: Calibration | None, n_blanks: int) -> list[str]:
    """Reasons a calibration may not be activated (empty list = allowed).

    Returns message keys; the UI translates them.
    """
    problems = []
    if cal is None or cal.n < MIN_POINTS:
        problems.append("cal_need_points")
    if n_blanks < MIN_BLANKS:
        problems.append("cal_need_blanks")
    if cal is not None and cal.r2 < MIN_R2:
        problems.append("cal_low_r2")
    return problems


class Status(str, Enum):
    OK = "ok"
    BELOW_LOD = "below_lod"      # show "< LoD", not a number
    BELOW_LOQ = "below_loq"      # show the number labelled "estimate"
    ABOVE_RANGE = "above_range"  # show "> upper limit", ask for more dilution


@dataclass(frozen=True)
class Result:
    curve_mM: float    # concentration on the curve basis
    sample_mM: float   # after basis factor and dilution
    u_mM: float        # standard uncertainty of sample_mM
    status: Status


def quantify(cal: Calibration, photos, dilution=1.0, basis_factor=1.0,
             n_cuvettes=1) -> Result:
    """photos: intensity of each photo. n_cuvettes: cuvettes prepared separately."""
    y = np.asarray(photos, float)
    if y.size == 0:
        raise ValueError("No photo intensities")
    if dilution < 1:
        raise ValueError("Dilution factor must be 1 or more")
    x = (float(y.mean()) - cal.intercept) / cal.slope
    u = cal.s_yx / abs(cal.slope) * (
        1 / n_cuvettes + 1 / cal.n + (x - cal.x_mean) ** 2 / cal.sxx) ** 0.5
    if x < cal.lod:
        status = Status.BELOW_LOD
    elif x > cal.x_max:
        status = Status.ABOVE_RANGE
    elif x < cal.loq:
        status = Status.BELOW_LOQ
    else:
        status = Status.OK
    k = dilution * basis_factor
    return Result(x, x * k, u * k, status)


# Paper values (Saputra et al. 2025, Fig. 10c). Used only by the simulator
# and the tests; never for real samples.
PAPER_STANDARDS_MM = (0.0, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
PAPER_CURVES = {
    "R": (-76.091, 201.27, 0.9955),
    "G": (23.545, 25.727, 0.9835),
    "B": (11.591, 97.591, 0.9825),
}
PAPER_LOD_MM = 0.016
PAPER_LOQ_MM = 0.053


def paper_residual_sd(channel: str) -> float:
    """Residual SD (count) implied by the paper's slope and R2 for 12 standards."""
    slope, _, r2 = PAPER_CURVES[channel]
    x = np.asarray(PAPER_STANDARDS_MM)
    sxx = float(((x - x.mean()) ** 2).sum())
    sse = slope ** 2 * sxx * (1 / r2 - 1)
    return (sse / (len(x) - 2)) ** 0.5
