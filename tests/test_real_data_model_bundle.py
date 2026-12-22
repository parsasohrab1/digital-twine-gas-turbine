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
    frame = pd.read_csv(source).tail(16)
    features = frame[["AT", "AP", "AH", "AFDP", "GTEP", "TIT", "TAT", "CDP"]]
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
        "rmsle",
    }
    assert expected.issubset(metrics["TEY"])
