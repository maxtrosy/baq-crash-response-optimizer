"""The results report is rendered only from pipeline outputs."""

import pandas as pd

from baq.report import build_report


def test_build_report_uses_result_values() -> None:
    results = {
        "10-16": [{"p": 1, "coverage_share": 0.25, "integrality_gap": 0.0},
                  {"p": 5, "coverage_share": 0.8, "integrality_gap": 0.004}],
        "_demand_points": {"10-16": [{"latitude": 11.0, "longitude": -74.8}] * 3},
        "_sensitivity_runs": {"10-16": [{"threshold_minutes": 4, "coverage_share": 0.8}]},
        "_validation_2025_2026": {"10-16": {k: {"coverage_share": v} for k, v in
                                            {"optimized": 0.76, "hotspot": 0.79,
                                             "uniform_grid": 0.3, "random": 0.36}.items()}},
        "_shift_solution": {"coverage_share": 0.8, "relocations": 6, "integrality_gap": 0.0016,
                            "solve_seconds": 66.2, "optimal": True},
    }
    crashes = pd.DataFrame({"latitude": [11.0, None], "confidence": ["intersection", "unmatched"],
                            "failure_reason": [None, "roads_do_not_meet"]})
    text = build_report(results, crashes, threshold=4, p=5)
    assert "| 10-16 | 3 | 25.0% | – | 80.0% | – | – | 0.4% |" in text
    assert "| 10-16 | 76.0% | 79.0% | 30.0% | 36.0% |" in text
    assert "Located on the OSM network: 1 (50.0%)" in text
    assert "Units relocated across the day: 6" in text
