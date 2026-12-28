"""Stateful, one-step-ahead vibration inference using the shipped ONNX Transformer."""
from __future__ import annotations

import logging
import re
from collections import deque
from pathlib import Path
from typing import Dict, List, Optional

import joblib
import numpy as np
import onnxruntime as ort

from backend.core.database import CompressorDatabase
from backend.ml.vibration_features import (
    TRANSFORMER_INPUT_FEATURES, VIBRATION_MODEL_FEATURES,
    WINDOW_SIZE, build_vibration_features,
)


class VibrationPredictor:
    """Predict the next vibration observation from the previous 60 sensor rows."""

    def __init__(
        self,
        db_config: Dict,
        model_path: str,
        scaler_mean_path: str,
        scaler_scale_path: str,
        window_size: int = WINDOW_SIZE,
        hybrid_model_path: Optional[str] = None,
    ):
        if not db_config or not all((model_path, scaler_mean_path, scaler_scale_path)):
            raise ValueError("db_config and model/scaler paths are required.")
        if window_size != WINDOW_SIZE:
            raise ValueError(f"The exported Transformer requires a {WINDOW_SIZE}-row window.")
        table = db_config.get("table", "compressor_data")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table):
            raise ValueError("Unsafe database table identifier.")

        self.db = CompressorDatabase(**db_config)
        self.window_size = window_size
        self.data_window = deque(maxlen=window_size)
        self.vibration_history = deque(maxlen=window_size)
        self.logger = logging.getLogger("VibrationPredictor")

        self.model = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
        self.input_name = self.model.get_inputs()[0].name
        self.output_name = self.model.get_outputs()[0].name
        input_shape = self.model.get_inputs()[0].shape
        if len(input_shape) != 3 or input_shape[-1] != len(TRANSFORMER_INPUT_FEATURES):
            raise ValueError(f"Unexpected Transformer input shape: {input_shape}")

        self.scaler_mean = np.asarray(np.load(scaler_mean_path), dtype=np.float32)
        self.scaler_scale = np.asarray(np.load(scaler_scale_path), dtype=np.float32)
        if self.scaler_mean.shape != (6,) or self.scaler_scale.shape != (6,):
            raise ValueError("Transformer scaler must contain six input features.")
        if not np.isfinite(self.scaler_mean).all() or not np.isfinite(self.scaler_scale).all():
            raise ValueError("Transformer scaler contains non-finite values.")
        if np.any(self.scaler_scale <= 0):
            raise ValueError("Transformer scaler values must be positive.")

        bundle_path = Path(hybrid_model_path) if hybrid_model_path else (
            Path(model_path).with_name("vibration_hybrid_regressor.joblib")
        )
        self.hybrid_bundle = joblib.load(bundle_path)
        if self.hybrid_bundle.get("feature_names") != list(VIBRATION_MODEL_FEATURES):
            raise ValueError("Hybrid model feature schema does not match this predictor.")
        if self.hybrid_bundle.get("window_size") != self.window_size:
            raise ValueError("Hybrid model and Transformer window sizes differ.")
        self.hybrid_model = self.hybrid_bundle["model"]

    def _sensor_vector(self, record: Dict) -> np.ndarray:
        try:
            values = np.asarray(
                [float(record[name]) for name in TRANSFORMER_INPUT_FEATURES],
                dtype=np.float32,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Record is missing a valid Transformer input: {exc}") from exc
        if not np.isfinite(values).all():
            raise ValueError("Transformer input features must be finite.")
        return (values - self.scaler_mean) / self.scaler_scale

    def _actual_vibration(self, record: Dict) -> float:
        try:
            value = float(record["Vibration"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Each history record must contain a numeric Vibration value.") from exc
        if not np.isfinite(value):
            raise ValueError("Vibration history must be finite.")
        return value

    def _append_history(self, record: Dict) -> None:
        self.data_window.append(self._sensor_vector(record))
        self.vibration_history.append(self._actual_vibration(record))

    def _fill_initial_window(self) -> None:
        """Seed rolling histories from chronological database records."""
        self.data_window.clear()
        self.vibration_history.clear()
        for record in self.db._data:
            self._append_history(record)
        if len(self.data_window) != self.window_size:
            raise ValueError(
                f"Expected {self.window_size} initial rows; loaded {len(self.data_window)}."
            )

    def initialize(self) -> bool:
        """Connect and seed the predictor from the latest 60 historical records."""
        if not self.db.connect():
            return False
        query = f"SELECT * FROM {self.db.table} ORDER BY Time DESC LIMIT {self.window_size}"
        if not self.db.load_data(query=query):
            return False
        self.db._data.reverse()
        self._fill_initial_window()
        return True

    def predict_latest(self) -> Optional[Dict]:
        """Predict the newest stored row using the 60 rows immediately before it."""
        if not self.db.connection and not self.db.connect():
            raise ConnectionError("Failed to connect to the compressor database.")
        query = f"SELECT * FROM {self.db.table} ORDER BY Time DESC LIMIT {self.window_size + 1}"
        if not self.db.load_data(query=query):
            raise ValueError("Failed to load the latest vibration history.")
        rows = list(reversed(self.db._data))
        if len(rows) < self.window_size + 1:
            self.logger.warning("Not enough records for a one-step vibration prediction.")
            return None
        self.db._data = rows[:-1]
        self._fill_initial_window()
        return self.predict_record(rows[-1])

    def predict_record(self, record: Dict) -> Dict:
        """Predict this record from prior observations, then advance the state."""
        if len(self.data_window) != self.window_size or len(self.vibration_history) != self.window_size:
            raise RuntimeError("Call initialize() or supply 60 historical records before prediction.")
        sequence = np.asarray(self.data_window, dtype=np.float32)[None, :, :]
        transformer_value = float(
            np.asarray(self.model.run([self.output_name], {self.input_name: sequence})[0]).reshape(-1)[0]
        )
        hybrid_features = build_vibration_features(
            transformer_value, list(self.vibration_history)
        )[None, :]
        prediction = float(np.asarray(self.hybrid_model.predict(hybrid_features)).reshape(-1)[0])
        if not np.isfinite(prediction):
            raise RuntimeError("Vibration model returned a non-finite prediction.")
        actual = self._actual_vibration(record)
        result = {
            "time": record.get("Time", record.get("Timestamp")),
            "predicted_vibration": prediction,
            "actual_vibration": actual,
            "absolute_error": abs(prediction - actual),
            "transformer_output": transformer_value,
        }
        self._append_history(record)
        return result

    def _process_record(self, record: Dict) -> Optional[Dict]:
        """Process one chronological row; returns None during initial warm-up."""
        if len(self.data_window) < self.window_size:
            self._append_history(record)
            return None
        return self.predict_record(record)

    def predict_all(self) -> List[Dict]:
        """Run chronological one-step-ahead predictions for all database records."""
        if not self.db.connection and not self.db.connect():
            raise ConnectionError("Failed to connect to the compressor database.")
        query = f"SELECT * FROM {self.db.table} ORDER BY Time ASC"
        if not self.db.load_data(query=query):
            raise ValueError("Failed to load compressor history.")
        self.data_window.clear()
        self.vibration_history.clear()
        results = []
        for record in self.db._data:
            result = self._process_record(record)
            if result is not None:
                results.append(result)
        self.logger.info("Generated %d vibration predictions.", len(results))
        return results

    def close(self) -> None:
        """Close the database connection."""
        self.db.close()
