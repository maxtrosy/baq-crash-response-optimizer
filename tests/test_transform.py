"""Source time, severity, and count normalization checks."""

from baq.transform import normalize_record, parse_hour


def test_parse_socrata_hour() -> None:
    assert parse_hour("01:30:00:am") == 1
    assert parse_hour("02:00:00:pm") == 14
    assert parse_hour("23:15:00") == 23
    assert parse_hour("not-a-time") is None


def test_normalize_severity_and_quantity() -> None:
    row = normalize_record({"gravedad_accidente": "Con muertos", "cantidad_accidentes": "2.0",
                            "hora_accidente": "04:00:00:am"})
    assert row["severity"] == "fatal"
    assert row["severity_ordinal"] == 3
    assert row["weighted_crash_count"] == 20
    assert row["time_block"] == "00-06"
