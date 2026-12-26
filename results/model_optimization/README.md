# Model optimization and validation results

## Scope and data provenance

This report separates measured historical data from simulation benchmarks. A PASS means the declared software acceptance gates passed on the stated dataset; it is not a certification of live-plant performance.

| Subsystem | Dataset | Provenance | Split / evaluation |
|---|---|---|---|
| Emissions (TEY, NOX, CO) | UCI Gas Turbine CO and NOx Emission measurements, DOI: https://doi.org/10.24432/C5159Q | Real historical measurements, 2011-2015; not live telemetry | Chronological development/holdout; 3-fold expanding-window walk-forward CV |
| RTM | `datasets/MASTER_DATASET.csv` | Generated synthetic project dataset | Chronological 80/20 holdout |
| RUL | NASA C-MAPSS FD001-FD004 | Physics-based simulated run-to-failure engine trajectories | Official C-MAPSS test sets; validation cutoffs sampled before failure |
| RTO dynamics | `datasets/MASTER_DATASET.csv` | Generated synthetic project dataset | Chronological 80/20 holdout; 600 held-out states for policy comparison |

The UCI source has no timestamp column, so its supplied row order is retained. The emissions holdout labels were inspected in earlier exploratory iterations; this is a reused holdout, not a pristine blind test. Confirm results against a new independent plant/time period before making production claims.

## Emissions models

After lag/rolling feature generation, 36,727 valid rows remain. The development segment contains 22,036 rows (17,628 fit + 4,408 internal validation); the reused chronological holdout contains 14,691 rows.

NOX and CO use one-step-ahead lag and trailing-mean features. Their inference inputs therefore require recent measured emission history. TEY uses the eight turbine sensor features.

| Target | Selected model | MAE | RMSE | R-squared | WAPE | MASE | RMSSE |
|---|---|---:|---:|---:|---:|---:|---:|
| TEY | Ridge + covariate weighting | 2.6278 | 2.8351 | 0.9649 | 1.97% | 0.6126 | 0.3280 |
| NOX | Ridge autoregression | 2.7106 | 4.9093 | 0.7857 | 4.51% | 0.9039 | 0.8868 |
| CO | Random Forest + covariate weighting | 0.6767 | 1.2773 | 0.6574 | 26.02% | 0.9847 | 0.6503 |

Each target evaluates 12 candidate configurations across three expanding-window folds: Random Forest, Extra Trees, HistGradientBoosting, Huber Gradient Boosting, Ridge, and Huber Regression, with covariate-weighted variants where supported.

The benchmark reports 33 KPI fields per target: MAE, MSE, RMSE, R-squared, MAPE, SMAPE, median/max absolute error, explained variance, mean error bias, WAPE, normalized RMSE variants, RAE, RRSE, P90/P95/P99 absolute error, residual standard deviation and quantiles, Pearson correlation, tolerance accuracy at 1/5/10/20%, RMSLE, MASE, RMSSE, median APE, bias percentage, and sample count.

MASE and RMSSE use the training segment's one-step naive-difference scale. MAPE is sensitive to near-zero CO values and must not be interpreted alone. CO is close to the MASE threshold (0.9847), so its margin is narrow. NOX has a large maximum absolute error (48.23) despite passing aggregate gates; retain tail-error monitoring.

## RTM classification

The existing RTM classifier was evaluated on a chronological 80/20 split of the synthetic `MASTER_DATASET.csv` data.

| Metric | Holdout result |
|---|---:|
| Accuracy | 99.145% |
| Balanced accuracy | 99.177% |
| Anomaly precision | 99.558% |
| Anomaly recall | 99.022% |
| Anomaly F1 | 99.289% |
| ROC-AUC (anomaly) | 0.99913 |
| PR-AUC (anomaly) | 0.99949 |

All declared RTM software gates passed. Because the labels/data are synthetic, these results demonstrate simulation/software validation only, not field anomaly-detection performance.

## RUL: NASA C-MAPSS

Three candidate algorithms were compared per subset. Validation uses deterministic pre-failure cutoffs with nonzero RUL targets; official test metrics are computed on the NASA-provided test sets.

| Subset | Selected model | MAE (cycles) | RMSE (cycles) | R-squared | Within 20 cycles | PHM asymmetric score |
|---|---|---:|---:|---:|---:|---:|
| FD001 | Random Forest | 12.47 | 17.78 | 0.8031 | 79.00% | 630.98 |
| FD002 | Random Forest | 12.86 | 17.08 | 0.8419 | 75.68% | 1295.20 |
| FD003 | HistGradientBoosting | 12.05 | 16.30 | 0.8269 | 79.00% | 501.17 |
| FD004 | HistGradientBoosting | 13.46 | 18.06 | 0.8235 | 76.21% | 1586.02 |

All four subsets passed the declared gates: three algorithms evaluated, finite validation metrics, official-test R-squared above 0.75, MAE below 15 cycles, more than 70% within 20 cycles, and finite PHM score. C-MAPSS is simulated engine degradation data, not field telemetry.

## RTO dynamics and constrained policy comparison

Next-step supervised dynamics were trained using 21 features from the synthetic project dataset. The chronological holdout metrics were:

| Target | Selected model | MAE | RMSE | R-squared |
|---|---|---:|---:|---:|
| Efficiency | Linear Regression | 0.00402 | 0.00503 | 0.8872 |
| Power consumption | Extra Trees | 82.09 | 103.30 | 0.8944 |
| Vibration | Random Forest | 0.04217 | 0.05266 | 0.9416 |

