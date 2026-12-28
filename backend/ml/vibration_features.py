"""Shared feature engineering for one-step-ahead vibration forecasting."""
from __future__ import annotations

import numpy as np

TRANSFORMER_INPUT_FEATURES = (
    "Pressure_In",
    "Temperature_In",
    "Flow_Rate",
    "Pressure_Out",
    "Temperature_Out",
    "Efficiency",
)
VIBRATION_HISTORY_WINDOWS = (3, 5, 10, 30, 60)
VIBRATION_MODEL_FEATURES = (
    "transformer_output",
    "vibration_lag_1",
    "vibration_lag_2",
    "vibration_lag_3",
    "vibration_lag_6",
    "vibration_lag_10",
    "vibration_mean_3", "vibration_std_3",
    "vibration_mean_5", "vibration_std_5",
    "vibration_mean_10", "vibration_std_10",
    "vibration_mean_30", "vibration_std_30",
    "vibration_mean_60", "vibration_std_60",
    "vibration_delta_1", "vibration_delta_5",
    "vibration_slope_10",
)
WINDOW_SIZE = 60


def build_vibration_features(transformer_output: float, vibration_history) -> np.ndarray:
    """Build the fixed-order hybrid feature vector using past observations only."""
    history = np.asarray(vibration_history, dtype=np.float64).reshape(-1)
    if history.size < WINDOW_SIZE:
        raise ValueError(f"At least {WINDOW_SIZE} historical vibration values are required.")
    if not np.isfinite(history[-WINDOW_SIZE:]).all() or not np.isfinite(transformer_output):
        raise ValueError("Vibration history and transformer output must be finite.")
    recent = history[-WINDOW_SIZE:]
    values = [
        float(transformer_output),
        float(recent[-1]), float(recent[-2]), float(recent[-3]),
        float(recent[-6]), float(recent[-10]),
    ]
    for window in VIBRATION_HISTORY_WINDOWS:
        chunk = recent[-window:]
        values.extend((float(chunk.mean()), float(chunk.std(ddof=0))))
    values.extend((
        float(recent[-1] - recent[-2]),
        float(recent[-1] - recent[-6]),
        float(np.polyfit(np.arange(10, dtype=np.float64), recent[-10:], 1)[0]),
    ))
    result = np.asarray(values, dtype=np.float32)
    if result.shape != (len(VIBRATION_MODEL_FEATURES),):
        raise RuntimeError("Vibration feature schema mismatch.")
    return result
