"""
Digital Twin validation module for RTO.
Simulates RTO actions before execution to validate outcomes.
Implements FR-342 requirement.

Safety contract (fail-closed):
- A twin that was never initialized, or was initialized without every
  essential output model, never validates actions.
- Missing, non-numeric, NaN or infinite inputs are rejected, never defaulted.
- A prediction that is missing, non-finite or out of physical bounds makes the
  action unsafe - the absence of a valid prediction is never treated as safe.
"""

import numpy as np
import pandas as pd
from typing import Dict, Optional, Tuple
import logging
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler

from backend.core.config import RTO_CONSTRAINTS

logger = logging.getLogger(__name__)

FEATURE_COLS = [
    "Pressure_In",
    "Temperature_In",
    "Flow_Rate",
    "Load_Factor",
    "Ambient_Temperature",
]

# Outputs the twin must be able to simulate to validate any action.
ESSENTIAL_OUTPUT_COLS = ["Efficiency", "Power_Consumption", "Vibration"]

# Optional output simulated when the column is available in the data.
OPTIONAL_OUTPUT_COLS = ["Pressure_Out"]

MIN_ROWS_PER_MODEL = 10


class DigitalTwin:
    """
    Digital Twin for compressor system.
    Uses physics-based and data-driven models to simulate system behavior.
    """

    def __init__(self):
        """Initialize Digital Twin with simulation models."""
        self.models = {}
        self.scaler = StandardScaler()
        self.initialized = False

    def initialize(self, historical_data: pd.DataFrame):
        """
        Initialize Digital Twin with historical data.

        The twin only becomes usable when every essential output model could be
        trained on valid data. Any incomplete initialization leaves the twin
        uninitialized (fail-closed).

        Args:
            historical_data: Historical sensor and control data

        Raises:
            ValueError: If the data is unusable or essential models are missing.
        """
        self.initialized = False
        self.models = {}
        try:
            if historical_data is None or len(historical_data) == 0:
                raise ValueError("Historical data is empty")

            missing_features = [c for c in FEATURE_COLS if c not in historical_data.columns]
            if missing_features:
                raise ValueError(f"Historical data missing required features: {missing_features}")

            numeric_data = historical_data[FEATURE_COLS].apply(
                pd.to_numeric, errors="coerce"
            )
            finite_mask = np.isfinite(numeric_data.to_numpy(dtype=float)).all(axis=1)
            clean_features = numeric_data[finite_mask]

            if len(clean_features) <= MIN_ROWS_PER_MODEL:
                raise ValueError(
                    f"Only {len(clean_features)} fully-valid rows available; "
                    f"at least {MIN_ROWS_PER_MODEL + 1} are required to train the twin"
                )

            # Train models for key outputs. Output columns that are entirely
            # absent from the data are skipped here and reported by the
            # essential-model check below (fail-closed).
            output_cols = ESSENTIAL_OUTPUT_COLS + [
                c for c in OPTIONAL_OUTPUT_COLS if c in historical_data.columns
            ]

            for output_col in output_cols:
                if output_col not in historical_data.columns:
                    continue
                y = pd.to_numeric(historical_data[output_col], errors="coerce")[finite_mask]
                mask = y.notna()
                X = clean_features[mask]
                y = y[mask]

                if len(X) > MIN_ROWS_PER_MODEL:
                    model = RandomForestRegressor(n_estimators=50, random_state=42)
                    model.fit(X, y)
                    self.models[output_col] = model

            missing_models = [c for c in ESSENTIAL_OUTPUT_COLS if c not in self.models]
            if missing_models:
                raise ValueError(
                    f"Essential simulation models could not be trained: {missing_models}"
                )

            self.scaler.fit(clean_features)
            self.initialized = True
            logger.info("✅ Digital Twin initialized successfully")
        except Exception as e:
            self.initialized = False
            self.models = {}
            logger.error(f"❌ Failed to initialize Digital Twin: {e}")
            raise

    def simulate_action(
        self, current_state: Dict, proposed_action: Dict
    ) -> Tuple[Dict, bool, str]:
        """
        Simulate the outcome of a proposed control action.

        Args:
            current_state: Current system state (sensor readings)
            proposed_action: Proposed control action (e.g., {"Load_Factor": 0.85})

        Returns:
            Tuple of (predicted_state, is_safe, validation_message)
        """
        if not self.initialized:
            return (
                {},
                False,
                "Digital Twin not initialized. Cannot validate action.",
            )

        try:
            # Combine current state with proposed action
            simulation_state = dict(current_state or {})
            simulation_state.update(proposed_action or {})

            # Fail-closed input validation: every feature must be present,
            # numeric and finite. Missing values are never defaulted.
            missing = [c for c in FEATURE_COLS if c not in simulation_state]
            if missing:
                return {}, False, f"Missing state features: {missing}"

            features_list = []
            for col in FEATURE_COLS:
                try:
                    value = float(simulation_state[col])
                except (TypeError, ValueError):
                    return {}, False, f"State feature {col} is not numeric"
                if not np.isfinite(value):
                    return {}, False, f"State feature {col} is not finite (NaN/Infinity)"
                features_list.append(value)

            # The proposed load factor must respect the operating envelope.
            lf_min = float(RTO_CONSTRAINTS["LOAD_FACTOR_MIN"])
            lf_max = float(RTO_CONSTRAINTS["LOAD_FACTOR_MAX"])
            proposed_lf = features_list[FEATURE_COLS.index("Load_Factor")]
            if not lf_min <= proposed_lf <= lf_max:
                return (
                    {},
                    False,
                    f"Proposed Load_Factor {proposed_lf:.3f} outside operating "
                    f"envelope [{lf_min}, {lf_max}]",
                )

            features = np.array([features_list], dtype=float)

            # Predict outcomes
            predicted_state = {}
            all_predictions_valid = True

            if not self.models:
                # No models to simulate with - cannot claim safety.
                return {}, False, "Digital Twin has no simulation models"

            for output_col, model in self.models.items():
                try:
                    prediction = model.predict(features)[0]
                    prediction = float(prediction)
                    if not np.isfinite(prediction):
                        logger.warning(f"Non-finite prediction for {output_col}")
                        all_predictions_valid = False
                        continue
                    predicted_state[output_col] = prediction

                    # Validate predictions are within reasonable bounds
                    if output_col == "Efficiency" and (prediction < 0.0 or prediction > 1.0):
                        all_predictions_valid = False
                    elif output_col == "Vibration" and prediction > 2.0:  # Safety limit
                        all_predictions_valid = False
                    elif output_col == "Power_Consumption" and prediction > 10000:
                        all_predictions_valid = False
                except Exception as e:
                    logger.warning(f"Prediction error for {output_col}: {e}")
                    all_predictions_valid = False

            # Every essential prediction must be present and valid before the
            # action can be confirmed safe.
            missing_predictions = [
                c for c in ESSENTIAL_OUTPUT_COLS if c not in predicted_state
            ]
            if missing_predictions:
                return (
                    predicted_state,
                    False,
                    f"Missing or invalid predictions for: {missing_predictions}",
                )

            # Safety validation only runs on a complete, valid prediction set
            is_safe, safety_message = self._validate_safety(predicted_state, current_state or {})

            if not all_predictions_valid:
                is_safe = False
                safety_message = "Predicted values outside acceptable bounds"

            return predicted_state, is_safe, safety_message

        except Exception as e:
            logger.error(f"Error simulating action: {e}")
            return {}, False, f"Simulation error: {str(e)}"

    def _validate_safety(self, predicted_state: Dict, current_state: Dict) -> Tuple[bool, str]:
        """
        Validate that predicted state is safe.

        Returns:
            (is_safe, message)
        """
        # Fail-closed on non-finite predictions
        for key, value in predicted_state.items():
            try:
                if not np.isfinite(float(value)):
                    return False, f"Predicted {key} is not finite"
            except (TypeError, ValueError):
                return False, f"Predicted {key} is not numeric"

        # Check vibration limits
        if "Vibration" in predicted_state:
            if predicted_state["Vibration"] > 1.5:  # Emergency shutdown limit
                return False, "Predicted vibration exceeds safety limit (1.5)"

        # Check efficiency
        if "Efficiency" in predicted_state:
            if predicted_state["Efficiency"] < 0.75:  # Minimum efficiency
                return False, "Predicted efficiency below minimum (0.75)"

        # Check power consumption
        if "Power_Consumption" in predicted_state:
            if predicted_state["Power_Consumption"] > 8000:  # Max power
                return False, "Predicted power consumption exceeds limit (8000 kW)"

        # Check for large changes (stability)
        for key in ["Vibration", "Efficiency", "Power_Consumption"]:
            if key in predicted_state and key in current_state:
                try:
                    change = abs(float(predicted_state[key]) - float(current_state[key]))
                except (TypeError, ValueError):
                    return False, f"Non-numeric current value for {key}"
                if not np.isfinite(change):
                    return False, f"Non-finite change in {key}"
                if key == "Vibration" and change > 0.3:
                    return False, f"Large change in {key} ({change:.2f})"
                elif key == "Efficiency" and change > 0.1:
                    return False, f"Large change in {key} ({change:.2f})"

        return True, "Action validated successfully"
