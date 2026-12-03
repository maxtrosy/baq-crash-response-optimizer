"""Parser for Barranquilla's Colombian-style road addresses."""

from __future__ import annotations

import re
from dataclasses import dataclass

ROAD_TYPES = {"CL": "calle", "CALLE": "calle", "CR": "carrera", "KR": "carrera", "CRA": "carrera",
              "CARRERA": "carrera", "DG": "diagonal", "DIAG": "diagonal", "TV": "transversal",
              "TRANSVERSAL": "transversal", "AV": "avenida", "AVENIDA": "avenida", "VIA": "via"}
TOKEN = re.compile(r"\b(CL|CALLE|CR|KR|CRA|CARRERA|DG|DIAG|TV|TRANSVERSAL|AV|AVENIDA|VIA)\b", re.I)


@dataclass(frozen=True)
class ParsedAddress:
    """Normalized address components; values retain suffix letters."""

    original: str
    road_type: str
    road_number: str
    cross_type: str | None
    cross_number: str | None
    plate: str | None


def parse_address(address: str | None) -> ParsedAddress | None:
    """Parse intersections and plate addresses, returning None for unknown formats."""
    if not address or not address.strip():
        return None
    normalized = re.sub(r"[#.,]", " ", address.upper())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    matches = list(TOKEN.finditer(normalized))
    if not matches:
        return None
    first = matches[0]
    road_type = ROAD_TYPES[first.group().upper()]
    tail = normalized[first.end():].strip()
    second_token = TOKEN.search(tail)
    road_text = tail[:second_token.start()].strip() if second_token else tail
    road_match = re.match(r"([\w]+)", road_text)
    if not road_match:
        return None
    road_number = road_match.group(1).replace(" ", "")
    cross_type: str | None = None
    cross_number: str | None = None
    plate: str | None = None
    if second_token:
        cross_type = ROAD_TYPES[second_token.group().upper()]
        rest = tail[second_token.end():].strip()
        number = re.match(r"(\d+[A-Z]?(?:\s+[A-Z])?)", rest)
        if number:
            cross_number = number.group(1).replace(" ", "")
    else:
        nums = re.findall(r"\b\d+[A-Z]?\b", tail[road_match.end():])
        if nums:
            plate = "-".join(nums[:2])
    return ParsedAddress(address, road_type, road_number, cross_type, cross_number, plate)
