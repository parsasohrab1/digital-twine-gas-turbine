#!/usr/bin/env python
"""Validate algorithm coverage and KPI acceptance gates from the latest benchmark."""
from __future__ import annotations
import json
from pathlib import Path
import math

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results" / "model_optimization"
benchmark_path = RESULTS / "kpi_benchmark.json"
summary_path = RESULTS / "training_summary.json"
benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
summary = json.loads(summary_path.read_text(encoding="utf-8"))

expected_models = {
    "random_forest", "random_forest_covariate_weighted",
    "extra_trees", "extra_trees_covariate_weighted",
    "hist_gradient_boosting", "hist_gradient_boosting_covariate_weighted",
    "gradient_boosting_huber", "gradient_boosting_huber_covariate_weighted",
    "ridge", "ridge_covariate_weighted",
    "huber", "huber_covariate_weighted",
}
required_kpis = {
    "mae", "mse", "rmse", "r2", "mape_pct", "smape_pct",
    "median_absolute_error", "explained_variance", "max_absolute_error",
    "mean_error_bias", "wape_pct", "nrmse_range_pct", "nrmse_std_pct",
    "nrmse_mean_pct", "rae_pct", "rrse_pct", "p90_absolute_error",
    "p95_absolute_error", "residual_std", "pearson_correlation",
    "accuracy_within_1pct", "accuracy_within_5pct", "accuracy_within_10pct",
    "rmsle", "mase", "rmsse", "median_ape_pct", "p99_absolute_error",
    "bias_pct_of_mean", "residual_q25", "residual_q75",
    "accuracy_within_20pct", "n_samples",
}
report = {
    "status": "PASSED",
    "thresholds": {
        "minimum_r2": 0.50,
        "maximum_wape_pct": 30.0,
        "maximum_mase": 1.0,
        "maximum_rmsse": 1.0,
        "rmse_must_beat_median_baseline": True,
        "walk_forward_folds": 3,
    },
    "targets": {},
}
for target, result in benchmark["targets"].items():
    candidate_results = result["validation_candidates"]
    candidate_names = set(candidate_results)
    algorithm_checks = {
        "all_expected_candidates_evaluated": expected_models.issubset(candidate_names),
        "all_candidates_have_three_folds": all(
            len(candidate_results[name].get("fold_metrics", [])) == 3
            for name in expected_models if name in candidate_results
        ),
        "all_candidate_rmse_finite": all(
            math.isfinite(float(candidate_results[name]["mean_rmse"]))
            for name in expected_models if name in candidate_results
        ),
    }
    metrics = result["holdout_test"]
    missing = sorted(required_kpis - set(metrics))
    metric_checks = {
        "all_required_kpis_present": not missing,
        "all_required_numeric_kpis_finite": all(
            value is None or (isinstance(value, (int, float)) and math.isfinite(float(value)))
            for key, value in metrics.items() if key != "n_samples"
        ),
    }
    baseline_rmse = float(result["holdout_median_baseline"]["rmse"])
    performance_checks = {
        "r2_above_0_50": float(metrics["r2"]) > 0.50,
        "wape_below_30_pct": float(metrics["wape_pct"]) < 30.0,
        "mase_below_naive": metrics["mase"] is not None and float(metrics["mase"]) < 1.0,
        "rmsse_below_naive": metrics["rmsse"] is not None and float(metrics["rmsse"]) < 1.0,
        "rmse_beats_median_baseline": float(metrics["rmse"]) < baseline_rmse,
    }
    checks = {**algorithm_checks, **metric_checks, **performance_checks}
    report["targets"][target] = {
        "status": "PASSED" if all(checks.values()) else "FAILED",
        "selected_model": result["selected_model"],
        "candidate_count": len(candidate_names),
        "kpi_count": len(required_kpis),
        "holdout_samples": int(metrics["n_samples"]),
        "holdout": {
            "mae": metrics["mae"], "rmse": metrics["rmse"], "r2": metrics["r2"],
            "wape_pct": metrics["wape_pct"], "mase": metrics["mase"],
            "rmsse": metrics["rmsse"],
        },
        "checks": checks,
        "missing_kpis": missing,
    }
report["subsystems"] = {}

# RTM: binary normal-vs-anomaly classifier. This dataset is synthetic, so its
# PASS is strictly a software/simulation validation, not field validation.
rtm_path = RESULTS / "rtm_validation.json"
if rtm_path.exists():
    rtm = json.loads(rtm_path.read_text(encoding="utf-8"))
    m = rtm["metrics"]
    checks = {
        "temporal_holdout": rtm["split"]["method"].startswith("chronological"),
        "balanced_accuracy_at_least_0_70": m["balanced_accuracy"] >= 0.70,
        "anomaly_recall_at_least_0_70": m["anomaly_recall"] >= 0.70,
        "anomaly_f1_at_least_0_70": m["anomaly_f1"] >= 0.70,
        "roc_auc_at_least_0_90": m["roc_auc_anomaly"] is not None and m["roc_auc_anomaly"] >= 0.90,
    }
    report["subsystems"]["RTM"] = {
        "status": "PASSED" if all(checks.values()) else "FAILED",
        "dataset_provenance": rtm["dataset_provenance"],
        "metrics": m,
        "checks": checks,
    }
