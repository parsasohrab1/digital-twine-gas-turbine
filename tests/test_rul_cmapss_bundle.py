import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "artifacts" / "rul_cmapss" / "nasa_cmapss_rul_models.joblib"
BENCHMARK = ROOT / "results" / "model_optimization" / "rul_cmapss" / "benchmark.json"
def test_nasa_cmapss_rul_bundle_and_acceptance():
    assert ARTIFACT.is_file()
    assert BENCHMARK.is_file()
    bundle = joblib.load(ARTIFACT)
    benchmark = json.loads(BENCHMARK.read_text(encoding="utf-8"))
    assert set(bundle["models"]) == {"FD001", "FD002", "FD003", "FD004"}
    assert set(benchmark["sets"]) == {"FD001", "FD002", "FD003", "FD004"}

    for set_id in ("FD001", "FD002", "FD003", "FD004"):
        features = bundle["feature_names"][set_id]
        # Raw NASA source files are intentionally not committed. Exercise each
        # serialized estimator with a schema-correct finite inference matrix.
        sample = pd.DataFrame(
            np.zeros((8, len(features)), dtype=np.float32), columns=features
        )
        prediction = np.clip(bundle["models"][set_id].predict(sample), 0, 125)
        assert len(prediction) == len(sample)
        assert np.isfinite(prediction).all()

        result = benchmark["sets"][set_id]
        assert len(result["validation_candidates"]) == 3
        assert result["validation_engines"] > 0
        assert result["official_test"]["r2"] > 0.75
        assert result["official_test"]["mae"] < 15.0
        assert result["official_test"]["within_20_cycles_pct"] > 70.0
        assert np.isfinite(result["official_test"]["phm_asymmetric_score"])
