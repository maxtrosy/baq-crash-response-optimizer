"""Address parser tests using address forms observed in the source data."""

import pytest

from baq.geocode.addresses import parse_address


@pytest.mark.parametrize("value,road,cross", [
    ("CL 110 CR 46", "110", "46"), ("CL 87 9H 24", "87", None),
    ("AV CIRCUNVALAR CR 9G", "CIRCUNVALAR", "9G"),
    ("CR 46 # 72-10", "46", None), ("CL 72 CR 46", "72", "46"),
    ("KR 53 CL 76", "53", "76"), ("CRA 38 # 74-21", "38", None),
    ("DG 45 CR 21", "45", "21"), ("TV 40 CL 70", "40", "70"),
    ("AV 30 CL 45", "30", "45"), ("CARRERA 50 CALLE 80", "50", "80"),
    ("CL 9H CR 46B", "9H", "46B"),
    ("CL 110 CR 9G", "110", "9G"),
    ("CL 110 CR 43", "110", "43"),
    ("VIA 40 CL 85", "40", "85"),
    ("CL 30 CR 8", "30", "8"),
    ("CL 17 CR 8", "17", "8"),
    ("CL 110 CR 38", "110", "38"),
    ("CALLE 110 CARRERA 43", "110", "43"),
    ("VIA 40 CALLE 85", "40", "85"),
    ("CR 38 CL 110", "38", "110"),
    ("VIA 40 CR 50", "40", "50"),
])
def test_parse_address(value: str, road: str, cross: str | None) -> None:
    result = parse_address(value)
    assert result is not None
    assert result.road_number == road
    assert result.cross_number == cross


def test_unparseable_address() -> None:
    assert parse_address(None) is None
    assert parse_address("unknown") is None


def test_plate_address_preserves_plate_numbers() -> None:
    result = parse_address("CR 46 # 72-10")
    assert result is not None
    assert result.road_number == "46"
    assert result.plate == "72-10"
