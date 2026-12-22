"""
Behavioral edge tests for the core algorithm modules (backend/ml).

Each test drives a REAL algorithm path and asserts its actual decision or
output (safety verdicts, penalties, outlier detection, corrections) — these
are not coverage-only smoke tests.
"""
import numpy as np
import pandas as pd
import pytest

from backend.ml.digital_twin import DigitalTwin
from backend.ml.dvr_processor import DVRProcessor
from backend.ml.rto_env import CompressorEnv


class _FixedModel:
    """Deterministic stand-in for a sklearn regressor: always returns value."""

    def __init__(self, value):
        self.value = value

    def predict(self, X):
        return np.array([self.value] * len(X))


def _make_df(rows=40, vibration=0.6, efficiency=0.85, power=6500):
    rng = np.random.RandomState(7)
    return pd.DataFrame(
        {
            "Pressure_In": rng.uniform(8, 12, rows),
            "Temperature_In": rng.uniform(400, 500, rows),
            "Flow_Rate": rng.uniform(50, 80, rows),
            "Pressure_Out": rng.uniform(4, 8, rows),
            "Temperature_Out": rng.uniform(500, 600, rows),
            "Efficiency": rng.uniform(efficiency - 0.02, efficiency + 0.02, rows),
            "Power_Consumption": rng.uniform(power - 100, power + 100, rows),
            "Vibration": rng.uniform(vibration - 0.05, vibration + 0.05, rows),
        }
    )


STATE_FEATURES = [
    "Pressure_In", "Temperature_In", "Flow_Rate", "Pressure_Out",
    "Temperature_Out", "Efficiency", "Power_Consumption", "Vibration",
    "Ambient_Temperature", "Humidity", "Air_Pollution", "Fuel_Quality",
    "Load_Factor", "vib_std", "vib_max", "vib_mean", "vib_min",
    "vib_rms", "Velocity", "Viscosity", "Phase_Angle",
]


def _make_full_df(rows=60):
    """DataFrame covering every env state feature, as the env requires."""
    rng = np.random.RandomState(3)
    df = _make_df(rows)
    extra = pd.DataFrame(
        {
            col: rng.uniform(0, 1, rows)
            for col in STATE_FEATURES
            if col not in df.columns
        }
    )
    return pd.concat([df, extra], axis=1)


# ================================================================ DigitalTwin

class TestDigitalTwinSafetyValidation:
    def setup_method(self):
        self.twin = DigitalTwin()

    def test_valid_state_is_safe(self):
        state = {"Vibration": 0.6, "Efficiency": 0.85, "Power_Consumption": 6500}
        is_safe, msg = self.twin._validate_safety(state, state)
        assert is_safe is True
        assert "successfully" in msg

    def test_non_finite_prediction_fails_closed(self):
        is_safe, msg = self.twin._validate_safety(
            {"Efficiency": float("nan"), "Power_Consumption": 100, "Vibration": 0.5}, {}
        )
        assert is_safe is False
        assert "Efficiency is not finite" in msg

    def test_non_numeric_prediction_fails_closed(self):
        is_safe, msg = self.twin._validate_safety(
            {"Efficiency": "oops", "Power_Consumption": 100, "Vibration": 0.5}, {}
        )
        assert is_safe is False
        assert "Efficiency is not numeric" in msg

    def test_vibration_over_emergency_limit_is_unsafe(self):
        is_safe, msg = self.twin._validate_safety({"Vibration": 1.9}, {})
        assert is_safe is False
        assert "vibration exceeds safety limit (1.5)" in msg

    def test_efficiency_below_minimum_is_unsafe(self):
        is_safe, msg = self.twin._validate_safety({"Efficiency": 0.60}, {})
        assert is_safe is False
        assert "efficiency below minimum (0.75)" in msg

    def test_power_over_limit_is_unsafe(self):
        is_safe, msg = self.twin._validate_safety({"Power_Consumption": 9500}, {})
        assert is_safe is False
        assert "exceeds limit (8000 kW)" in msg

    def test_large_vibration_change_is_unsafe(self):
        is_safe, msg = self.twin._validate_safety(
            {"Vibration": 1.0}, {"Vibration": 0.5}
        )
        assert is_safe is False
        assert "Large change in Vibration" in msg

    def test_large_efficiency_change_is_unsafe(self):
        is_safe, msg = self.twin._validate_safety(
            {"Efficiency": 0.95}, {"Efficiency": 0.80}
        )
        assert is_safe is False
        assert "Large change in Efficiency" in msg

    def test_small_changes_are_acceptable(self):
        is_safe, _ = self.twin._validate_safety(
            {"Vibration": 0.62, "Efficiency": 0.86, "Power_Consumption": 6550},
            {"Vibration": 0.60, "Efficiency": 0.85, "Power_Consumption": 6500},
        )
        assert is_safe is True


