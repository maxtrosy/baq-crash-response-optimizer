"""Intersection geocoding against a tiny synthetic road index (no network access)."""

from baq.geocode.osm import build_index, canonical_road, geocode_with_index

# A small grid: Calle 110 (nodes 1-2-3) crossed by Carrera 46 at node 2 and
# Carrera 9G at node 3; Avenida Murillo (= Calle 45) crossed by Carrera 38 at 5.
# Vía 40 runs 6-7 and Calle 85 ends at node 8, ~60 m from node 7 (no shared node).
EDGES = [
    (1, 2, "Calle 110"), (2, 3, "Calle 110"),
    (2, 10, "Avenida Carrera 46"), (3, 11, "Carrera 9G"),
    (4, 5, "Avenida Murillo"), (5, 12, "Carrera 38"),
    (6, 7, "Vía 40"), (8, 13, "Calle 85"),
    (20, 21, "Calle 30"), (22, 23, "Carrera 8"),
]
COORDS = {
    1: (11.000, -74.800), 2: (11.000, -74.801), 3: (11.000, -74.802),
    10: (11.001, -74.801), 11: (11.001, -74.802),
    4: (10.990, -74.800), 5: (10.990, -74.801), 12: (10.991, -74.801),
    6: (11.010, -74.810), 7: (11.010, -74.811), 8: (11.0105, -74.8112), 13: (11.012, -74.812),
    20: (10.95, -74.78), 21: (10.95, -74.779), 22: (10.96, -74.80), 23: (10.961, -74.80),
}
INDEX = build_index(EDGES, COORDS)


def geocode(address: str) -> dict[str, object]:
    return geocode_with_index([address], INDEX).iloc[0].to_dict()


def test_canonical_road_strips_avenida_and_accents() -> None:
    assert canonical_road("Avenida Carrera 46") == "carrera 46"
    assert canonical_road("Vía 40") == "via 40"
    assert canonical_road("Avenida Murillo") == "calle 45"
    assert canonical_road("Avenida Circunvalar") == "circunvalar"


def test_exact_intersection_and_spelling_variants_share_a_key() -> None:
    a = geocode("CL 110 CR 46")
    b = geocode("CALLE 110 CARRERA 46")
    c = geocode("CR 46 CL 110")
    assert a["confidence"] == "intersection"
    assert (a["latitude"], a["longitude"]) == (11.000, -74.801)
    assert a["intersection_key"] == b["intersection_key"] == c["intersection_key"]


def test_plate_address_uses_first_plate_number_as_cross_street() -> None:
    result = geocode("CL 110 9G 24")
    assert result["confidence"] == "intersection"
    assert (result["latitude"], result["longitude"]) == (11.000, -74.802)


def test_alias_corridor_resolves() -> None:
    result = geocode("CL 45 CR 38")
    assert result["confidence"] == "intersection"
    assert (result["latitude"], result["longitude"]) == (10.990, -74.801)


def test_nearby_roads_without_shared_node_use_closest_pair() -> None:
    result = geocode("VIA 40 CL 85")
    assert result["confidence"] == "near_intersection"
    assert result["latitude"] is not None


def test_failures_are_explicit_not_guessed() -> None:
    assert geocode("CL 30 CR 8")["failure_reason"] == "roads_do_not_meet"
    assert geocode("CL 999 CR 1")["failure_reason"] == "osm_road_not_found"
    assert geocode("CALLE 110")["failure_reason"] == "no_cross_street"
    assert geocode("SIN DIRECCION")["failure_reason"] == "unparseable_address"
    assert geocode("CL 30 CR 8")["latitude"] is None


def test_suffix_fallback_is_flagged() -> None:
    result = geocode("CL 110 CR 46B")
    assert result["confidence"] == "suffix_fallback"


def test_documented_corridor_alternate_is_flagged() -> None:
    index = build_index([(30, 31, "Calle 110"), (40, 41, "Avenida Circunvalar"),
                         (41, 42, "Carrera 43")],
                        {30: (11.0, -74.9), 31: (11.0, -74.901), 40: (11.02, -74.82),
                         41: (11.02, -74.821), 42: (11.021, -74.821)})
    result = geocode_with_index(["CL 110 CR 43"], index).iloc[0]
    assert result["confidence"] == "corridor_alias"
    assert (result["latitude"], result["longitude"]) == (11.02, -74.821)
