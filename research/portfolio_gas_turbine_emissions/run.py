"""Chronological, real-sensor gas turbine emissions soft-sensor benchmark (UCI 551).

Not a fault prognosis or a control model.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor, ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HASHES = {
    2011:"d87ceef9aa59533cc7d924d10de241b1b06ecd11f9b26bab59191ea0f8a76b9a",
    2012:"be54b9d0e1a7de40c55d32fa489e75de892b000c066b5a09f09a19124ee29100",
    2013:"13c437bb440ec2045bd12057e6654c41dd4107a661eac16ba2e878e897a08f9e",
    2014:"c2a03c92c9c3207aad0c6be7de8d9b5b4bfa4720ad0efb2c1f21b6cec4d3f3fa",
    2015:"9b08f35fde0d4b138232a605db4093c2b8bf9d6757e6f1fbd9534ad616c13591",
}
FEATURES = ["AT","AP","AH","AFDP","GTEP","TIT","TAT","TEY","CDP"]
TARGETS = ("CO","NOX")


def load(root):
    years = []
    for year,sha in HASHES.items():
        p = root/f"gt_{year}.csv"
        if hashlib.sha256(p.read_bytes()).hexdigest()!=sha:
            raise ValueError(f"{year} hash mismatch")
        d = pd.read_csv(p)
        if set(d.columns)!=set(FEATURES+list(TARGETS)) or d.isna().any().any():
            raise ValueError(f"{year} schema or missing values")
        d["year"] = year
        years.append(d)
    all_data = pd.concat(years,ignore_index=True)
    if len(all_data)!=36733:
        raise ValueError("unexpected number of measurements")
    return all_data


def models():
    return {
        "ridge":make_pipeline(StandardScaler(),Ridge(alpha=10)),
        "hist_gradient_boosting":HistGradientBoostingRegressor(max_iter=180,max_leaf_nodes=15,min_samples_leaf=20,random_state=42),
        "extra_trees":ExtraTreesRegressor(n_estimators=100,min_samples_leaf=5,n_jobs=2,random_state=42),
    }


def score(y,p):
    y,p=np.asarray(y),np.asarray(p)
    e=p-y
    r2=1-float(np.sum(e**2))/float(np.sum((y-y.mean())**2))
    return {"mae_mg_m3":float(np.mean(abs(e))),"rmse_mg_m3":float(np.sqrt(np.mean(e**2))),"r2":r2,"bias_mg_m3":float(e.mean())}


def evaluate(d,target,out):
    tr,va,ca,te=d[d.year<=2012],d[d.year==2013],d[d.year==2014],d[d.year==2015]
    val={"median":score(va[target],np.repeat(float(tr[target].median()),len(va)))}
    for name,m in models().items():
        m.fit(tr[FEATURES],tr[target])
        val[name]=score(va[target],np.maximum(0,m.predict(va[FEATURES])))
    winner=min(val,key=lambda k:val[k]["mae_mg_m3"])
    full=pd.concat([tr,va])
    fitted=models()
    for name,m in fitted.items():
        m.fit(full[FEATURES],full[target])
        joblib.dump({"model":m,"features":FEATURES,"target":target,"trained_through_year":2013,"research_only":True},out/f"{target}_{name}.joblib")
    median=float(full[target].median())
    pp={"median":np.repeat(median,len(te))}
    pp.update({name:np.maximum(0,m.predict(te[FEATURES])) for name,m in fitted.items()})
    cal=np.repeat(median,len(ca)) if winner=="median" else np.maximum(0,fitted[winner].predict(ca[FEATURES]))
    errors=np.sort(abs(cal-ca[target].to_numpy()))
    q=float(errors[min(len(errors),math.ceil((len(errors)+1)*.95))-1])
    y=te[target].to_numpy()
    p=pp[winner]
    # High concentration (not a regulatory threshold) fixed from training+validation.
    high=float(full[target].quantile(.9))
    actual,alarm=y>=high,p>=high
    tp,fp,fn=int((actual&alarm).sum()),int((~actual&alarm).sum()),int((actual&~alarm).sum())
    return {"selected_model_on_2013_validation":winner,"validation":val,
            "test_2015":{name:score(y,pred) for name,pred in pp.items()},
            "empirical_interval":{"nominal":.95,"coverage_2015":float(np.mean(abs(y-p)<=q)),"half_width_mg_m3":q,"note":"No guaranteed validity under temporal drift"},
            "high_concentration_screen":{"threshold_mg_m3":high,"tp":tp,"fp":fp,"fn":fn,"precision":tp/(tp+fp) if tp+fp else None,"recall":tp/(tp+fn) if tp+fn else None}}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("data",type=Path)
    ap.add_argument("--out",type=Path)
    args=ap.parse_args()
    d=load(args.data)
    out=args.out or args.data.parent/"model_outputs"
    out.mkdir(parents=True,exist_ok=True)
    result={"source":"UCI Gas Turbine CO and NOx Emission Data Set 551, official 5 yearly CSVs",
            "sha256_by_year":HASHES,"n":len(d),"rows_by_year":{str(k):int(v) for k,v in d.year.value_counts().sort_index().items()},
            "features":FEATURES,"protocol":"2011-2012 train; 2013 selection; refit 2011-2013; 2014 calibration; 2015 untouched holdout. Both contemporaneous emissions excluded from model features. No timestamp within year claimed.",
            "targets":{target:evaluate(d,target,out) for target in TARGETS},
            "runtime":{"sklearn":sklearn.__version__,"numpy":np.__version__,"pandas":pd.__version__},
            "limits":"One plant, current-sensor soft estimation (not future emissions forecasting), no regulatory compliance inference, labels for failure/RUL and target-plant historian absent; no TRL5 claim."}
    (out/"results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,indent=2,allow_nan=False))


if __name__=="__main__":
    main()
