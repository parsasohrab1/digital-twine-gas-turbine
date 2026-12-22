# Real-data model optimization results

Dataset: UCI Gas Turbine CO and NOx Emission, 36,733 valid measured rows (2011–2015).
Split: 22,039 train / 7,347 validation / 7,347 untouched holdout test. The UCI source has no timestamp field; the split preserves source row order and does not shuffle.

| Target | Selected model | MAE | RMSE | R² | RMSE improvement vs train-median baseline |
|---|---:|---:|---:|---:|---:|
| TEY | Extra Trees | 1.0690 | 1.6390 | 0.9897 | 89.86% |
| NOX | Random Forest | 5.9387 | 7.3326 | 0.5537 | 39.62% |
| CO | Random Forest | 0.9802 | 1.5592 | 0.5136 | 42.86% |

Additional holdout KPIs (MSE, MAPE, SMAPE, median absolute error, explained variance, max absolute error, mean error bias, WAPE) are in `kpi_benchmark.json`.

## Interpretation
- TEY has strong holdout fit.
- NOX and CO are improved over a simple train-median baseline, but their R² values show meaningful unexplained variation remains. They should not be described as production-grade accuracy without further independent validation.
- CO MAPE is sensitive to low/near-zero target values; interpret SMAPE and WAPE alongside it.
- NOX receives a validation-only bias correction because its validation bias exceeded the 40% target-standard-deviation threshold. The holdout test was not used to choose this correction.
- The published dataset is real historical plant data, not live telemetry from the user's physical turbine.

## Files
- `kpi_benchmark.json`: candidate validation metrics, holdout metrics, baselines and calibration details.
- `holdout_predictions.csv`: actual and predicted holdout values.
- `training_summary.json`: selected models and result pointers.
- `../../artifacts/emissions/uci_gas_turbine_regressors.joblib`: deployable model bundle with imputer, scaler and calibration.

Run `python scripts/optimize_real_data_models.py` from the repository root to reproduce.