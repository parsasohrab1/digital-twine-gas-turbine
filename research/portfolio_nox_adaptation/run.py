"""NOx drift remediation, rolling year selection and retrospective re-evaluation on previously inspected 2015."""
import argparse, json, hashlib
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor, ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HASHES = {2011:"d87ceef9aa59533cc7d924d10de241b1b06ecd11f9b26bab59191ea0f8a76b9a",2012:"be54b9d0e1a7de40c55d32fa489e75de892b000c066b5a09f09a19124ee29100",2013:"13c437bb440ec2045bd12057e6654c41dd4107a661eac16ba2e878e897a08f9e",2014:"c2a03c92c9c3207aad0c6be7de8d9b5b4bfa4720ad0efb2c1f21b6cec4d3f3fa",2015:"9b08f35fde0d4b138232a605db4093c2b8bf9d6757e6f1fbd9534ad616c13591"}
FEATURES=["AT","AP","AH","AFDP","GTEP","TIT","TAT","TEY","CDP"]
CANDIDATES=("pooled_ridge","pooled_hgb","recency_weighted_hgb","recent_only_hgb","recent_only_extra_trees")
def load(root):
    ds=[]
    for year,h in HASHES.items():
        p=root/f"gt_{year}.csv"
        if hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError(year)
        d=pd.read_csv(p);d["year"]=year;ds.append(d)
    f=pd.concat(ds,ignore_index=True);assert len(f)==36733 and not f.isna().any().any()
    return f
def new_model(name):
    if name=="pooled_ridge":return make_pipeline(StandardScaler(),Ridge(alpha=10))
    if name=="recent_only_extra_trees":return ExtraTreesRegressor(n_estimators=120,min_samples_leaf=6,random_state=42,n_jobs=2)
    return HistGradientBoostingRegressor(max_iter=180,max_leaf_nodes=15,min_samples_leaf=25,random_state=42)
def fit(name,d):
    ylast=d.year.max(); train=d[d.year==ylast] if name.startswith("recent_only") else d
    m=new_model(name)
    if name=="recency_weighted_hgb":m.fit(train[FEATURES],train.NOX,sample_weight=np.power(0.35,ylast-train.year))
    else:m.fit(train[FEATURES],train.NOX)
    return m
def score(y,p):
    y,p=np.asarray(y),np.asarray(p);e=p-y
    return {"mae_mg_m3":float(np.mean(abs(e))),"rmse_mg_m3":float(np.sqrt(np.mean(e**2))),"r2":float(1-np.sum(e**2)/np.sum((y-y.mean())**2)),"bias_mg_m3":float(e.mean())}
def predictions(m,d):return np.maximum(0,m.predict(d[FEATURES]))
def main(root,out):
    d=load(root);out.mkdir(parents=True,exist_ok=True)
    validation={}
    for year in (2013,2014):
        tr=d[d.year<year];va=d[d.year==year]
        validation[str(year)]={name:score(va.NOX,predictions(fit(name,tr),va)) for name in CANDIDATES}
        validation[str(year)]["recent_median"]=score(va.NOX,np.full(len(va),tr[tr.year==year-1].NOX.median()))
    avg={name:float(np.mean([validation[str(year)][name]["mae_mg_m3"] for year in (2013,2014)])) for name in (*CANDIDATES,"recent_median")}
    selected=min(avg,key=avg.get)
    tr=d[d.year<2015];te=d[d.year==2015];res={}
    for name in CANDIDATES:
        m=fit(name,tr);p=predictions(m,te);res[name]=score(te.NOX,p)
        path=out/(name+".joblib")
        joblib.dump({"model":m,"features":FEATURES,"target":"NOX","trained_through_year":2014,"research_only":True},path,compress=3)
        assert np.allclose(predictions(joblib.load(path)["model"],te),p)
    res["recent_median"]=score(te.NOX,np.full(len(te),tr[tr.year==2014].NOX.median()))
    res["pooled_median"]=score(te.NOX,np.full(len(te),tr.NOX.median()))
    result={"dataset":"UCI 551 official 5 yearly CSVs; 36733 measured observations","sha256_by_year":HASHES,"features":FEATURES,
        "protocol":"rolling origin 2013 and 2014 validation, equal weight yearly MAE; then fit through 2014 and evaluate 2015 retrospectively. 2015 previously inspected in earlier experiment, not a fresh independent test. No test-year labels used for fit, model selection or calibration.",
        "rows_by_year":{str(k):int(v) for k,v in d.year.value_counts().sort_index().items()},
        "validation":validation,"mean_validation_mae":avg,"selected":selected,"retrospective_2015":res,
        "prior_2015_extra_trees_mae_mg_m3":12.281715341752145,"prior_2015_median_mae_mg_m3":11.371609154929581,
        "runtime":{"numpy":np.__version__,"pandas":pd.__version__,"sklearn":sklearn.__version__},
        "limits":"One plant; previous test reused for remediation comparison; a new future-year/site is needed. Soft sensor only, no forecast, compliance, predictive maintenance, online drift update or TRL5 claim."}
    (out/"results.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"selected":selected,"validation":avg,"test_2015":res},indent=2))
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("data",type=Path);a.add_argument("out",type=Path);p=a.parse_args();main(p.data,p.out)
