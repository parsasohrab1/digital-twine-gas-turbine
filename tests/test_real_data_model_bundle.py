import json
from pathlib import Path

import pandas as pd

from backend.ml.emissions_monitor import EmissionsMonitor


ROOT = Path(__file__).resolve().parents[1]


def test_real_uci_model_bundle_loads_and_predicts():
    artifact = ROOT / "artifacts" / "emissions" / "uci_gas_turbine_regressors.joblib"
    source = ROOT / "data" / "raw" / "gas_turbine_emission" / "gt_2015.csv"
    assert artifact.is_file(), "trained UCI model bundle must be present"
    assert source.is_file(), "raw UCI test measurements must be present"

    monitor = EmissionsMonitor.load(str(artifact))
    frame = pd.read_csv(source).tail(22).reset_index(drop=True)
    frame.columns = frame.columns.str.strip()
    for target in ("NOX", "CO"):
        for lag in (1, 2, 3, 6):
            frame[f"{target}_lag{lag}"] = frame[target].shift(lag)
        frame[f"{target}_roll3_mean"] = frame[target].shift(1).rolling(3).mean()
        frame[f"{target}_roll6_mean"] = frame[target].shift(1).rolling(6).mean()
    frame = frame.iloc[6:].reset_index(drop=True)
    features = frame[[
        "AT", "AP", "AH", "AFDP", "GTEP", "TIT", "TAT", "CDP", "TEY",
        "NOX_lag1", "NOX_lag2", "NOX_lag3", "NOX_lag6",
        "NOX_roll3_mean", "NOX_roll6_mean",
        "CO_lag1", "CO_lag2", "CO_lag3", "CO_lag6",
        "CO_roll3_mean", "CO_roll6_mean",
    ]]
    actual = frame[["TEY", "NOX", "CO"]]

    predictions = monitor.predict(features)
    assert list(predictions.columns) == ["TEY", "NOX", "CO"]
    assert predictions.shape == (16, 3)
    assert predictions.notna().all().all()

    metrics = monitor.evaluate(features, actual)
    expected = {
        "mae", "mse", "rmse", "r2", "mape_pct", "smape_pct",
        "median_absolute_error", "explained_variance", "max_absolute_error",
        "mean_error_bias", "wape_pct", "nrmse_range_pct", "nrmse_std_pct",
        "nrmse_mean_pct", "rae_pct", "rrse_pct", "p90_absolute_error",
        "p95_absolute_error", "residual_std", "pearson_correlation",
        "accuracy_within_1pct", "accuracy_within_5pct", "accuracy_within_10pct",
        "rmsle", "mase", "rmsse", "median_ape_pct", "p99_absolute_error",
        "bias_pct_of_mean", "residual_q25", "residual_q75",
        "accuracy_within_20pct",
    }
    for target in ("TEY", "NOX", "CO"):
        assert expected.issubset(metrics[target])
        assert metrics[target]["n_samples"] == 16
        assert metrics[target]["rmse"] >= 0
        assert metrics[target]["mae"] >= 0
        assert metrics[target]["mase"] >= 0
        assert metrics[target]["rmsse"] >= 0

    acceptance_path = ROOT / "results" / "model_optimization" / "acceptance_report.json"
    assert acceptance_path.is_file(), "KPI acceptance report must be generated"
    acceptance = json.loads(acceptance_path.read_text(encoding="utf-8"))
    assert acceptance["status"] == "PASSED"
    for target in ("TEY", "NOX", "CO"):
        assert acceptance["targets"][target]["status"] == "PASSED"
        assert all(acceptance["targets"][target]["checks"].values())
