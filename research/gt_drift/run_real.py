"""Real-data run on the UCI Gas Turbine CO and NOx Emission data set (36,733 hourly records, 2011-2015; CC BY 4.0).
Usage: python -m research.gt_drift.run_real <folder with gt_2011.csv .. gt_2015.csv> [out.json]
Model: gradient boosting trained on 2011-2012; calibration residuals from 2013; test on 2014-2015 (chronological)."""
import sys, json, numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from research.gt_drift.aci import interval_series

FEATURES = ["AT", "AP", "AH", "AFDP", "GTEP", "TIT", "TAT", "TEY", "CDP"]


def boot_ci(miss, block=500, n=2000, seed=0):
    rng = np.random.default_rng(seed); m = len(miss); nb = int(np.ceil(m / block)); out = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, min(s + block, m)) for s in rng.integers(0, m - block, nb)])[:m]; out.append(1 - miss[idx].mean())
    return [float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))]


def main(folder, out):
    df = pd.concat([pd.read_csv(f"{folder}/gt_{y}.csv").assign(year=y) for y in range(2011, 2016)], ignore_index=True)
    res = {"rows": int(len(df)), "rows_per_year": {int(k): int(v) for k, v in df.groupby("year").size().items()}, "alpha": 0.1}
    tr, cal, te = df[df.year <= 2012], df[df.year == 2013], df[df.year >= 2014]
    for tgt in ("NOX", "CO"):
        r = {}
        for mname, model in (("gbm", HistGradientBoostingRegressor(random_state=0)), ("ridge", Ridge(alpha=1.0))):
            model.fit(tr[FEATURES], tr[tgt]); rows = pd.concat([cal, te]); y = rows[tgt].values; p = model.predict(rows[FEATURES]); yr = rows.year.values[len(cal):]
            e = np.abs(y - p); mm = {"rmse_2011_12": float(np.sqrt(np.mean((tr[tgt].values - model.predict(tr[FEATURES])) ** 2))), "rmse_2013": float(np.sqrt(np.mean(e[:len(cal)] ** 2))),
                  "rmse_2014": float(np.sqrt(np.mean(e[len(cal):][yr == 2014] ** 2))), "rmse_2015": float(np.sqrt(np.mean(e[len(cal):][yr == 2015] ** 2)))}
            for name, kw in (("fixed", {"mode": "fixed"}), ("aci_g0.005", {"mode": "aci", "gamma": 0.005}), ("aci_g0.01", {"mode": "aci", "gamma": 0.01}), ("aci_g0.02", {"mode": "aci", "gamma": 0.02}),
                             ("sliding_1000", {"mode": "sliding", "window": 1000})):
                half, miss = interval_series(y, p, len(cal), **kw); cov = 1 - miss
                mm[name] = {"coverage": float(cov.mean()), "ci95": boot_ci(miss), "mean_width": float(2 * half[np.isfinite(half)].mean()), "cov_2014": float(cov[yr == 2014].mean()), "cov_2015": float(cov[yr == 2015].mean()),
                            "worst_month_cov": float(min(cov[i:i + 720].mean() for i in range(0, len(cov) - 719, 720)))}
            r[mname] = mm
        res[tgt] = r
        print(tgt, json.dumps({k: (v if not isinstance(v, dict) else {a: b for a, b in v.items() if a in ("coverage", "mean_width")}) for k, v in r["gbm"].items()}))
    json.dump(res, open(out, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "research/gt_drift/results_real.json")
