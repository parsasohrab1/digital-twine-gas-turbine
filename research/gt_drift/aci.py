"""Fixed split-conformal versus adaptive conformal inference (ACI, Gibbs & Candes 2021) for a stream of regression residuals."""
import numpy as np


def fixed_interval_coverage(y, pred, calib_n, alpha=0.1):
    """Quantile of |residual| on the first calib_n points, then applied unchanged. Returns (coverage on the rest, mean width)."""
    r = np.abs(np.asarray(y) - np.asarray(pred)); k = int(np.ceil((calib_n + 1) * (1 - alpha))); q = np.sort(r[:calib_n])[min(k, calib_n) - 1]
    return float((r[calib_n:] <= q).mean()), float(2 * q)


def aci_coverage(y, pred, calib_n, alpha=0.1, gamma=0.01):
    """Online level a_t updated by a_{t+1} = a_t + gamma * (alpha - err_t); the interval uses the (1 - a_t) quantile of the calibration residuals."""
    r = np.abs(np.asarray(y) - np.asarray(pred)); cal = np.sort(r[:calib_n]); a = alpha; err = []; w = []
    for x in r[calib_n:]:
        lvl = min(max(1 - a, 0.0), 1.0); q = np.quantile(cal, lvl) if lvl < 1 else np.inf if a < 0 else cal[-1]
        e = float(x > q); err.append(e); w.append(2 * q if np.isfinite(q) else np.nan); a = a + gamma * (alpha - e)
    return float(1 - np.mean(err)), float(np.nanmean(w))


def interval_series(y, pred, calib_n, alpha=0.1, mode="fixed", gamma=0.01, window=1000):
    """Per-step interval half-widths and miss indicators on points calib_n.. for three calibration modes:
    'fixed' (calibration quantile never updated), 'aci' (Gibbs and Candes 2021, calibration residuals fixed),
    'sliding' (quantile of the last `window` absolute residuals, a plain rolling recalibration baseline)."""
    r = np.abs(np.asarray(y, float) - np.asarray(pred, float)); cal = np.sort(r[:calib_n]); a = alpha; half = []; miss = []
    for t in range(calib_n, len(r)):
        if mode == "fixed":
            k = int(np.ceil((calib_n + 1) * (1 - alpha))); q = cal[min(k, calib_n) - 1]
        elif mode == "aci":
            lvl = 1 - a; q = np.inf if lvl >= 1 else (0.0 if lvl <= 0 else float(np.quantile(cal, lvl)))
        else:
            w = r[max(0, t - window):t]; k = int(np.ceil((len(w) + 1) * (1 - alpha))); q = np.sort(w)[min(k, len(w)) - 1]
        e = float(r[t] > q); half.append(q); miss.append(e)
        if mode == "aci": a = a + gamma * (alpha - e)
    return np.array(half), np.array(miss)
