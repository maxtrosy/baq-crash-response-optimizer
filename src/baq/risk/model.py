"""Gamma-Poisson empirical Bayes risk rates by location and time block."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

TIME_BLOCKS = [(0, 6, "00-06"), (6, 10, "06-10"), (10, 16, "10-16"),
               (16, 20, "16-20"), (20, 24, "20-24")]


def time_block(hour: int) -> str:
    """Map hour of day to the project's five time blocks."""
    for start, end, label in TIME_BLOCKS:
        if start <= hour < end:
            return label
    raise ValueError(f"hour must be in 0..23, got {hour}")


def fit_gamma_prior(counts: Sequence[float]) -> tuple[float, float]:
    """Fit Gamma(shape, rate) hyperparameters by moment matching across counts."""
    values = np.asarray(counts, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) == 0 or float(values.mean()) <= 0:
        return 1.0, 1.0
    mean = float(values.mean())
    variance = float(values.var(ddof=1)) if len(values) > 1 else mean
    variance = max(variance, mean, 1e-9)
    shape = max(mean * mean / (variance - mean + mean * 0.05), 0.1)
    rate = shape / mean
    return shape, rate


def estimate_rates(
    frame: pd.DataFrame, *, location_col: str = "intersection_id", block_col: str = "time_block",
    count_col: str = "weighted_count", exposure: float = 1.0,
) -> pd.DataFrame:
    """Estimate posterior expected event rates, shrinking sparse counts toward block means."""
    if exposure <= 0:
        raise ValueError("exposure must be positive")
    group = frame.groupby([location_col, block_col], as_index=False)[count_col].sum()
    shape: dict[object, float] = {}
    rate: dict[object, float] = {}
    for block, subset in group.groupby(block_col):
        a, b = fit_gamma_prior(subset[count_col].to_numpy())
        shape[block], rate[block] = a, b
    group["prior_shape"] = group[block_col].map(shape)
    group["prior_rate"] = group[block_col].map(rate)
    group["expected_rate"] = (group[count_col] + group["prior_shape"]) / (exposure + group["prior_rate"])
    return group