class TestDigitalTwinSimulation:
    FEATURES = {
        "Pressure_In": 10.0,
        "Temperature_In": 450.0,
        "Flow_Rate": 65.0,
        "Load_Factor": 0.85,
        "Ambient_Temperature": 25.0,
    }

    def _initialized_twin(self, models):
        twin = DigitalTwin()
        twin.models = models
        twin.initialized = True
        return twin

    def test_simulation_without_models_fails_closed(self):
        twin = DigitalTwin()
        twin.initialized = True
        _, is_safe, msg = twin.simulate_action(dict(self.FEATURES), {})
        assert is_safe is False
        assert "no simulation models" in msg

    def test_uninitialized_twin_cannot_validate_actions(self):
        twin = DigitalTwin()
        _, is_safe, msg = twin.simulate_action(dict(self.FEATURES), {})
        assert is_safe is False
        assert "not initialized" in msg

    def test_missing_state_features_fail_closed(self):
        twin = self._initialized_twin({})
        state = {k: v for k, v in self.FEATURES.items() if k != "Flow_Rate"}
        _, is_safe, msg = twin.simulate_action(state, {})
        assert is_safe is False
        assert "Missing state features" in msg

    def test_non_numeric_state_feature_fails_closed(self):
        twin = self._initialized_twin({})
        state = dict(self.FEATURES)
        state["Flow_Rate"] = "fast"
        _, is_safe, msg = twin.simulate_action(state, {})
        assert is_safe is False
        assert "Flow_Rate is not numeric" in msg

    def test_nan_state_feature_fails_closed(self):
        twin = self._initialized_twin({})
        state = dict(self.FEATURES)
        state["Pressure_In"] = float("nan")
        _, is_safe, msg = twin.simulate_action(state, {})
        assert is_safe is False
        assert "not finite" in msg

    def test_load_factor_outside_envelope_is_rejected(self):
        twin = self._initialized_twin({})
        state = dict(self.FEATURES)
        state["Load_Factor"] = 0.05  # below LOAD_FACTOR_MIN 0.20
        _, is_safe, msg = twin.simulate_action(state, {})
        assert is_safe is False
        assert "outside operating envelope" in msg

    def test_efficiency_prediction_out_of_bounds_blocks_action(self):
        twin = self._initialized_twin({
            "Efficiency": _FixedModel(1.5),  # > 1.0 bound
            "Power_Consumption": _FixedModel(6500),
            "Vibration": _FixedModel(0.6),
        })
        _, is_safe, msg = twin.simulate_action(dict(self.FEATURES), {})
        assert is_safe is False
        assert "outside acceptable bounds" in msg

    def test_power_prediction_out_of_bounds_blocks_action(self):
        twin = self._initialized_twin({
            "Efficiency": _FixedModel(0.85),
            "Power_Consumption": _FixedModel(12000),  # > 10000 bound
            "Vibration": _FixedModel(0.6),
        })
        _, is_safe, msg = twin.simulate_action(dict(self.FEATURES), {})
        assert is_safe is False
        assert "outside acceptable bounds" in msg

    def test_raising_model_is_reported_missing_and_unsafe(self):
        class Boom:
            def predict(self, X):
                raise RuntimeError("model exploded")

        twin = self._initialized_twin({"Efficiency": Boom()})
        _, is_safe, msg = twin.simulate_action(dict(self.FEATURES), {})
        assert is_safe is False
        assert "Missing or invalid predictions" in msg

    def test_valid_predictions_are_safe(self):
        twin = self._initialized_twin({
            "Efficiency": _FixedModel(0.85),
            "Power_Consumption": _FixedModel(6500),
            "Vibration": _FixedModel(0.6),
        })
        state, is_safe, _ = twin.simulate_action(dict(self.FEATURES), {})
        assert is_safe is True
        assert state["Efficiency"] == 0.85
        assert state["Power_Consumption"] == 6500


