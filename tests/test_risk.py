"""Gamma-Poisson model checks on synthetic counts."""

import pandas as pd

from baq.risk.model import estimate_rates, fit_gamma_prior, time_block


def test_gamma_moments_positive() -> None:
    shape, rate = fit_gamma_prior([1, 2, 3, 4, 5])
    assert shape > 0
    assert rate > 0


def test_sparse_count_shrinks_toward_group_mean() -> None:
    data = pd.DataFrame({"intersection_id": ["a", "b", "c"], "time_block": ["00-06"] * 3,
                         "weighted_count": [0.0, 10.0, 10.0]})
    output = estimate_rates(data)
    assert output.loc[output.intersection_id == "a", "expected_rate"].iloc[0] > 0
    assert output.loc[output.intersection_id == "a", "expected_rate"].iloc[0] < output.expected_rate.mean()


def test_time_block_boundaries() -> None:
    assert [time_block(hour) for hour in [0, 6, 10, 16, 20, 23]] == ["00-06", "06-10", "10-16", "16-20", "20-24", "20-24"]
