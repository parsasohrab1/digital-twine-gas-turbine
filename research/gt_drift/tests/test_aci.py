"""Tests on SYNTHETIC streams (generated here); they check the logic, they are not results."""
import numpy as np
from research.gt_drift import aci


def stream(n=4000, drift=True, seed=0):
    rng = np.random.default_rng(seed); scale = np.linspace(1, 4, n) if drift else np.ones(n)
    return rng.standard_normal(n) * scale, np.zeros(n)


def test_fixed_coverage_is_nominal_without_drift():
    y, p = stream(drift=False); c, _ = aci.fixed_interval_coverage(y, p, 1000); assert abs(c - 0.9) < 0.03


def test_fixed_coverage_falls_under_drift_and_aci_recovers_it():
    y, p = stream(drift=True); cf, wf = aci.fixed_interval_coverage(y, p, 1000); ca, wa = aci.aci_coverage(y, p, 1000)
    assert cf < 0.75 and abs(ca - 0.9) < 0.05 and wa > wf


def test_interval_series_modes_on_synthetic_drift():
    """SYNTHETIC stream with growing noise: fixed under-covers, ACI and sliding recalibration come closer to nominal."""
    y, p = stream(drift=True)
    cov = {m: 1 - aci.interval_series(y, p, 1000, mode=m)[1].mean() for m in ("fixed", "aci", "sliding")}
    assert cov["fixed"] < 0.75 and abs(cov["aci"] - 0.9) < 0.05 and cov["sliding"] > cov["fixed"]


def test_interval_series_matches_aci_coverage():
    y, p = stream(drift=True); c, _ = aci.aci_coverage(y, p, 1000)
    assert abs((1 - aci.interval_series(y, p, 1000, mode="aci")[1].mean()) - c) < 1e-9
