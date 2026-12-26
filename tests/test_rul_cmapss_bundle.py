import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw" / "nasa_cmapss" / "extracted"
ARTIFACT = ROOT / "artifacts" / "rul_cmapss" / "nasa_cmapss_rul_models.joblib"
BENCHMARK = ROOT / "results" / "model_optimization" / "rul_cmapss" / "benchmark.json"
COLS = ["unit", "cycle", "setting1", "setting2", "setting3"] + [f"s{i}" for i in range(1, 22)]


def _read(path):
    frame = pd.read_csv(path, sep=r"\s+", header=None)
    frame = frame.dropna(axis=1, how="all")
    frame.columns = COLS[:frame.shape[1]]
    return frame


def _features(frame):
    d = frame.copy()
    group = d.groupby("unit", sort=False)
    for col in [f"s{i}" for i in range(1, 22)]:
        d[f"{col}_mean10"] = group[col].transform(lambda x: x.rolling(10, min_periods=1).mean())
        d[f"{col}_std10"] = group[col].transform(lambda x: x.rolling(10, min_periods=2).std()).fillna(0.0)
    return d.replace([np.inf, -np.inf], np.nan).fillna(0.0)


def test_nasa_cmapss_rul_bundle_and_acceptance():
    assert ARTIFACT.is_file()
    assert BENCHMARK.is_file()
    bundle = joblib.load(ARTIFACT)
    benchmark = json.loads(BENCHMARK.read_text(encoding="utf-8"))
    assert set(bundle["models"]) == {"FD001", "FD002", "FD003", "FD004"}
    assert set(benchmark["sets"]) == {"FD001", "FD002", "FD003", "FD004"}

    for set_id in ("FD001", "FD002", "FD003", "FD004"):
        test_frame = _features(_read(DATA / f"test_{set_id}.txt"))
        last = test_frame.sort_values(["unit", "cycle"]).groupby("unit", sort=False).tail(1)
        features = bundle["feature_names"][set_id]
        prediction = np.clip(bundle["models"][set_id].predict(last[features]), 0, 125)
        assert len(prediction) == len(last)
        assert np.isfinite(prediction).all()

        result = benchmark["sets"][set_id]
        assert len(result["validation_candidates"]) == 3
        assert result["validation_engines"] > 0
        assert result["official_test"]["r2"] > 0.75
        assert result["official_test"]["mae"] < 15.0
        assert result["official_test"]["within_20_cycles_pct"] > 70.0
        assert np.isfinite(result["official_test"]["phm_asymmetric_score"])
