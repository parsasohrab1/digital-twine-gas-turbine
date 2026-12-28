# Model KPI Optimization — Real UCI Measurements

## Scope
This optimization trains the gas-turbine emissions/energy regression models for TEY, NOX, and CO from the raw UCI Gas Turbine CO and NOx Emission dataset. The five source CSV files cover 2011–2015 and contain 36,733 measured records. Source: https://doi.org/10.24432/C5159Q.

This is not live telemetry from the user's physical turbine. It is a published real-world operating dataset. The prepared `datasets/MASTER_DATASET.csv` is generated/prepared project data and is not used for this benchmark.

## Leakage controls
- Inputs: AT, AP, AH, AFDP, GTEP, TIT, TAT, CDP.
- Targets: TEY, NOX, CO. Target columns are excluded from inputs.
- Preserve source row order and concatenate source years in order.
- Ordered source-row split: 60% training, 20% model-selection validation, 20% untouched holdout test. The UCI files do not expose timestamps, so this is not claimed as a strict timestamp-based chronological split.
- Imputer and scaler are fitted only on the training portion used for each final fit.
- Select model by validation RMSE; evaluate the selected model once on the final holdout.
- Do not interpret the source row order as exact timestamps: the source files do not provide a timestamp column.

## KPI suite
MAE, MSE, RMSE, R², MAPE, SMAPE, median absolute error, explained variance, maximum absolute error, mean error/bias, and WAPE. MAPE is reported with a small denominator floor; it can be unstable for low/near-zero CO values, so interpret it alongside SMAPE and WAPE.

## Candidates
Random Forest, Extra Trees, and HistGradientBoosting are compared independently for each target. Tree depth, leaf size, and tree count are bounded to keep the deployable bundle compact. The selected estimator is refit on train + validation and stored with its preprocessing objects. A validation-only residual-bias correction is applied only when the absolute validation bias is at least 40% of the validation target standard deviation; the final holdout is never used to decide calibration.

## Run
```powershell
python scripts/optimize_real_data_models.py
```

## Outputs
- `artifacts/emissions/uci_gas_turbine_regressors.joblib`
- `results/model_optimization/kpi_benchmark.json`
- `results/model_optimization/holdout_predictions.csv`
- `results/model_optimization/training_summary.json`

## Important scope boundary
The raw UCI emissions dataset has no ground-truth fault labels, RUL labels, vibration time-series, or safe control-action outcomes. Therefore it cannot validly train/score RTM anomaly classification, RUL prediction, vibration prediction, or RTO/PPO control. Those models remain separate until corresponding real, correctly labeled operational datasets are provided. Do not report their metrics as improved by this regression benchmark.
