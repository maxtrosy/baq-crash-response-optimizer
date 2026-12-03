"""Out-of-sample and baseline coverage evaluation helpers."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from baq.optimize.mclp import solve_mclp


def evaluate_placements(train_travel: NDArray[np.float64], train_weights: NDArray[np.float64],
                        test_travel: NDArray[np.float64], test_weights: NDArray[np.float64], *,
                        p: int, threshold: float, seed: int = 42,
                        site_coordinates: NDArray[np.float64] | None = None) -> dict[str, dict[str, float]]:
    """Compare MCLP with random, hotspot, and spatially spread candidate baselines."""
    train_travel = np.asarray(train_travel)
    test_travel = np.asarray(test_travel)
    n_sites = train_travel.shape[1]
    if p > n_sites:
        raise ValueError("p exceeds candidate count")
    optimized = solve_mclp(train_travel, np.asarray(train_weights), p, threshold).sites
    rng = np.random.default_rng(seed)
    random_sites = sorted(rng.choice(n_sites, p, replace=False).tolist())
    # Hotspots: choose the candidate nearest the highest weight not-yet-served training points.
    remaining = np.asarray(train_weights, dtype=float).copy()
    hotspot: list[int] = []
    for _ in range(p):
        utility = ((train_travel <= threshold) * remaining[:, None]).sum(axis=0)
        utility[hotspot] = -1
        site = int(utility.argmax())
        hotspot.append(site)
        remaining[(train_travel[:, site] <= threshold)] = 0
    # Grid baseline: choose candidates nearest regular latitude/longitude grid centers.
    if site_coordinates is not None:
        coords = np.asarray(site_coordinates, dtype=float)
        root = int(np.ceil(np.sqrt(p)))
        lat_edges = np.linspace(coords[:, 0].min(), coords[:, 0].max(), root + 1)
        lon_edges = np.linspace(coords[:, 1].min(), coords[:, 1].max(), root + 1)
        targets = [((lat_edges[i] + lat_edges[i + 1]) / 2,
                    (lon_edges[j] + lon_edges[j + 1]) / 2)
                   for i in range(root) for j in range(root)][:p]
        grid_sites = []
        for target in targets:
            distances = ((coords - np.asarray(target)) ** 2).sum(axis=1)
            for site in np.argsort(distances):
                if int(site) not in grid_sites:
                    grid_sites.append(int(site))
                    break
    else:
        grid_sites = np.linspace(0, n_sites - 1, p, dtype=int).tolist()
    outputs: dict[str, dict[str, float]] = {}
    for name, sites in {"optimized": optimized, "random": random_sites,
                        "hotspot": hotspot, "uniform_grid": grid_sites}.items():
        covered = (test_travel[:, sites] <= threshold).any(axis=1)
        outputs[name] = {"weighted_covered": float(np.asarray(test_weights)[covered].sum()),
                         "weighted_total": float(np.asarray(test_weights).sum()),
                         "coverage_share": float(np.asarray(test_weights)[covered].sum() /
                                                  max(float(np.asarray(test_weights).sum()), 1e-12))}
    return outputs