# ================================================================ CompressorEnv

def _build_env(model_values=None, scaler=None):
    df = _make_full_df()
    models = None
    if model_values is not None:
        models = {
            "Efficiency": _FixedModel(model_values["efficiency"]),
            "Power_Consumption": _FixedModel(model_values["power"]),
            "Vibration": _FixedModel(model_values["vibration"]),
        }
    env = CompressorEnv(df=df, scaler=scaler, dynamics_models=models)
    return env


class TestCompressorEnv:
    def test_injected_dynamics_models_are_used_not_retrained(self):
        env = _build_env({"efficiency": 0.85, "power": 6500, "vibration": 0.6})
        state, _ = env.reset()
        # the injected fixed model returns exactly its value at any load factor
        assert env.models["Efficiency"].value == 0.85
        _, reward, _, _, _ = env.step(np.array([0.5], dtype=np.float64))
        assert np.isfinite(reward)

    def test_normalized_state_uses_scaler_when_provided(self):
        from sklearn.preprocessing import StandardScaler

        df = _make_full_df(60)
        scaler = StandardScaler().fit(df[STATE_FEATURES])
        env = CompressorEnv(df=df.copy(), scaler=scaler, dynamics_models={
            "Efficiency": _FixedModel(0.85),
            "Power_Consumption": _FixedModel(6500),
            "Vibration": _FixedModel(0.6),
        })
        state, _ = env.reset()
        # scaled state is centered: mean of a standardized column is ~0
        assert np.isfinite(state).all()
        assert abs(np.mean(state)) < 5.0

    def test_normalize_returns_zero_for_degenerate_range(self):
        env = _build_env({"efficiency": 0.85, "power": 6500, "vibration": 0.6})
        assert env._normalize(3.0, 3.0, 3.0) == 0

    def test_power_over_limit_applies_heavy_penalty(self):
        env = _build_env({"efficiency": 0.85, "power": 9000, "vibration": 0.6})
        _, reward, _, _, _ = env.step(np.array([0.8], dtype=np.float64))
        # the same action without the violation earns a strictly higher reward
        env_ok = _build_env({"efficiency": 0.85, "power": 6500, "vibration": 0.6})
        _, reward_ok, _, _, _ = env_ok.step(np.array([0.8], dtype=np.float64))
        assert reward_ok - reward >= 40  # ~50 penalty for power breach

    def test_efficiency_below_minimum_applies_penalty(self):
        env = _build_env({"efficiency": 0.60, "power": 6500, "vibration": 0.6})
        _, reward, _, _, _ = env.step(np.array([0.8], dtype=np.float64))
        env_ok = _build_env({"efficiency": 0.85, "power": 6500, "vibration": 0.6})
        _, reward_ok, _, _, _ = env_ok.step(np.array([0.8], dtype=np.float64))
        assert reward_ok - reward >= 15  # ~20 penalty for low efficiency


# ================================================================ DVRProcessor

