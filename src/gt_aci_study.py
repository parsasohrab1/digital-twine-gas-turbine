"""Fixed split-conformal vs adaptive conformal inference (ACI) for NOx on the UCI gas-turbine data.

Design follows Manuscript.docx: fit on the first 70% of 2011, calibrate on the rest of 2011,
test stream = 2012..2015 in time order, nominal coverage 0.90, ridge + gradient boosting.
Run:  python src/gt_aci_study.py        (writes outputs/results.json, outputs/results.md)
"""
import bisect
import hashlib
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "data" / "gas+turbine+co+and+nox+emission+data+set.zip"
OUT = ROOT / "outputs"
FEATURES = ["AT", "AP", "AH", "AFDP", "GTEP", "TIT", "TAT", "TEY", "CDP"]
TARGET = "NOX"
YEARS = [2011, 2012, 2013, 2014, 2015]
ALPHA = 0.10
STEPS = [0.001, 0.005, 0.02]
LABEL_SHARES = [1.0, 0.20, 0.05, 0.01]
LABEL_SEEDS = 10
EXPECTED_ROWS = {2011: 7411, 2012: 7628, 2013: 7152, 2014: 7158, 2015: 7384}  # per manuscript


def load():
    frames = []
    with zipfile.ZipFile(ZIP) as z:
        for y in YEARS:
            df = pd.read_csv(io.BytesIO(z.read(f"gt_{y}.csv")))
            df["year"] = y
            frames.append(df)
    return pd.concat(frames, ignore_index=True)


def validate(df):
    rep = {
        "rows_total": int(len(df)),
        "rows_per_year": {int(k): int(v) for k, v in df.groupby("year").size().items()},
        "expected_rows_per_year": EXPECTED_ROWS,
        "missing_values": {c: int(df[c].isna().sum()) for c in FEATURES + ["CO", TARGET]},
        "duplicate_rows": int(df.duplicated(subset=FEATURES + ["CO", TARGET]).sum()),
        "units": {"AT": "deg C", "AP": "mbar", "AH": "%", "AFDP": "mbar", "GTEP": "mbar", "TIT": "deg C",
                  "TAT": "deg C", "TEY": "MWh", "CDP": "mbar", "CO": "mg/m3", "NOX": "mg/m3"},
        "describe": {c: {k: float(v) for k, v in df[c].describe().items()} for c in FEATURES + ["CO", TARGET]},
        "nox_mean_by_year": {int(k): float(v) for k, v in df.groupby("year")[TARGET].mean().items()},
        "feature_mean_by_year": {c: {int(k): float(v) for k, v in df.groupby("year")[c].mean().items()}
                                 for c in FEATURES},
    }
    assert rep["rows_total"] == 36733, rep["rows_total"]
    assert rep["rows_per_year"] == EXPECTED_ROWS, rep["rows_per_year"]
    assert sum(rep["missing_values"].values()) == 0
    return rep


def conf_k(n, level):
    return math.ceil((n + 1) * level)


def fixed_quantile(scores, level=1 - ALPHA):
    n = len(scores)
    return float(np.sort(scores)[min(conf_k(n, level), n) - 1])


def aci(pred, y, cal_scores, g, label_mask=None):
    """ACI over the test stream. label_mask[t] False => no label revealed after step t
    (the working level and the score store are then left unchanged)."""
    T = len(y)
    store = sorted(cal_scores.tolist())
    a = ALPHA
    covered = np.zeros(T, bool)
    width = np.zeros(T)
    for t in range(T):
        n = len(store)
        k = conf_k(n, 1 - a)
        if k > n:
            q = math.inf
        elif k < 1:
            q = 0.0
        else:
            q = store[k - 1]
        res = abs(y[t] - pred[t])
        covered[t] = res <= q
        width[t] = 2 * q
        if label_mask is None or label_mask[t]:
            a = a + g * (ALPHA - (0.0 if covered[t] else 1.0))
            bisect.insort(store, res)
    return covered, width


def summarize(covered, width, years):
    fin = np.isfinite(width)
    return {
        "coverage": float(covered.mean()),
        "median_width": float(np.median(width)),
        "mean_width_finite": float(width[fin].mean()),
        "share_infinite_intervals": float((~fin).mean()),
        "by_year": {int(y): float(covered[years == y].mean()) for y in sorted(set(years))},
    }


