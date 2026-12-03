"""Tiny hand-solvable maximum coverage model checks."""

import numpy as np

from baq.optimize.mclp import solve_mclp, solve_shift_mclp


def test_mclp_known_optimum_and_lp_bound() -> None:
    # Each site covers one pair; the middle demand is shared. For p=1, site 0 wins.
    times = np.array([[1, 9], [1, 1], [9, 1]], dtype=float)
    result = solve_mclp(times, np.array([5, 1, 4], dtype=float), p=1, t=2)
    assert result.sites == [0]
    assert result.objective == 6
    assert result.lp_bound >= result.objective
    assert result.integrality_gap >= 0


def test_shift_mclp_respects_zero_relocations() -> None:
    times = np.array([[0, 20], [20, 0]], dtype=float)
    result = solve_shift_mclp({"morning": times, "evening": times[::-1]},
                              {"morning": np.array([10.0, 1.0]),
                               "evening": np.array([1.0, 10.0])},
                              p=1, threshold=5, max_relocations=0)
    assert result.sites_by_block["morning"] == result.sites_by_block["evening"]
    assert result.relocations == 0