A 151-point constrained load-factor grid was evaluated for each of 600 held-out states. The model-based optimizer achieved mean reward 1.27541 versus 1.25331 for the shipped PPO artifact, with zero predicted constraint violations for both. The grid optimizer selected load factors from 0.705 to 0.95; the shipped PPO output ranged from 0.5359 to 0.5753 and remained within the declared envelope. All RTO software acceptance checks passed.

This comparison is a model-based simulation over synthetic data. It is not a safe operating recommendation and must not be deployed to control physical equipment without independent measured-data validation, engineering review, and hardware-in-the-loop / site acceptance testing. The existing PPO production artifact was preserved; no replacement was adopted based on this synthetic benchmark.

## Acceptance gates

Run `python scripts/validate_model_kpis.py` to regenerate `acceptance_report.json`. The validator checks:

- Emissions: 12 candidates per target, three walk-forward folds, all 33 KPI fields finite/present, R-squared > 0.50, WAPE < 30%, MASE < 1, RMSSE < 1, and RMSE better than the median baseline.
- RTM: temporal holdout, balanced accuracy >= 0.70, anomaly recall/F1 >= 0.70, and ROC-AUC >= 0.90.
- RUL: three algorithms per subset, finite validation metrics, official-test R-squared > 0.75, MAE < 15 cycles, more than 70% within 20 cycles, and finite PHM score.
- RTO: all dynamics R-squared > 0.50, finite metrics, action envelope respected, no predicted constraint violations, and model-based reward above the shipped PPO comparison.

**Latest aggregate acceptance result: PASSED.** This result is scoped to the datasets and thresholds above; it does not imply all subsystems have been validated on live plant data.

## Artifacts and reproduction

- `acceptance_report.json`: aggregate status and per-subsystem checks.
- `kpi_benchmark.json`, `holdout_predictions.csv`: emissions candidate and holdout results.
- `training_summary.json`: selected emissions models and artifact references.
- `rtm_validation.json`: RTM temporal holdout metrics.
- `rul_cmapss/benchmark.json`: per-subset RUL candidate and official-test metrics.
- `rto_dynamics_benchmark.json`: RTO dynamics candidate CV and holdout metrics.
- `rto_dynamics_validation.json`: RTO constrained optimizer comparison.
- `../../artifacts/emissions/uci_gas_turbine_regressors.joblib`: emissions bundle.
- `../../artifacts/rul_cmapss/nasa_cmapss_rul_models.joblib`: RUL model bundle.
- `../../artifacts/rto_dynamics_models.joblib`: RTO dynamics bundle.

Reproduce emissions training: `python scripts/optimize_real_data_models.py`

Reproduce RUL training: first obtain the NASA C-MAPSS dataset from the NASA Prognostics Data Repository and extract its `train_FD*.txt`, `test_FD*.txt`, and `RUL_FD*.txt` files under `data/raw/nasa_cmapss/extracted/`; then run `python scripts/train_rul_cmapss.py`. Raw source data is intentionally not committed.

Reproduce RTO dynamics training: `python scripts/train_rto_dynamics.py`

Run aggregate acceptance: `python scripts/validate_model_kpis.py`

## Vibration forecasting: Transformer + calibrated hybrid

The existing ONNX Transformer was not independently validated and its original predictor class was incomplete. The inference path is now implemented as a one-step-ahead pipeline: the 60-row Transformer output is combined with past vibration lags, rolling statistics, and recent trend features, then calibrated by a supervised regressor. The ONNX graph contains an internal batch-size-one reshape, so runtime inference deliberately uses one sequence per call; this avoids the prior runtime reshape failure for batches larger than one.

| Item | Result |
|---|---:|
| Dataset | datasets/MASTER_DATASET.csv (generated/synthetic; not field telemetry) |
| Valid one-step samples | 99,940 |
| Development / holdout | 79,952 / 19,988 |
| Candidate algorithms | 4 |
| Walk-forward folds | 3 expanding-window folds |
| Selected hybrid model | HistGradientBoosting |
| Holdout MAE | 0.04063 |
| Holdout RMSE | 0.05090 |
| Holdout R-squared | 0.94550 |
| Holdout WAPE | 4.063% |
| Holdout MASE / RMSSE | 0.70489 / 0.70516 |
| Persistence MAE / RMSE | 0.05740 / 0.07206 |
| Persistence R-squared | 0.89078 |

All declared vibration software gates passed: finite candidate/holdout metrics, R-squared above 0.85, MAE and RMSE better than the persistence baseline, MASE and RMSSE below 1, three temporal folds, compatible model/scaler schemas, and finite ONNX plus hybrid single-window inference.

The runtime class backend/ml/vibration_predictor.py now supports chronological history seeding, single-record forecasting, latest-row forecasting, and batch-history forecasting. The PDM batch runner invokes vibration forecasting independently of RUL and logs forecast/actual/error fields to InfluxDB measurement vibration_predictions_logs. This is software integration only; it does not enable physical control.

Reproduce: python scripts/train_vibration_transformer.py
Validate: python scripts/validate_vibration_transformer.py
The aggregate python scripts/validate_model_kpis.py includes this subsystem.

## Repository regression checks

Latest full Python suite: 546 passed, 4 skipped. The CI-equivalent coverage run completed with 90.81% total backend coverage (required threshold: 85%). The configured flake8 critical-error gate returned zero findings, Python compilation passed, git diff whitespace validation passed, and Docker Compose configuration validation passed.
