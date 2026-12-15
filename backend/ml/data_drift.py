"""
Simple feature distribution drift monitor for Digital Twin inputs.
Compares recent batch statistics against a training reference window.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


@dataclass
class DriftResult:
    feature: str
    mean_shift: float
    std_ratio: float
    drifted: bool
    message: str


def compute_reference_stats(df: pd.DataFrame, features: List[str]) -> Dict[str, Dict[str, float]]:
    stats = {}
    for col in features:
        if col not in df.columns:
            continue
        series = df[col].dropna()
        if len(series) == 0:
            continue
        stats[col] = {
            "mean": float(series.mean()),
            "std": float(series.std(ddof=0) or 1e-6),
        }
    return stats


def detect_drift(
    recent: pd.DataFrame,
    reference: Dict[str, Dict[str, float]],
    mean_threshold: float = 3.0,
    std_ratio_high: float = 2.0,
    std_ratio_low: float = 0.5,
) -> List[DriftResult]:
    """
    Flag drift when recent mean is > mean_threshold * ref_std from ref mean,
    or when std ratio is outside [std_ratio_low, std_ratio_high].
    """
    results: List[DriftResult] = []
    for feature, ref in reference.items():
        if feature not in recent.columns:
            continue
        series = recent[feature].dropna()
        if len(series) < 10:
            continue
        mean_shift = abs(float(series.mean()) - ref["mean"]) / max(ref["std"], 1e-6)
        std_ratio = float(series.std(ddof=0) or 0.0) / max(ref["std"], 1e-6)
        drifted = mean_shift > mean_threshold or std_ratio > std_ratio_high or std_ratio < std_ratio_low
        results.append(
            DriftResult(
                feature=feature,
                mean_shift=mean_shift,
                std_ratio=std_ratio,
                drifted=drifted,
                message=(
                    f"{feature} drift detected (mean_shift={mean_shift:.2f}, std_ratio={std_ratio:.2f})"
                    if drifted
                    else f"{feature} within reference"
                ),
            )
        )
    return results


def summarize_drift(results: List[DriftResult]) -> Optional[str]:
    drifted = [r for r in results if r.drifted]
    if not drifted:
        return None
    return "; ".join(r.message for r in drifted)
