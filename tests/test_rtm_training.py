"""
Tests for the leak-free RTM feature engineering (Phase 2, P1).

Verifies that rolling features only use past data (no bfill leakage) and that
no NaNs remain in the engineered columns.
"""

import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd
import pytest

from scripts.train_rtm_model import feature_engineering, WINDOW_SIZE


def _df(n: int = 30, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    return pd.DataFrame(
        {
            "Vibration": rng.normal(0.9, 0.05, n),
            "Power_Consumption": rng.normal(5500, 100, n),
        }
    )


def test_no_bfill_leakage_first_row_uses_only_itself():
    """Row 0 has no past data, so its rolling mean must equal its own value."""
    df = _df(10)
    df.loc[0, "Vibration"] = 1.2345
    out = feature_engineering(df)
    assert out.loc[0, "Vibration_roll_mean"] == pytest.approx(1.2345)


def test_no_bfill_leakage_future_values_not_used():
    """Changing a FUTURE value must never change earlier engineered rows."""
    df_a = _df(30, seed=1)
    df_b = _df(30, seed=1)
    df_b.loc[25, "Vibration"] = 999.0  # extreme future change
    out_a = feature_engineering(df_a)
    out_b = feature_engineering(df_b)
    # Rows before the window touching index 25 must be identical
    assert np.allclose(
        out_a.loc[:24, "Vibration_roll_mean"], out_b.loc[:24, "Vibration_roll_mean"]
    )
    assert np.allclose(
        out_a.loc[:24, "Vibration_roll_std"], out_b.loc[:24, "Vibration_roll_std"]
    )


def test_engineered_columns_have_no_nan():
    df = _df(50)
    out = feature_engineering(df)
    engineered = [
        "Vibration_roll_mean",
        "Power_Consumption_roll_mean",
        "Vibration_roll_std",
        "Power_Consumption_roll_std",
    ]
    for col in engineered:
        assert out[col].notna().all(), f"{col} contains NaN"


def test_other_columns_are_untouched():
    """Feature engineering must not fill/corrupt unrelated columns."""
    df = _df(10)
    df["Unrelated"] = [np.nan] + [1.0] * 9
    out = feature_engineering(df)
    # The unrelated NaN must survive (no global bfill/ffill)
    assert pd.isna(out.loc[0, "Unrelated"])


def test_rolling_window_size_respected_for_interior_rows():
    df = _df(30)
    out = feature_engineering(df)
    expected = df["Vibration"].iloc[10 - WINDOW_SIZE + 1 : 11].mean()
    assert out.loc[10, "Vibration_roll_mean"] == pytest.approx(expected)


def test_missing_base_columns_is_noop():
    df = pd.DataFrame({"Something_Else": [1, 2, 3]})
    out = feature_engineering(df)
    assert "Vibration_roll_mean" not in out.columns
    assert out.equals(df)
