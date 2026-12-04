"""OSM network candidate sites and travel time matrices."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
from numpy.typing import NDArray


def load_drive_graph(place: str) -> Any:
    """Download and annotate a directed OSM drive graph with travel time."""
    graph = ox.graph_from_place(place, network_type="drive", simplify=True)
    graph = ox.add_edge_speeds(graph)
    return ox.add_edge_travel_times(graph)


def candidate_nodes(graph: Any, count: int = 200) -> list[int]:
    """Select evenly spaced road-network nodes as reproducible candidate sites."""
    nodes = ox.graph_to_gdfs(graph, edges=False).sort_values(["y", "x"])
    if not len(nodes):
        return []
    indices = np.linspace(0, len(nodes) - 1, min(count, len(nodes)), dtype=int)
    selected: list[int] = nodes.iloc[indices].index.astype(int).tolist()
    return selected


def travel_time_matrix(graph: Any, demands: pd.DataFrame, sites: list[int],
                       cache: Path | None = None) -> NDArray[np.float64]:
    """Return directed shortest-path minutes from each site to each demand point."""
    if cache:
        identity = hashlib.sha256((str(sites) + demands[["latitude", "longitude"]].to_json()).encode()).hexdigest()[:16]
        cache = cache.with_name(f"{cache.stem}_{identity}{cache.suffix}")
        if cache.exists():
            cached: NDArray[np.float64] = pd.read_parquet(cache).to_numpy(dtype=float)
            return cached
    demand_nodes = ox.distance.nearest_nodes(graph, X=demands["longitude"].to_numpy(),
                                             Y=demands["latitude"].to_numpy())
    columns: list[NDArray[np.float64]] = []
    for site in sites:
        lengths = nx.single_source_dijkstra_path_length(graph, site, weight="travel_time")
        columns.append(np.array([lengths.get(int(node), np.inf) / 60 for node in demand_nodes]))
    matrix = np.column_stack(columns) if columns else np.empty((len(demands), 0))
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(matrix).to_parquet(cache, index=False)
    return matrix
