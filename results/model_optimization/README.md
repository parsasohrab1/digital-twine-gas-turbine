# Real-data model optimization results

Dataset: UCI Gas Turbine CO and NOx Emission, 36,733 valid measured rows (2011–2015).
Split: 22,039 train / 7,347 validation / 7,347 untouched holdout test. The UCI source has no timestamp field; the split preserves source row order and does not shuffle.

| Target | Selected model | MAE | RMSE | R² | RMSE improvement vs train-median baseline |
|---|---:|---:|---:|---:|---:|
| TEY | Extra Trees | 1.0690 | 1.6390 | 0.9897 | 89.86% |
| NOX | Random Forest | 5.9387 | 7.3326 | 0.5537 | 39.62% |
| CO | Random Forest | 0.9802 | 1.5592 | 0.5136 | 42.86% |

## Expanded KPI catalog

The benchmark now reports 25 output fields for each target: 24 performance KPIs plus the sample count:

- **Absolute error:** MAE, MSE, RMSE, median absolute error, maximum absolute error, P90 absolute error, P95 absolute error.
- **Fit and explained variance:** R², explained variance, Pearson correlation.
- **Relative/scale-normalized error:** MAPE, SMAPE, WAPE, NRMSE normalized by range, standard deviation and mean, RMSLE, RAE, RRSE.
- **Residual diagnostics:** mean error bias and residual standard deviation.
- **Tolerance accuracy:** percentage of predictions within 1%, 5% and 10% relative error. To prevent near-zero targets from exploding the ratio, the denominator floor is 1% of the median absolute target value.
- **Sample count:** number of evaluated observations.

RMSLE is emitted only when both actual and predicted values are non-negative. MAPE is retained for comparability but should not be used alone when targets approach zero. Tolerance accuracy uses the documented denominator floor and should be interpreted alongside MAE/RMSE and physical engineering tolerances.

## Interpretation

- TEY has strong holdout fit: R² 0.9897, Pearson correlation 0.9949, and 99.28% of predictions within the defined 5% tolerance.
- NOX has moderate fit: R² 0.5537, Pearson correlation 0.7507, and 56.92% within the defined 10% tolerance. More explanatory variables and independent operating regimes are needed.
- CO remains challenging: R² 0.5136, Pearson correlation 0.8106, and 14.48% within the defined 10% tolerance. Its MAPE/SMAPE are sensitive to low values; inspect absolute errors and WAPE as well.
- NOX receives a validation-only bias correction because its validation bias exceeded the 40% target-standard-deviation threshold. The holdout test was not used to choose this correction.
- The published dataset is real historical plant data, not live telemetry from the user's physical turbine.

## Files

- `kpi_benchmark.json`: candidate validation metrics, holdout metrics, baselines and calibration details.
- `holdout_predictions.csv`: actual and predicted holdout values.
- `training_summary.json`: selected models and result pointers.
- `../../artifacts/emissions/uci_gas_turbine_regressors.joblib`: deployable model bundle with imputer, scaler and calibration.

Run `python scripts/optimize_real_data_models.py` from the repository root to reproduce.