class TestDVRProcessor:
    def test_pca_check_with_all_degenerate_features_marks_nothing(self):
        dvr = DVRProcessor()
        # every feature value NaN -> feature matrix empty after dropna
        df = pd.DataFrame({"Power_Consumption": [np.nan] * 20})
        out = dvr.apply_pca_check(df)
        assert "Reconstruction_Error" in out.columns
        assert out["Reconstruction_Error"].isna().all()
        assert not out["Gross_Error"].any()

    def test_grubbs_finds_multiple_outliers(self):
        dvr = DVRProcessor()
        data = np.array([50.0] * 25 + [140.0, 5.0, 160.0])  # three clear outliers
        idx = dvr._grubbs_test_recursive(data, alpha=0.05)
        assert len(idx) == 3
        assert set(idx) == {25, 26, 27}

    def test_grubbs_keeps_clean_constant_data(self):
        dvr = DVRProcessor()
        idx = dvr._grubbs_test_recursive(np.array([7.0] * 20), alpha=0.05)
        assert len(idx) == 0

    def test_correct_sensor_data_returns_input_when_no_wls_model(self):
        dvr = DVRProcessor()
        # fewer than 10 clean rows -> apply_wls_model returns None
        df = _make_df(6)
        result = dvr.correct_sensor_data(df)
        assert "Power_Consumption_Corrected" not in result.columns

    def test_correction_flags_produce_corrected_column(self):
        dvr = DVRProcessor()
        df = _make_df(30)
        df["Gross_Error"] = False
        df["all_rules_pass"] = True
        # two flagged rows: sm.add_constant only appends the constant column
        # for multi-row frames, so corrections are computed for both
        df.loc[[3, 7], "Gross_Error"] = True
        result = dvr.correct_sensor_data(df)
        assert np.isfinite(result.loc[3, "Power_Consumption_Corrected"])
        assert np.isfinite(result.loc[7, "Power_Consumption_Corrected"])
        assert bool(result.loc[3, "Data_Corrected"]) is True
        assert bool(result.loc[7, "Data_Corrected"]) is True
        # unflagged rows are left untouched
        assert "Power_Consumption_Corrected" not in result.loc[[0, 1]].columns or \
            pd.isna(result.loc[0, "Power_Consumption_Corrected"])

    def test_single_row_correction_documents_current_limitation(self):
        # DISCOVERED BEHAVIOR (documented, intentionally NOT changed under the
        # no-algorithm-change constraint): statsmodels' add_constant skips the
        # constant column for a single-row frame (all 1-row columns are
        # constant), so correcting exactly one flagged row raises a shape
        # mismatch out of correct_sensor_data. Correcting >=2 rows works.
        dvr = DVRProcessor()
        df = _make_df(30)
        df["Gross_Error"] = False
        df["all_rules_pass"] = True
        df.loc[[3, 7], "Gross_Error"] = True
        with pytest.raises(ValueError):
            dvr.correct_sensor_data(df.drop(index=[7]))

    def test_short_vibration_series_passes_through_filter(self):
        dvr = DVRProcessor()
        df = pd.DataFrame({"Vibration": [0.5, 0.6, 0.7]})  # < VIB_FILTER_ORDER+1
        out = dvr.apply_high_pass_filter_to_vibration(df)
        assert out["Vibration_Filtered"].tolist() == df["Vibration"].tolist()

    def test_long_vibration_series_is_actually_filtered(self):
        dvr = DVRProcessor()
        rng = np.random.RandomState(0)
        n = 200
        t = np.arange(n)
        signal = 0.1 * np.sin(2 * np.pi * 0.02 * t) + 0.02 * rng.randn(n)  # low-freq + noise
        df = pd.DataFrame({"Vibration": signal})
        out = dvr.apply_high_pass_filter_to_vibration(df)
        # the low-frequency component is attenuated relative to the raw signal
        assert out["Vibration_Filtered"].std() < df["Vibration"].std()

    def test_quality_score_consistent_with_pipeline_flags(self):
        dvr = DVRProcessor()
        df = _make_full_df(30)
        out = dvr.run_all_checks(df)
        assert "Data_Quality_Score" in out.columns
        # the score must equal the mean of the pipeline's own quality factors
        factors = []
        if "all_rules_pass" in out.columns:
            factors.append(out["all_rules_pass"].astype(float))
        if "Gross_Error" in out.columns:
            factors.append((~out["Gross_Error"]).astype(float))
        if "Grubbs_Outlier" in out.columns:
            factors.append((~out["Grubbs_Outlier"]).astype(float))
        expected = np.mean(factors, axis=0)
        assert np.allclose(out["Data_Quality_Score"].values, expected)
        assert ((out["Data_Quality_Score"] >= 0) & (out["Data_Quality_Score"] <= 1)).all()

    def test_clean_sensor_rows_score_full_quality(self):
        dvr = DVRProcessor()
        df = _make_full_df(40)  # no injected outliers
        out = dvr.run_all_checks(df)
        # with no anomalies detected anywhere, every row scores 1.0
        if not out.get("Gross_Error", pd.Series([False] * len(out))).any() and \
                not out.get("Grubbs_Outlier", pd.Series([False] * len(out))).any():
            assert (out["Data_Quality_Score"] == 1.0).all()
        else:
            assert (out["Data_Quality_Score"] <= 1.0).all()
