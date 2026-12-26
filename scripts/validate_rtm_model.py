"""Evaluate the existing RTM classifier on the temporal synthetic holdout."""
from __future__ import annotations
import json
import sys
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, confusion_matrix,
    f1_score, precision_score, recall_score, roc_auc_score,
    average_precision_score,
)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.core.config import RTM_FEATURE_COLUMNS

DATA = ROOT / "datasets" / "MASTER_DATASET.csv"
MODEL = ROOT / "artifacts" / "rtm_random_forest.joblib"
MEAN = ROOT / "artifacts" / "rtm_scaler_mean.npy"
SCALE = ROOT / "artifacts" / "rtm_scaler_scale.npy"
OUT = ROOT / "results" / "model_optimization" / "rtm_validation.json"

df = pd.read_csv(DATA)
window = 5
df["Vibration_roll_mean"] = df["Vibration"].rolling(window, min_periods=1).mean()
df["Power_Consumption_roll_mean"] = df["Power_Consumption"].rolling(window, min_periods=1).mean()
df["Vibration_roll_std"] = df["Vibration"].rolling(window, min_periods=2).std().fillna(0.0)
df["Power_Consumption_roll_std"] = df["Power_Consumption"].rolling(window, min_periods=2).std().fillna(0.0)
X = df[RTM_FEATURE_COLUMNS].to_numpy(dtype=np.float64)
y = np.where(df["Status"].astype(str).to_numpy() == "Normal", 1, -1)
split = int(len(df) * 0.8)
X_test, y_test = X[split:], y[split:]
mean = np.load(MEAN)
scale = np.load(SCALE)
X_test = (X_test - mean) / np.where(scale == 0, 1.0, scale)
model = joblib.load(MODEL)
pred = model.predict(X_test)
positive_score = None
if hasattr(model, "predict_proba"):
    classes = list(model.classes_)
    if 1 in classes:
        positive_score = model.predict_proba(X_test)[:, classes.index(1)]
cm = confusion_matrix(y_test, pred, labels=[-1, 1])
tn, fp, fn, tp = [int(v) for v in cm.ravel()]
result = {
    "dataset": "datasets/MASTER_DATASET.csv",
    "dataset_provenance": "generated/synthetic project dataset; not measured field telemetry",
    "split": {"method": "chronological 80/20, no shuffle", "train_rows": int(split), "test_rows": int(len(y_test))},
    "classes": {"-1": "Anomaly (Imbalance or Fault)", "1": "Normal"},
    "metrics": {
        "accuracy": float(accuracy_score(y_test, pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_test, pred)),
        "anomaly_precision": float(precision_score(y_test, pred, pos_label=-1, zero_division=0)),
        "anomaly_recall": float(recall_score(y_test, pred, pos_label=-1, zero_division=0)),
        "anomaly_f1": float(f1_score(y_test, pred, pos_label=-1, zero_division=0)),
        "normal_precision": float(precision_score(y_test, pred, pos_label=1, zero_division=0)),
        "normal_recall": float(recall_score(y_test, pred, pos_label=1, zero_division=0)),
        "roc_auc_anomaly": float(roc_auc_score(y_test == -1, 1.0 - positive_score)) if positive_score is not None else None,
        "pr_auc_anomaly": float(average_precision_score(y_test == -1, 1.0 - positive_score)) if positive_score is not None else None,
        "tn": tn, "fp": fp, "fn": fn, "tp": tp,
    },
    "status": "PASSED" if balanced_accuracy_score(y_test, pred) >= 0.70 and recall_score(y_test, pred, pos_label=-1, zero_division=0) >= 0.70 else "FAILED",
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps(result, indent=2))
raise SystemExit(0 if result["status"] == "PASSED" else 1)
