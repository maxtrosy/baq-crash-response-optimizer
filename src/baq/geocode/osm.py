"""Intersection geocoding of Barranquilla addresses against the OSM drive network.

Barranquilla addresses are written as a primary road plus a cross road
(``CL 110 CR 46``) or as a plate (``CL 87 9H 24`` = Calle 87 near Carrera 9H).
Both forms name two roads, so an address is resolved to the OSM node(s) shared
by those two roads. When the roads do not share a node (dual carriageways,
small gaps in OSM), the closest pair of their nodes is accepted if it lies
within ``max_gap_m`` metres. Anything else is reported as unmatched with an
explicit reason instead of being placed at an arbitrary point.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

import pandas as pd

from baq.geocode.addresses import ParsedAddress, parse_address

# Common names used in the crash records and in OSM for the same corridor.
ALIASES = {
    "avenida murillo": "calle 45",
    "murillo": "calle 45",
    "avenida circunvalar": "circunvalar",
    "autopista circunvalar de la prosperidad": "circunvalar",
    "avenida 40": "via 40",
    "avenida via 40": "via 40",
    "avenida cordialidad": "cordialidad",
    "avenida de la cordialidad": "cordialidad",
    "autopista de la cordialidad": "cordialidad",
    "carretera de la cordialidad": "cordialidad",
    "avenida 110": "calle 110",
}
# Corridors that the crash records name by number but OSM names differently for
# part of their length. Checked against the OSM graph: Calle 110 records meet
# Carreras 9G/43/27 only on the way OSM labels "Avenida Circunvalar".
ALTERNATES = {"calle 110": ("circunvalar",)}
# Calle-like roads are crossed by carrera-like roads and vice versa.
CROSS_FAMILY = {"calle": "carrera", "diagonal": "carrera", "carrera": "calle",
                "transversal": "calle"}
PREFIXES = ("salida a ", "avenida ", "autopista ")


def fold(value: object) -> str:
    """Casefold, strip accents and collapse whitespace."""
    decomposed = unicodedata.normalize("NFKD", str(value).casefold())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", plain).strip()


def canonical_road(name: object) -> str | None:
    """Map an OSM road name or an address road to a canonical key like ``calle 45``."""
    if name is None or (isinstance(name, float) and math.isnan(name)):
        return None
    key = fold(name)
    if key in ALIASES:
        return ALIASES[key]
    for prefix in PREFIXES:
        if key.startswith(prefix):
            stripped = key[len(prefix):]
            if re.match(r"(calle|carrera|diagonal|transversal|via) ", stripped):
                key = stripped
            break
    return ALIASES.get(key, key)


def address_roads(parsed: ParsedAddress) -> tuple[str, str | None]:
    """Return canonical primary and cross road keys for a parsed address."""
    if parsed.road_type == "avenida":
        primary = canonical_road(f"avenida {parsed.road_number}") or ""
    else:
        primary = canonical_road(f"{parsed.road_type} {parsed.road_number}") or ""
    cross: str | None = None
    if parsed.cross_type and parsed.cross_number:
        cross = canonical_road(f"{parsed.cross_type} {parsed.cross_number}")
    elif parsed.plate and parsed.road_type in CROSS_FAMILY:
        first = parsed.plate.split("-")[0]
        cross = canonical_road(f"{CROSS_FAMILY[parsed.road_type]} {first}")
    return primary, cross


@dataclass(frozen=True)
class RoadIndex:
    """Canonical road key -> OSM node ids, plus node coordinates (lat, lon)."""

    nodes_by_road: dict[str, frozenset[int]]
    coords: dict[int, tuple[float, float]]


def build_index(edges: list[tuple[int, int, object]],
                coords: dict[int, tuple[float, float]]) -> RoadIndex:
    """Build a road index from ``(u, v, name_or_names)`` edge tuples."""
    acc: dict[str, set[int]] = defaultdict(set)
    for u, v, names in edges:
        for name in names if isinstance(names, list) else [names]:
            key = canonical_road(name)
            if key:
                acc[key].update((int(u), int(v)))
    return RoadIndex({k: frozenset(v) for k, v in acc.items()}, coords)


def _haversine_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2)
    return 2 * 6_371_000 * math.asin(math.sqrt(h))


def _road_nodes(index: RoadIndex, key: str) -> tuple[frozenset[int], bool]:
    """Nodes for a road; falls back to the base number without suffix letters."""
    nodes = index.nodes_by_road.get(key, frozenset())
    if nodes:
        return nodes, False
    base = re.sub(r"(\d+)[a-z]+$", r"\1", key)
    if base != key:
        return index.nodes_by_road.get(base, frozenset()), True
    return frozenset(), False


def geocode_one(address: str | None, index: RoadIndex, max_gap_m: float = 150.0) -> dict[str, Any]:
    """Resolve one address, retrying documented corridor alternates on failure."""
    result = _geocode_pair(address, index, max_gap_m)
    if result["latitude"] is not None or result["failure_reason"] not in (
            "roads_do_not_meet", "osm_road_not_found"):
        return result
    parsed = parse_address(address)
    if parsed is None:
        return result
    primary, cross = address_roads(parsed)
    for road, alternates in ALTERNATES.items():
        for alt in alternates:
            if road in (primary, cross):
                swapped = (alt if primary == road else primary, alt if cross == road else cross)
                retry = _geocode_pair(address, index, max_gap_m, override=swapped)
                if retry["latitude"] is not None:
                    retry["confidence"] = "corridor_alias"
                    return retry
    return result


def _geocode_pair(address: str | None, index: RoadIndex, max_gap_m: float,
                  override: tuple[str, str | None] | None = None) -> dict[str, Any]:
    """Resolve one address to an intersection point with confidence and failure reason."""
    result: dict[str, Any] = {"address": address, "latitude": None, "longitude": None,
                              "confidence": "unmatched", "failure_reason": None,
                              "intersection_key": None}
    parsed = parse_address(address)
    if parsed is None:
        result["failure_reason"] = "unparseable_address"
        return result
    primary, cross = override or address_roads(parsed)
    if cross is None:
        result["failure_reason"] = "no_cross_street"
        return result
    a_nodes, a_fallback = _road_nodes(index, primary)
    b_nodes, b_fallback = _road_nodes(index, cross)
    if not a_nodes or not b_nodes:
        result["failure_reason"] = "osm_road_not_found"
        return result
    shared = sorted(a_nodes & b_nodes)
    if shared:
        points = [index.coords[n] for n in shared if n in index.coords]
        confidence = "suffix_fallback" if (a_fallback or b_fallback) else "intersection"
    else:
        best: tuple[float, int, int] | None = None
        for a in a_nodes:
            for b in b_nodes:
                if a in index.coords and b in index.coords:
                    d = _haversine_m(index.coords[a], index.coords[b])
                    if best is None or d < best[0]:
                        best = (d, a, b)
        if best is None or best[0] > max_gap_m:
            result["failure_reason"] = "roads_do_not_meet"
            return result
        points = [index.coords[best[1]], index.coords[best[2]]]
        confidence = "near_intersection"
    lat = sum(p[0] for p in points) / len(points)
    lon = sum(p[1] for p in points) / len(points)
    pair = sorted([primary, cross])
    result.update(latitude=lat, longitude=lon, confidence=confidence,
                  intersection_key=f"{pair[0]} & {pair[1]}")
    return result


def geocode_with_index(addresses: list[str | None], index: RoadIndex,
                       max_gap_m: float = 150.0) -> pd.DataFrame:
    """Geocode many addresses against a prepared road index."""
    return pd.DataFrame([geocode_one(a, index, max_gap_m) for a in addresses],
                        columns=["address", "latitude", "longitude", "confidence",
                                 "failure_reason", "intersection_key"])


def geocode_addresses(addresses: list[str | None], place: str) -> pd.DataFrame:
    """Download the OSM drive graph for ``place`` and geocode addresses to intersections."""
    import osmnx as ox

    graph = ox.graph_from_place(place, network_type="drive", simplify=True)
    edges = [(u, v, data.get("name")) for u, v, data in graph.edges(data=True)]
    coords = {int(n): (float(d["y"]), float(d["x"])) for n, d in graph.nodes(data=True)}
    return geocode_with_index(addresses, build_index(edges, coords))
