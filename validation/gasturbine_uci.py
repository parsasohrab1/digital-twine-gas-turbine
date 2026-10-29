"""Gas-turbine twin on real sensor data (UCI 551: 36,733 hourly rows, 2011-2015, one real plant).

The product's real-time-monitoring family is a random forest + isolation forest (backend/ml/rtm_module.py, artifacts/rtm_random_forest.joblib).
Its feature schema (20 columns of its synthetic MASTER_DATASET) does not match this dataset, so the algorithm family is retrained on the UCI schema.
Task A (performance model): predict turbine energy yield TEY from the other 8 sensors; train 2011-2014, test 2015 (temporal split). Baselines: persistence mean, linear regression.
Task B (anomaly detector): IsolationForest fitted on 2011-2013; flagged rate on 2014 and 2015 and agreement with large TEY residuals of task A.
No failure labels exist in the data, so detection accuracy cannot be measured; this is stated in the result.
"""
import glob, json, sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
from sklearn.ensemble import RandomForestRegressor, IsolationForest
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score, mean_absolute_error
from sklearn.preprocessing import StandardScaler

frames = []
for f in sorted(glob.glob(sys.argv[1] + "/gt_*.csv")):
    d = pd.read_csv(f); d["year"] = int(Path(f).stem[-4:]); frames.append(d)
df = pd.concat(frames, ignore_index=True)
feats = ["AT", "AP", "AH", "AFDP", "GTEP", "TIT", "TAT", "CDP"]
tr, te = df[df.year <= 2014], df[df.year == 2015]
rf = RandomForestRegressor(n_estimators=300, random_state=0, n_jobs=-1).fit(tr[feats], tr["TEY"])
lr = LinearRegression().fit(tr[feats], tr["TEY"])
p_rf, p_lr = rf.predict(te[feats]), lr.predict(te[feats])
a = {"rows_total": int(len(df)), "train_rows": int(len(tr)), "test_rows_2015": int(len(te)),
     "RF_R2": round(r2_score(te.TEY, p_rf), 4), "RF_MAE": round(mean_absolute_error(te.TEY, p_rf), 3),
     "linear_R2": round(r2_score(te.TEY, p_lr), 4), "linear_MAE": round(mean_absolute_error(te.TEY, p_lr), 3),
     "mean_baseline_MAE": round(mean_absolute_error(te.TEY, np.full(len(te), tr.TEY.mean())), 3)}
sc = StandardScaler().fit(df[df.year <= 2013][feats])
iso = IsolationForest(n_estimators=300, contamination=0.01, random_state=0).fit(sc.transform(df[df.year <= 2013][feats]))
flag = lambda d: iso.predict(sc.transform(d[feats])) == -1
f14, f15 = flag(df[df.year == 2014]), flag(te)
res15 = np.abs(te.TEY.values - p_rf); big = res15 > np.quantile(res15, 0.99)
b = {"contamination_fit": 0.01, "flagged_2014": round(float(f14.mean()), 4), "flagged_2015": round(float(f15.mean()), 4),
     "overlap_with_top1pct_residuals_2015": round(float((f15 & big).sum() / max(big.sum(), 1)), 3)}
out = {"dataset": "UCI Gas Turbine CO and NOx Emission (551)", "performance_model": a, "anomaly": b,
       "note": "no failure labels: detection accuracy not measured"}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1), encoding="utf-8"); print(json.dumps(out, indent=1))
