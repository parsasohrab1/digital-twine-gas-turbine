"""
Digital Twin Gas Turbine validation module for RTO.
Data-driven surrogate with temporal holdout, residual metrics,
uncertainty estimates, and configurable operational limits.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)

DEFAULT_FEATURE_COLS = [
    "Pressure_In",
    "Temperature_In",
    "Flow_Rate",
    "Load_Factor",
    "Ambient_Temperature",
]
DEFAULT_OUTPUT_COLS = ["Efficiency", "Power_Consumption", "Vibration", "Pressure_Out"]

# Documented default ops limits (override via DIGITAL_TWIN_LIMITS_PATH JSON)
DEFAULT_LIMITS = {
    "Vibration": {"max": 1.5, "hard_max": 2.0, "max_delta": 0.3},
    "Efficiency": {"min": 0.75, "hard_min": 0.0, "hard_max": 1.0, "max_delta": 0.1},
    "Power_Consumption": {"max": 8000, "hard_max": 10000},
}

MIN_TRAINING_SAMPLES = int(os.getenv("DIGITAL_TWIN_MIN_SAMPLES", "100"))


@dataclass
class ModelMetrics:
    mae: float
    rmse: float
    r2: float
    residual_std: float
    n_train: int
    n_test: int


@dataclass
class DigitalTwinReport:
    metrics: Dict[str, ModelMetrics] = field(default_factory=dict)
    rejected_incomplete_rows: int = 0
    architecture: str = "data-driven-rf"
    notes: List[str] = field(default_factory=list)


class DigitalTwin:
    """
    Digital Twin Gas Turbine surrogate for compressor system.
    Primarily data-driven (RandomForest). Physics/hybrid extension is optional.
    """

    def __init__(self, limits: Optional[Dict] = None):
        self.models: Dict[str, RandomForestRegressor] = {}
        self.scaler = StandardScaler()
        self.initialized = False
        self.feature_cols = list(DEFAULT_FEATURE_COLS)
        self.output_cols = list(DEFAULT_OUTPUT_COLS)
        self.limits = limits or self._load_limits()
        self.residual_std: Dict[str, float] = {}
        self.last_report: Optional[DigitalTwinReport] = None
        self.min_samples = MIN_TRAINING_SAMPLES

    @staticmethod
    def _load_limits() -> Dict:
        path = os.getenv("DIGITAL_TWIN_LIMITS_PATH")
        if path and Path(path).is_file():
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        return dict(DEFAULT_LIMITS)

    def initialize(self, historical_data: pd.DataFrame) -> DigitalTwinReport:
        """
        Train models with temporal holdout validation.
        Incomplete feature/target rows are dropped (not zero-filled).
        """
        report = DigitalTwinReport(
            notes=[
                "Model is data-driven RandomForest; not a full physics twin.",
                "Independent field validation required before live control write.",
            ]
        )
        try:
            missing_features = [c for c in self.feature_cols if c not in historical_data.columns]
            if missing_features:
                raise ValueError(f"Missing required feature columns: {missing_features}")

            work = historical_data.copy()
            if "Time" in work.columns:
                work = work.sort_values("Time")
            elif "_time" in work.columns:
                work = work.sort_values("_time")

            before = len(work)
            work = work.dropna(subset=self.feature_cols)
            report.rejected_incomplete_rows = before - len(work)

            X_all = work[self.feature_cols]
            self.scaler.fit(X_all)
            X_scaled_all = pd.DataFrame(
                self.scaler.transform(X_all), columns=self.feature_cols, index=X_all.index
            )

            for output_col in self.output_cols:
                if output_col not in work.columns:
                    continue

                y = work[output_col]
                mask = y.notna()
                X = X_scaled_all.loc[mask]
                y = y.loc[mask]

                if len(X) < self.min_samples:
                    logger.warning(
                        "Skipping %s: only %s samples (min=%s)",
                        output_col,
                        len(X),
                        self.min_samples,
                    )
                    report.notes.append(
                        f"{output_col}: insufficient samples ({len(X)} < {self.min_samples})"
                    )
                    continue

                # Temporal split: last 20% holdout
                split_idx = max(int(len(X) * 0.8), self.min_samples // 2)
                X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
                y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

                if len(X_test) < 5:
                    X_train, X_test = X, X
                    y_train, y_test = y, y

                model = RandomForestRegressor(
                    n_estimators=100,
                    random_state=42,
                    min_samples_leaf=2,
                    n_jobs=-1,
                )
                model.fit(X_train, y_train)

                # Time-series cross-validation (diagnostic)
                if len(X_train) >= 50:
                    tscv = TimeSeriesSplit(n_splits=min(3, max(2, len(X_train) // 50)))
                    cv_maes = []
                    for tr, te in tscv.split(X_train):
                        m = RandomForestRegressor(
                            n_estimators=50, random_state=42, min_samples_leaf=2
                        )
                        m.fit(X_train.iloc[tr], y_train.iloc[tr])
                        pred = m.predict(X_train.iloc[te])
                        cv_maes.append(mean_absolute_error(y_train.iloc[te], pred))
                    report.notes.append(
                        f"{output_col}: TimeSeriesSplit MAE mean={float(np.mean(cv_maes)):.4f}"
                    )

                y_pred = model.predict(X_test)
                residuals = y_test.values - y_pred
                residual_std = float(np.std(residuals)) if len(residuals) else 0.0
                metrics = ModelMetrics(
                    mae=float(mean_absolute_error(y_test, y_pred)),
                    rmse=float(np.sqrt(mean_squared_error(y_test, y_pred))),
                    r2=float(r2_score(y_test, y_pred)) if len(np.unique(y_test)) > 1 else 0.0,
                    residual_std=residual_std,
                    n_train=len(X_train),
                    n_test=len(X_test),
                )
                report.metrics[output_col] = metrics
                self.residual_std[output_col] = residual_std
                self.models[output_col] = model
                logger.info(
                    "Digital Twin model %s: MAE=%.4f RMSE=%.4f R2=%.4f residual_std=%.4f",
                    output_col,
                    metrics.mae,
                    metrics.rmse,
                    metrics.r2,
                    metrics.residual_std,
                )

            self.initialized = bool(self.models)
            self.last_report = report
            if self.initialized:
                logger.info("✅ Digital Twin initialized with %s output models", len(self.models))
            else:
                logger.error("❌ Digital Twin initialization failed: no models trained")
            return report
        except Exception as e:
            logger.error("❌ Failed to initialize Digital Twin: %s", e)
            self.initialized = False
            report.notes.append(str(e))
            self.last_report = report
            return report

    def _build_feature_vector(self, simulation_state: Dict) -> Optional[np.ndarray]:
        """Reject incomplete inputs instead of silently defaulting."""
        values = []
        for col in self.feature_cols:
            if col not in simulation_state or simulation_state[col] is None:
                return None
            try:
                values.append(float(simulation_state[col]))
            except (TypeError, ValueError):
                return None
        raw = np.array(values, dtype=float).reshape(1, -1)
        return self.scaler.transform(raw)

    def simulate_action(
        self, current_state: Dict, proposed_action: Dict
    ) -> Tuple[Dict, bool, str]:
        if not self.initialized:
            return (
                {},
                False,
                "Digital Twin not initialized. Cannot validate action.",
            )

        try:
            simulation_state = current_state.copy()
            simulation_state.update(proposed_action)

            features = self._build_feature_vector(simulation_state)
            if features is None:
                return {}, False, "Incomplete input state; required features missing"

            predicted_state: Dict = {}
            uncertainty: Dict = {}
            all_predictions_valid = True

            for output_col, model in self.models.items():
                try:
                    if hasattr(model, "estimators_"):
                        tree_preds = np.array(
                            [est.predict(features)[0] for est in model.estimators_]
                        )
                        prediction = float(np.mean(tree_preds))
                        ensemble_std = float(np.std(tree_preds))
                    else:
                        prediction = float(model.predict(features)[0])
                        ensemble_std = self.residual_std.get(output_col, 0.0)

                    residual_std = self.residual_std.get(output_col, 0.0)
                    unc = float(np.sqrt(ensemble_std**2 + residual_std**2))
                    predicted_state[output_col] = prediction
                    uncertainty[output_col] = {
                        "std": unc,
                        "ci95_low": prediction - 1.96 * unc,
                        "ci95_high": prediction + 1.96 * unc,
                    }

                    limits = self.limits.get(output_col, {})
                    if output_col == "Efficiency":
                        hard_min = limits.get("hard_min", 0.0)
                        hard_max = limits.get("hard_max", 1.0)
                        if prediction < hard_min or prediction > hard_max:
                            all_predictions_valid = False
                    elif output_col == "Vibration":
                        if prediction > limits.get("hard_max", 2.0):
                            all_predictions_valid = False
                    elif output_col == "Power_Consumption":
                        if prediction > limits.get("hard_max", 10000):
                            all_predictions_valid = False
                except Exception as e:
                    logger.warning("Prediction error for %s: %s", output_col, e)
                    all_predictions_valid = False

            predicted_state["_uncertainty"] = uncertainty
            is_safe, safety_message = self._validate_safety(predicted_state, current_state)

            if not all_predictions_valid:
                is_safe = False
                safety_message = "Predicted values outside acceptable bounds"

            return predicted_state, is_safe, safety_message

        except Exception as e:
            logger.error("Error simulating action: %s", e)
            return {}, False, "Simulation error"

    def _validate_safety(self, predicted_state: Dict, current_state: Dict) -> Tuple[bool, str]:
        vib_limits = self.limits.get("Vibration", {})
        if "Vibration" in predicted_state:
            if predicted_state["Vibration"] > vib_limits.get("max", 1.5):
                return False, f"Predicted vibration exceeds safety limit ({vib_limits.get('max', 1.5)})"

        eff_limits = self.limits.get("Efficiency", {})
        if "Efficiency" in predicted_state:
            if predicted_state["Efficiency"] < eff_limits.get("min", 0.75):
                return False, f"Predicted efficiency below minimum ({eff_limits.get('min', 0.75)})"

        power_limits = self.limits.get("Power_Consumption", {})
        if "Power_Consumption" in predicted_state:
            if predicted_state["Power_Consumption"] > power_limits.get("max", 8000):
                return False, f"Predicted power exceeds limit ({power_limits.get('max', 8000)} kW)"

        for key in ["Vibration", "Efficiency", "Power_Consumption"]:
            if key in predicted_state and key in current_state and current_state[key] is not None:
                try:
                    change = abs(predicted_state[key] - float(current_state[key]))
                except (TypeError, ValueError):
                    continue
                max_delta = self.limits.get(key, {}).get("max_delta")
                if max_delta is not None and change > max_delta:
                    return False, f"Large change in {key} ({change:.2f})"

        return True, "Action validated successfully"

    def efficiency_gain(
        self, current_state: Dict, proposed_action: Dict
    ) -> Optional[float]:
        """Return predicted efficiency delta (fraction) from twin, or None if unavailable."""
        if "Efficiency" not in self.models:
            return None
        baseline, ok_b, _ = self.simulate_action(current_state, {})
        proposed, ok_p, _ = self.simulate_action(current_state, proposed_action)
        if not ok_b or not ok_p:
            return None
        if "Efficiency" not in baseline or "Efficiency" not in proposed:
            return None
        return float(proposed["Efficiency"] - baseline["Efficiency"])
