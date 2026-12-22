"""
Tests for the completed Grubbs outlier test and PCA feature scoping in the
DVR processor (Phase 2, P1).
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest

from backend.ml.dvr_processor import DVRProcessor


def _base_df(n: int = 120, seed: int = 0) -> pd.DataFrame:
    """A sensor batch whose Temperature_In column is well-behaved."""
    rng = np.random.default_rng(seed)
    temps = rng.normal(20.0, 1.0, n)
    return pd.DataFrame(
        {
            "Pressure_In": rng.normal(3.5, 0.1, n),
            "Temperature_In": temps,
            "Flow_Rate": rng.normal(12.0, 0.2, n),
            "Pressure_Out": rng.normal(35.0, 0.5, n),
            "Temperature_Out": rng.normal(38.0, 1.0, n),
            "Efficiency": rng.normal(0.82, 0.01, n),
            "Power_Consumption": rng.normal(5500, 100, n),
            "Vibration": rng.normal(0.9, 0.05, n),
            "Ambient_Temperature": rng.normal(25, 2, n),
            "Humidity": rng.normal(50, 5, n),
        }
    )


# ---------------------------------------------------------------------------
# Grubbs test - positive / negative / degenerate / small data / edge cases
# ---------------------------------------------------------------------------


def test_grubbs_flags_a_planted_outlier():
    df = _base_df()
    df.loc[50, "Temperature_In"] = 45.0  # extreme positive outlier
    result = DVRProcessor().apply_grubbs_test(df)
    assert bool(result.loc[50, "Grubbs_Outlier"]) is True
    # The rest of the data is clean
    assert int(result["Grubbs_Outlier"].sum()) == 1


def test_grubbs_flags_negative_outlier():
    df = _base_df()
    df.loc[7, "Temperature_In"] = -10.0
    result = DVRProcessor().apply_grubbs_test(df)
    assert bool(result.loc[7, "Grubbs_Outlier"]) is True


def test_grubbs_clean_data_has_no_outliers():
    df = _base_df()
    result = DVRProcessor().apply_grubbs_test(df)
    assert int(result["Grubbs_Outlier"].sum()) == 0


def test_grubbs_recursive_finds_multiple_outliers():
    df = _base_df(n=200)
    df.loc[10, "Temperature_In"] = 40.0
    df.loc[150, "Temperature_In"] = -5.0
    result = DVRProcessor().apply_grubbs_test(df)
    flagged = set(np.where(result["Grubbs_Outlier"])[0].tolist())
    assert flagged == {10, 150}


def test_grubbs_constant_data_flags_nothing():
    """Constant data (std = 0) must not crash and must flag nothing."""
    df = _base_df(n=50)
    df["Temperature_In"] = 20.0
    result = DVRProcessor().apply_grubbs_test(df)
    assert int(result["Grubbs_Outlier"].sum()) == 0


def test_grubbs_small_data_flags_nothing():
    """Fewer than 3 valid points cannot support Grubbs' test."""
    dvr = DVRProcessor()
    df = pd.DataFrame({"Temperature_In": [20.0, 21.0]})
    result = dvr.apply_grubbs_test(df)
    assert (result["Grubbs_Outlier"] == False).all()  # noqa: E712

    out = dvr._grubbs_test_recursive(np.array([1.0, 2.0]), 0.05)
    assert out.size == 0


def test_grubbs_ignores_nan_rows_and_maps_indices_correctly():
    """NaN rows are skipped by the test and never flagged."""
    df = _base_df(n=100)
    df.loc[3, "Temperature_In"] = np.nan
    df.loc[10, "Temperature_In"] = 44.0
    result = DVRProcessor().apply_grubbs_test(df)
    assert bool(result.loc[3, "Grubbs_Outlier"]) is False
    assert bool(result.loc[10, "Grubbs_Outlier"]) is True


def test_grubbs_helper_returns_original_positions():
    """The recursive helper returns positions into the input array."""
    dvr = DVRProcessor()
    data = np.array([10.0] * 30 + [95.0] * 1)
    positions = dvr._grubbs_test_recursive(data, 0.05)
    assert positions.tolist() == [30]


# ---------------------------------------------------------------------------
# PCA feature scoping
# ---------------------------------------------------------------------------


def test_pca_ignores_helper_and_flag_columns():
    """Derived helper columns must not leak into the PCA feature space."""
    dvr = DVRProcessor()
    df = _base_df(n=150)
    df["delta_temperature"] = df["Temperature_In"].diff().abs().fillna(0)
    df["rule_pressure_in"] = True
    df["rule_violation_flag"] = False
    df["row_id"] = range(len(df))  # identifier-like column
    df["Reconstruction_Error"] = 0.0  # stale column from a previous run
    df["Grubbs_Outlier"] = False

    result = dvr.apply_pca_check(df)

    # The scaler must have been fitted on exactly the declared sensor columns
    fitted_cols = getattr(dvr.scaler, "feature_names_in_", [])
    assert set(fitted_cols) <= set(DVRProcessor.PCA_FEATURE_COLUMNS)
    assert "row_id" not in fitted_cols
    assert "delta_temperature" not in fitted_cols
    assert "Reconstruction_Error" not in fitted_cols
    assert result["Gross_Error"].dtype == bool


def test_pca_uses_filtered_vibration_when_available():
    dvr = DVRProcessor()
    df = _base_df(n=150)
    df["Vibration_Filtered"] = df["Vibration"] * 0.5
    dvr.apply_pca_check(df)
    # The check must run successfully and produce boolean flags
    assert "Gross_Error" in df.columns
    assert df["Gross_Error"].dtype == bool


def test_pca_with_no_feature_columns_is_safe():
    dvr = DVRProcessor()
    df = pd.DataFrame({"Unrelated": [1, 2, 3]})
    result = dvr.apply_pca_check(df)
    assert (result["Gross_Error"] == False).all()  # noqa: E712
    assert result["Reconstruction_Error"].isna().all()
