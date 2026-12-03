"""Approximate address matching against OSM road edges."""

from __future__ import annotations

import unicodedata
from typing import Any

import osmnx as ox
import pandas as pd

from baq.geocode.addresses import ParsedAddress, parse_address


def _fold_name(value: object) -> str:
    """Casefold and remove accents for OSM Spanish road-name matching."""
    decomposed = unicodedata.normalize("NFKD", str(value).casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def road_query(parsed: ParsedAddress) -> str:
    """Build a conservative OSM road-name query from parsed components."""
    labels = {"calle": "Calle", "carrera": "Carrera", "diagonal": "Diagonal",
              "transversal": "Transversal", "avenida": "Avenida", "via": "Vía"}
    return f"{labels[parsed.road_type]} {parsed.road_number}"


def geocode_addresses(addresses: list[str | None], place: str) -> pd.DataFrame:
    """Match address road names to OSM ways and return honest confidence/failure fields.

    A road-name match is approximate: OSM Barranquilla coverage does not encode every
    local plate/intersection, so the matched road segment's representative midpoint is used.
    """
    graph = ox.graph_from_place(place, network_type="drive", simplify=True)
    edges = ox.graph_to_gdfs(graph, nodes=False, edges=True)
    normalized_names = edges["name"].map(_fold_name)
    rows: list[dict[str, Any]] = []
    for address in addresses:
        parsed = parse_address(address)
        if parsed is None:
            rows.append({"address": address, "latitude": None, "longitude": None,
                         "confidence": "unmatched", "failure_reason": "unparseable_address"})
            continue
        query = _fold_name(road_query(parsed))
        candidates = edges[normalized_names.str.contains(query, regex=False)]
        if candidates.empty:
            rows.append({"address": address, "latitude": None, "longitude": None,
                         "confidence": "unmatched", "failure_reason": "osm_road_not_found"})
            continue
        point = candidates.to_crs(4326).geometry.representative_point().iloc[0]
        rows.append({"address": address, "latitude": float(point.y), "longitude": float(point.x),
                     "confidence": "low", "failure_reason": "road_match_only_approximate_intersection"})
    return pd.DataFrame(rows)
