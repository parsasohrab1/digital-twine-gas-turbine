"""Run shipped inference artifacts, never issue industrial commands.

UCI/RTM: recompute temporal-holdout metrics; RUL: schema-only inference
because raw NASA trajectories are not committed. No model is retrained here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def uci():
    from backend.ml.emissions_monitor import EmissionsMonitor
    from scripts.optimize_real_data_models import load_data, regression_metrics

    data, metadata = load_data()
    artifact = ROOT / "artifacts/emissions/uci_gas_turbine_regressors.joblib"
    model = EmissionsMonitor.load(str(artifact))
    split = int(len(data) * 0.60)
    train, test = data.iloc[:split], data.iloc[split:]
    # Same one-step measured-history features as benchmark; CO uses measured TEY.
    predictions = model.predict(test.drop(columns=["NOX", "CO"]))
    targets = {}
    for target in ("TEY", "NOX", "CO"):
        actual = test[target].to_numpy(dtype=float)
        predicted = predictions[target].to_numpy(dtype=float)
        metrics = regression_metrics(actual, predicted, train[target])
        baseline_rmse = float(np.sqrt(np.mean((actual - train[target].median())**2)))
        checks = {
            "finite_predictions": bool(np.isfinite(predicted).all()),
            "r2_above_0_50": metrics["r2"] > 0.50,
            "wape_below_30_pct": metrics["wape_pct"] < 30,
            "mase_below_naive": metrics["mase"] < 1,
            "rmsse_below_naive": metrics["rmsse"] < 1,
            "rmse_beats_median_baseline": metrics["rmse"] < baseline_rmse,
        }
        targets[target] = {"metrics": metrics, "baseline_rmse": baseline_rmse,
            "rmse_reduction_pct": 100*(1-metrics["rmse"]/baseline_rmse), "checks": checks}
        print(f"{target}: R2={metrics['r2']:.5f}, MAE={metrics['mae']:.5f}, "
              f"RMSE={metrics['rmse']:.5f}, WAPE={metrics['wape_pct']:.2f}%, "
              f"within 5%={metrics['accuracy_within_5pct']:.2f}%, "
              f"RMSE reduction={targets[target]['rmse_reduction_pct']:.2f}%", flush=True)
    return {"model":"UCI turbine energy/emissions regressors", "artifact_sha256":digest(artifact),
            "dataset":metadata, "split":"last 40% source-row holdout, previously inspected",
            "limitations":"Historical UCI measurements, not SGT400 instrumentation; measured emissions history and measured TEY for CO are required.",
            "test_rows":len(test), "targets":targets,
            "passed":all(all(t["checks"].values()) for t in targets.values())}

def rtm():
    import onnxruntime as ort
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, recall_score, f1_score
    from backend.core.config import RTM_FEATURE_COLUMNS, RTM_MODEL_PATH

    df = pd.read_csv(ROOT / "datasets/MASTER_DATASET.csv")
    for key in ("Vibration","Power_Consumption"):
        df[key+"_roll_mean"] = df[key].rolling(5,min_periods=1).mean()
        df[key+"_roll_std"] = df[key].rolling(5,min_periods=2).std().fillna(0.0)
    split = int(len(df)*0.8)
    X = df[RTM_FEATURE_COLUMNS].to_numpy(dtype=np.float64)[split:]
    y = np.where(df.Status.to_numpy()[split:]=="Normal",1,-1)
    mean = np.load(ROOT/"artifacts/rtm_scaler_mean.npy")
    scale = np.load(ROOT/"artifacts/rtm_scaler_scale.npy")
    X = ((X-mean)/np.where(scale==0,1,scale)).astype(np.float32)
    artifact = ROOT / RTM_MODEL_PATH
    session = ort.InferenceSession(str(artifact),providers=["CPUExecutionProvider"])
    pred = session.run([session.get_outputs()[0].name],{session.get_inputs()[0].name:X})[0].reshape(-1)
    metrics = {"accuracy":float(accuracy_score(y,pred)), "balanced_accuracy":float(balanced_accuracy_score(y,pred)),
               "anomaly_recall":float(recall_score(y,pred,pos_label=-1,zero_division=0)),
               "anomaly_f1":float(f1_score(y,pred,pos_label=-1,zero_division=0))}
    checks = {"valid_labels":bool(np.isin(pred,[-1,1]).all()),"balanced_accuracy":metrics["balanced_accuracy"]>=.70,
              "anomaly_recall":metrics["anomaly_recall"]>=.70,"anomaly_f1":metrics["anomaly_f1"]>=.70}
    print("RTM ONNX actual holdout metrics:",json.dumps(metrics),flush=True)
    return {"model":"RTM deployed ONNX classifier", "artifact_sha256":digest(artifact),
            "dataset":"Synthetic project dataset, not plant telemetry","test_rows":len(y),
            "metrics":metrics,"checks":checks,"passed":all(checks.values())}

def rul():
    path=ROOT/"artifacts/rul_cmapss/nasa_cmapss_rul_models.joblib"
    bundle=joblib.load(path)
    sets={}
    for key in ("FD001","FD002","FD003","FD004"):
        features=bundle["feature_names"][key]
        sample=pd.DataFrame(np.zeros((8,len(features)),dtype=np.float32),columns=features)
        pred=np.asarray(bundle["models"][key].predict(sample))
        sets[key]={"schema_test_rows":len(sample),"finite_output":bool(len(pred)==len(sample) and np.isfinite(pred).all())}
        print(key,sets[key],flush=True)
    return {"model":"NASA C-MAPSS RUL bundle", "artifact_sha256":digest(path),
            "limitations":"Schema-only zero-input smoke test; no fresh accuracy measurement, raw NASA data not committed.",
            "sets":sets,"passed":all(x["finite_output"] for x in sets.values())}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",choices=["uci","rtm","rul"],required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result={"git_sha":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
            **{"uci":uci,"rtm":rtm,"rul":rul}[args.model]()}
    result["status"]="PASSED" if result["passed"] else "FAILED"
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding="utf-8")
    print(json.dumps(result,indent=2,allow_nan=False))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"],"a",encoding="utf-8") as summary:
            summary.write(f"## {result['model']} — {result['status']}\n\n")
            summary.write("Actual artifact inference; see JSON for dataset and limitations.\n\n")
            summary.write("```json\n"+json.dumps(result,indent=2,allow_nan=False)+"\n```\n")
    return 0 if result["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
