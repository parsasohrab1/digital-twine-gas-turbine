# Gas turbine NOx: drift and adaptive conformal intervals (real-data run)

```
pip install -r requirements.txt
python src/gt_aci_study.py      # ~15 s; writes outputs/results.json and outputs/results.md
```
The script reads the zip in `data/`, validates it (row counts per year, missing values, duplicates), fits ridge and
gradient boosting on the first 70% of 2011, calibrates on the rest of 2011 and streams 2012-2015 through fixed split
conformal and ACI (g = 0.001, 0.005, 0.02), plus a label-availability sweep (share of revealed labels 1, 0.2, 0.05, 0.01).
Not done (no data for it): physics-based baseline, second PEMS data set. See `outputs/results.md`.