def main():
    df = load()
    result = {"data_validation": validate(df), "zip_sha256": hashlib.sha256(ZIP.read_bytes()).hexdigest()}
    d11 = df[df.year == 2011]
    n_fit = int(0.7 * len(d11))
    fit, cal = d11.iloc[:n_fit], d11.iloc[n_fit:]
    test = df[df.year > 2011]
    result["split"] = {"fit": len(fit), "calibration": len(cal), "test": len(test)}
    Xf, yf = fit[FEATURES].values, fit[TARGET].values
    Xc, yc = cal[FEATURES].values, cal[TARGET].values
    Xt, yt = test[FEATURES].values, test[TARGET].values
    years = test.year.values

    models = {"ridge": make_pipeline(StandardScaler(), Ridge(alpha=1.0)),
              "boosting": GradientBoostingRegressor(n_estimators=200, max_depth=3, random_state=0)}
    result["models"] = {}
    for name, m in models.items():
        m.fit(Xf, yf)
        pc, pt = m.predict(Xc), m.predict(Xt)
        sc = np.abs(yc - pc)
        r = {"rmse_fit": float(np.sqrt(np.mean((yf - m.predict(Xf)) ** 2))),
             "rmse_calibration": float(np.sqrt(np.mean((yc - pc) ** 2))),
             "rmse_test": float(np.sqrt(np.mean((yt - pt) ** 2))),
             "rmse_test_by_year": {int(y): float(np.sqrt(np.mean((yt[years == y] - pt[years == y]) ** 2)))
                                   for y in sorted(set(years))}}
        q = fixed_quantile(sc)
        r["fixed"] = summarize(np.abs(yt - pt) <= q, np.full(len(yt), 2 * q), years)
        for g in STEPS:
            c, w = aci(pt, yt, sc, g)
            r[f"aci_g{g}"] = summarize(c, w, years)
        sweep = {}
        for p in LABEL_SHARES:
            rows = []
            for s in range(LABEL_SEEDS if p < 1 else 1):
                mask = None if p == 1 else np.random.default_rng(s).random(len(yt)) < p
                c, w = aci(pt, yt, sc, 0.005, mask)
                rows.append(summarize(c, w, years))
            sweep[str(p)] = {
                "n_seeds": len(rows),
                "coverage_mean": float(np.mean([x["coverage"] for x in rows])),
                "coverage_min": float(np.min([x["coverage"] for x in rows])),
                "coverage_max": float(np.max([x["coverage"] for x in rows])),
                "coverage_2015_mean": float(np.mean([x["by_year"][2015] for x in rows])),
                "median_width_mean": float(np.mean([x["median_width"] for x in rows])),
                "share_infinite_mean": float(np.mean([x["share_infinite_intervals"] for x in rows])),
            }
        r["label_share_sweep_g0.005"] = sweep
        result["models"][name] = r

    OUT.mkdir(exist_ok=True)
    (OUT / "results.json").write_text(json.dumps(result, indent=2))
    write_md(result)
    print((OUT / "results.md").read_text())


def write_md(res):
    L = ["# Gas turbine NOx: fixed conformal vs ACI (measured by src/gt_aci_study.py)", "",
         f"Split fit/cal/test = {res['split']['fit']}/{res['split']['calibration']}/{res['split']['test']}; nominal 0.90.", "",
         "| Model and method | Coverage | Median width | 2012 | 2013 | 2014 | 2015 |", "|---|---|---|---|---|---|---|"]
    for name, r in res["models"].items():
        for key, lab in [("fixed", "fixed")] + [(f"aci_g{g}", f"ACI g = {g}") for g in STEPS]:
            s = r[key]
            by = s["by_year"]
            L.append(f"| {name}, {lab} | {s['coverage']:.3f} | {s['median_width']:.1f} | "
                     + " | ".join(f"{by[y]:.3f}" for y in (2012, 2013, 2014, 2015)) + " |")
    L += ["", "RMSE (mg/m3): " + "; ".join(
        f"{n}: fit {r['rmse_fit']:.2f}, calibration {r['rmse_calibration']:.2f}, test {r['rmse_test']:.2f}"
        for n, r in res["models"].items()), "",
        "## Label-share sweep (ACI, g = 0.005; labels revealed at random with share p)", "",
        "| Model | p | coverage mean (min-max over seeds) | coverage 2015 | median width | share infinite |",
        "|---|---|---|---|---|---|"]
    for n, r in res["models"].items():
        for p, s in r["label_share_sweep_g0.005"].items():
            L.append(f"| {n} | {p} | {s['coverage_mean']:.3f} ({s['coverage_min']:.3f}-{s['coverage_max']:.3f}) | "
                     f"{s['coverage_2015_mean']:.3f} | {s['median_width_mean']:.1f} | {s['share_infinite_mean']:.3f} |")
    (OUT / "results.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    sys.exit(main())
