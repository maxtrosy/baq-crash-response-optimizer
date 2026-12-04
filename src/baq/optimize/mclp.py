"""Maximum coverage and p-median mathematical programs."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_array

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class MCLPResult:
    """Solver output and reproducibility diagnostics for an MCLP run."""

    sites: list[int]
    objective: float
    weighted_total: float
    coverage_share: float
    lp_bound: float
    integrality_gap: float
    solve_seconds: float
    coverage: list[bool]
    optimal: bool

    def as_dict(self) -> dict[str, Any]:
        """Return JSON-compatible result values."""
        return asdict(self)


@dataclass(frozen=True)
class ShiftResult:
    """Joint MCLP solution with a bound on unit relocations between blocks."""

    sites_by_block: dict[str, list[int]]
    objective: float
    weighted_total: float
    coverage_share: float
    lp_bound: float
    integrality_gap: float
    solve_seconds: float
    relocations: int
    optimal: bool

    def as_dict(self) -> dict[str, Any]:
        """Return JSON-compatible shift result values."""
        return asdict(self)


def solve_shift_mclp(travel_by_block: dict[str, FloatArray],
                     weights_by_block: dict[str, FloatArray], p: int, threshold: float,
                     max_relocations: int) -> ShiftResult:
    """Jointly optimize block coverage while limiting units moved between shifts.

    A relocation is a unit leaving one site and opening another; the binary
    difference variables count both changes, so their sum is bounded by 2R.
    """
    blocks = list(travel_by_block)
    if not blocks or list(weights_by_block) != blocks or max_relocations < 0 or threshold < 0:
        raise ValueError("blocks must match and max_relocations must be nonnegative")
    sites = travel_by_block[blocks[0]].shape[1]
    demand_counts = [travel_by_block[b].shape[0] for b in blocks]
    if any(travel_by_block[b].shape[1] != sites or len(weights_by_block[b]) != demand_counts[i]
           for i, b in enumerate(blocks)) or not 0 <= p <= sites:
        raise ValueError("inconsistent dimensions or p")
    if any(np.any(~np.isfinite(weights_by_block[b])) or np.any(np.asarray(weights_by_block[b]) < 0)
           for b in blocks):
        raise ValueError("weights must be finite and nonnegative")
    n_blocks = len(blocks)
    x_count = n_blocks * sites
    y_count = sum(demand_counts)
    d_count = max(n_blocks - 1, 0) * sites
    size = x_count + y_count + d_count
    c = np.zeros(size)
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    lower: list[float] = []
    upper: list[float] = []
    row = 0
    y_offset = x_count
    demand_offset = 0
    for ti, block in enumerate(blocks):
        travel = travel_by_block[block]
        weights = np.asarray(weights_by_block[block], dtype=float)
        for i, weight in enumerate(weights):
            yi = y_offset + demand_offset + i
            c[yi] = -weight
            rows.append(row); cols.append(yi); vals.append(1.0)
            for hit in np.flatnonzero(travel[i] <= threshold):
                rows.append(row); cols.append(ti * sites + int(hit)); vals.append(-1.0)
            lower.append(-np.inf); upper.append(0.0); row += 1
        for site in range(sites):
            rows.append(row); cols.append(ti * sites + site); vals.append(1.0)
        lower.append(float(p)); upper.append(float(p)); row += 1
        demand_offset += len(weights)
    d_offset = x_count + y_count
    for ti in range(1, n_blocks):
        for site in range(sites):
            dvar = d_offset + (ti - 1) * sites + site
            rows.extend([row, row, row]); cols.extend([ti * sites + site, (ti - 1) * sites + site, dvar]); vals.extend([1, -1, -1])
            lower.append(-np.inf); upper.append(0.0); row += 1
            rows.extend([row, row, row]); cols.extend([(ti - 1) * sites + site, ti * sites + site, dvar]); vals.extend([1, -1, -1])
            lower.append(-np.inf); upper.append(0.0); row += 1
        for site in range(sites):
            rows.append(row); cols.append(d_offset + (ti - 1) * sites + site); vals.append(1)
        lower.append(-np.inf); upper.append(float(2 * max_relocations)); row += 1
    matrix = coo_array((vals, (rows, cols)), shape=(row, size)).tocsr()
    constraints = LinearConstraint(matrix, np.asarray(lower), np.asarray(upper))
    bounds = Bounds(np.zeros(size), np.ones(size))
    started = time.perf_counter()
    integrality = np.ones(size)
    integrality[x_count:x_count + y_count] = 0  # coverage variables: same argument as MCLP
    solved = milp(c, integrality=integrality, bounds=bounds, constraints=constraints,
                  options={"time_limit": 300})
    elapsed = time.perf_counter() - started
    if solved.x is None:
        raise RuntimeError(f"Shift MCLP solver failed: {solved.message}")
    relaxed = milp(c, integrality=np.zeros(size), bounds=bounds, constraints=constraints)
    if relaxed.fun is None:
        raise RuntimeError(f"Shift LP relaxation failed: {relaxed.message}")
    sites_by_block = {block: np.flatnonzero(solved.x[i * sites:(i + 1) * sites] > 0.5).tolist()
                      for i, block in enumerate(blocks)}
    moves = sum(len(set(sites_by_block[a]) ^ set(sites_by_block[b])) // 2
                for a, b in zip(blocks, blocks[1:], strict=False))
    objective = float(-solved.fun)
    weighted_total = float(sum(np.asarray(weights_by_block[b], dtype=float).sum() for b in blocks))
    bound = float(-relaxed.fun)
    gap = max(0.0, bound - objective) / max(abs(objective), 1e-12)
    return ShiftResult(sites_by_block, objective, weighted_total,
                       objective / weighted_total if weighted_total > 0 else 0.0,
                       bound, gap, elapsed, moves,
                       bool(solved.status == 0))


def solve_mclp(travel_minutes: FloatArray, weights: FloatArray, p: int, t: float) -> MCLPResult:
    """Solve severity-weighted MCLP where rows are demand and columns are sites."""
    travel = np.asarray(travel_minutes, dtype=float)
    weight = np.asarray(weights, dtype=float)
    if travel.ndim != 2 or travel.shape[0] != len(weight):
        raise ValueError("travel matrix rows must match demand weights")
    n_demand, n_sites = travel.shape
    if (not 0 <= p <= n_sites or t < 0 or np.any(~np.isfinite(weight))
            or np.any(weight < 0)):
        raise ValueError("invalid p, threshold, or negative demand weights")
    size = n_sites + n_demand
    c = np.r_[np.zeros(n_sites), -weight]
    rows: list[int] = []
    cols: list[int] = []
    vals: list[float] = []
    for i in range(n_demand):
        rows.append(i); cols.append(n_sites + i); vals.append(1)
        for j in np.flatnonzero(travel[i] <= t):
            rows.append(i); cols.append(int(j)); vals.append(-1)
    coverage_matrix = coo_array((vals, (rows, cols)), shape=(n_demand, size)).tocsr()
    site_row = coo_array((np.ones(n_sites), (np.zeros(n_sites), np.arange(n_sites))), shape=(1, size)).tocsr()
    matrix = __import__("scipy.sparse", fromlist=["vstack"]).vstack([coverage_matrix, site_row]).tocsr()
    lower = np.r_[np.full(n_demand, -np.inf), p]
    upper = np.r_[np.zeros(n_demand), p]
    started = time.perf_counter()
    # Only site variables need integrality: with binary x and nonnegative weights,
    # each coverage variable y_i in [0, 1] is optimal at min(1, sum_j a_ij x_j),
    # which is 0 or 1, so relaxing y keeps the same optimum and solves much faster.
    integrality = np.r_[np.ones(n_sites, dtype=np.uint8), np.zeros(n_demand, dtype=np.uint8)]
    solved = milp(c, integrality=integrality, bounds=Bounds(np.zeros(size), np.ones(size)),
                  constraints=LinearConstraint(matrix, lower, upper), options={"time_limit": 120})
    elapsed = time.perf_counter() - started
    if solved.x is None:
        raise RuntimeError(f"MCLP solver failed: {solved.message}")
    lp = linprog(c, A_ub=coverage_matrix, b_ub=np.zeros(n_demand),
                 A_eq=site_row, b_eq=np.array([p]), bounds=(0, 1), method="highs")
    if not lp.success or lp.fun is None:
        raise RuntimeError(f"LP relaxation failed: {lp.message}")
    sites = np.flatnonzero(solved.x[:n_sites] > 0.5).tolist()
    covered = (travel[:, sites] <= t).any(axis=1).tolist() if sites else [False] * n_demand
    objective = float(-solved.fun)
    weighted_total = float(weight.sum())
    bound = float(-lp.fun)
    gap = max(0.0, bound - objective) / max(abs(objective), 1e-12)
    return MCLPResult(sites, objective, weighted_total,
                      objective / weighted_total if weighted_total > 0 else 0.0,
                      bound, gap, elapsed, covered,
                      bool(solved.status == 0))


def solve_pmedian(travel_minutes: FloatArray, weights: FloatArray, p: int) -> dict[str, Any]:
    """Solve a compact p-median MIP with demand assigned to one open site."""
    travel = np.asarray(travel_minutes, dtype=float)
    weight = np.asarray(weights, dtype=float)
    n, m = travel.shape
    if len(weight) != n or not 0 <= p <= m:
        raise ValueError("invalid dimensions or p")
    # x_j opening variables, z_ij assignment variables.
    size = m + n * m
    obj = np.r_[np.zeros(m), (travel * weight[:, None]).ravel()]
    rr: list[int] = []; cc: list[int] = []; vv: list[float] = []
    for i in range(n):
        rr.extend([i] * m); cc.extend((m + i * m + np.arange(m)).tolist()); vv.extend([1.0] * m)
        for j in range(m):
            rr.append(n + i * m + j); cc.append(m + i * m + j); vv.append(1)
            rr.append(n + i * m + j); cc.append(j); vv.append(-1)
    for j in range(m):
        rr.append(n + n * m); cc.append(j); vv.append(1)
    matrix = coo_array((vv, (rr, cc)), shape=(n + n * m + 1, size)).tocsr()
    lower = np.r_[np.ones(n), np.full(n * m, -np.inf), p]
    upper = np.r_[np.ones(n), np.zeros(n * m), p]
    started = time.perf_counter()
    result = milp(obj, integrality=np.ones(size), bounds=Bounds(np.zeros(size), np.ones(size)),
                  constraints=LinearConstraint(matrix, lower, upper))
    elapsed = time.perf_counter() - started
    if result.x is None:
        raise RuntimeError(f"p-median failed: {result.message}")
    return {"sites": np.flatnonzero(result.x[:m] > 0.5).tolist(), "objective": float(result.fun),
            "solve_seconds": elapsed}


def coverage_pareto(travel: FloatArray, weights: FloatArray, threshold: float,
                    max_p: int = 20) -> list[dict[str, Any]]:
    """Return optimal coverage for p=1..min(max_p, candidate count)."""
    return [{"p": p, **solve_mclp(travel, weights, p, threshold).as_dict()}
            for p in range(1, min(max_p, travel.shape[1]) + 1)]