else:
    report["subsystems"]["RTM"] = {"status": "NOT_EVALUATED", "reason": "RTM validation report missing"}

# RUL: four official NASA C-MAPSS simulated engine sets.
rul_path = RESULTS / "rul_cmapss" / "benchmark.json"
if rul_path.exists():
    rul = json.loads(rul_path.read_text(encoding="utf-8"))
    rul_sets = {}
    for set_id, item in rul["sets"].items():
        m = item["official_test"]
        candidate_metrics = item["validation_candidates"]
        checks = {
            "three_algorithms_evaluated": len(candidate_metrics) == 3,
            "validation_metrics_finite": all(
                math.isfinite(float(candidate["rmse"])) for candidate in candidate_metrics.values()
            ),
            "r2_above_0_75": float(m["r2"]) > 0.75,
            "mae_below_15_cycles": float(m["mae"]) < 15.0,
            "within_20_cycles_above_70pct": float(m["within_20_cycles_pct"]) > 70.0,
            "phm_score_finite": math.isfinite(float(m["phm_asymmetric_score"])),
        }
        rul_sets[set_id] = {
            "status": "PASSED" if all(checks.values()) else "FAILED",
            "selected_model": item["selected_model"],
            "official_test": {
                "mae": m["mae"], "rmse": m["rmse"], "r2": m["r2"],
                "within_20_cycles_pct": m["within_20_cycles_pct"],
                "phm_asymmetric_score": m["phm_asymmetric_score"],
            },
            "checks": checks,
        }
    report["subsystems"]["RUL_CMAPSS"] = {
        "status": "PASSED" if all(x["status"] == "PASSED" for x in rul_sets.values()) else "FAILED",
        "dataset_provenance": rul["dataset_type"],
        "sets": rul_sets,
    }
else:
    report["subsystems"]["RUL_CMAPSS"] = {"status": "NOT_EVALUATED", "reason": "NASA C-MAPSS benchmark missing"}

# RTO: validate next-step dynamics and the per-state constrained grid optimizer.
rto_path = RESULTS / "rto_dynamics_validation.json"
if rto_path.exists():
    rto = json.loads(rto_path.read_text(encoding="utf-8"))
    report["subsystems"]["RTO_MODEL_BASED"] = {
        "status": rto["status"],
        "dataset_provenance": rto["dataset_provenance"],
        "dynamics_holdout_metrics": rto["dynamics_holdout_metrics"],
        "model_based_grid_optimizer": rto["model_based_grid_optimizer"],
        "shipped_ppo_artifact": rto["shipped_ppo_artifact"],
        "checks": rto["checks"],
    }
else:
    report["subsystems"]["RTO_MODEL_BASED"] = {"status": "NOT_EVALUATED", "reason": "RTO dynamics validation report missing"}

# Vibration: shipped ONNX Transformer plus calibrated temporal hybrid regressor.
vibration_path = RESULTS / "vibration_transformer_validation.json"
if vibration_path.exists():
    vibration = json.loads(vibration_path.read_text(encoding="utf-8"))
    report["subsystems"]["VIBRATION_TRANSFORMER"] = {
        "status": vibration["status"],
        "dataset_provenance": vibration["dataset_provenance"],
        "selected_model": vibration["selected_model"],
        "holdout": vibration["holdout"],
        "persistence_baseline": vibration["persistence_baseline"],
        "checks": vibration["checks"],
    }
else:
    report["subsystems"]["VIBRATION_TRANSFORMER"] = {
        "status": "NOT_EVALUATED",
        "reason": "Vibration Transformer validation report missing",
    }

# The existing PPO reward-weight candidate was independently reviewed and kept
# out of production; this is not overwritten by the model-based optimizer.
rto_review_path = ROOT / "scripts" / "results" / "rto_comparison_analysis.json"
if rto_review_path.exists():
    rto_review = json.loads(rto_review_path.read_text(encoding="utf-8"))
    report["subsystems"]["RTO_PPO_REPLACEMENT"] = {
        "status": "NOT_ADOPTED",
        "reason": rto_review["conclusion"]["statement"],
        "production_artifact_preserved": True,
    }

all_statuses = [item["status"] for item in report["targets"].values()]
all_statuses.extend(
    item["status"] for key, item in report["subsystems"].items()
    if key != "RTO_PPO_REPLACEMENT"
)
report["status"] = "PASSED" if all(status == "PASSED" for status in all_statuses) else "FAILED"
if report["status"] != "PASSED":
    report["failed_sections"] = {
        key: value.get("status")
        for key, value in {**report["targets"], **report["subsystems"]}.items()
        if value.get("status") != "PASSED" and value.get("status") != "NOT_ADOPTED"
    }

(RESULTS / "acceptance_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
summary["acceptance_report"] = "results/model_optimization/acceptance_report.json"
summary["acceptance_status"] = report["status"]
summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
raise SystemExit(0 if report["status"] == "PASSED" else 1)
