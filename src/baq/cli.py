"""Command-line entry points for the reproducible project pipeline."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, cast

import typer
from sqlalchemy import text

from baq.config import Settings
from baq.db import get_engine
from baq.ingest.socrata import ingest

app = typer.Typer(help="Barranquilla crash response optimization pipeline")


@app.command("ingest")
def ingest_data() -> None:
    """Load current Socrata records into PostGIS-backed raw storage."""
    result = ingest(get_engine())
    typer.echo(json.dumps(result))


@app.command()
def transform() -> None:
    """Normalize raw crashes, approximate OSM geocodes, and write parquet."""
    import pandas as pd

    from baq.geocode.osm import geocode_addresses
    from baq.transform import normalize_record

    config = Settings()
    engine = get_engine(config)
    with engine.connect() as conn:
        source_rows = conn.execute(text("SELECT record_hash, payload FROM raw_crashes ORDER BY fecha_accidente")).all()
    records = [{**normalize_record(cast(dict[str, Any], value), config), "record_hash": record_hash}
               for record_hash, value in source_rows]
    frame = pd.DataFrame(records)
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    addresses = frame["address"].dropna().unique().tolist()
    geo = geocode_addresses(addresses, config.osm_place).set_index("address")
    frame = frame.join(geo, on="address", rsuffix="_geo")
    frame["intersection_id"] = frame["intersection_key"].fillna(
        frame["address"].fillna("unknown").str.upper().str.replace(r"\s+", " ", regex=True))
    frame.to_parquet("data/processed/crashes.parquet", index=False)
    cleaned = [{"record_hash": str(row.get("record_hash", "")),
                "accident_at": row.get("fecha_accidente"), "hour": row.get("hour"),
                "time_block": row.get("time_block"), "severity": row.get("severity"),
                "severity_ordinal": row.get("severity_ordinal"), "severity_weight": row.get("severity_weight"),
                "crash_count": row.get("crash_count"),
                "address": row.get("address"), "latitude": row.get("latitude"),
                "longitude": row.get("longitude"), "confidence": row.get("confidence"),
                "failure_reason": row.get("failure_reason")} for row in frame.to_dict(orient="records")]
    with engine.begin() as conn:
        conn.execute(text("""INSERT INTO cleaned_crashes(record_hash, accident_at, hour, time_block,
          severity, severity_ordinal, severity_weight, crash_count, address, latitude, longitude,
          geocode_confidence, geocode_failure_reason)
          VALUES (:record_hash, CAST(:accident_at AS timestamptz), :hour, :time_block, :severity,
          :severity_ordinal, :severity_weight, :crash_count, :address, :latitude, :longitude, :confidence, :failure_reason)
          ON CONFLICT(record_hash) DO UPDATE SET accident_at=excluded.accident_at, hour=excluded.hour,
          time_block=excluded.time_block, severity=excluded.severity, severity_ordinal=excluded.severity_ordinal,
          severity_weight=excluded.severity_weight, crash_count=excluded.crash_count,
          address=excluded.address, latitude=excluded.latitude,
          longitude=excluded.longitude, geocode_confidence=excluded.geocode_confidence,
          geocode_failure_reason=excluded.geocode_failure_reason"""), cleaned)
    share = float(frame["latitude"].notna().mean()) if len(frame) else 0.0
    typer.echo(json.dumps({"rows": len(frame), "geocoding_share": share,
                           "failures": int(frame["latitude"].isna().sum())}))
    if share < config.geocode_min_share:
        typer.echo(f"Warning: geocoding share {share:.1%} is below configured threshold {config.geocode_min_share:.1%}", err=True)


@app.command()
def optimize(p: int = 5, threshold: float = 4.0, max_p: int = 20,
             max_relocations: int = 2) -> None:
    """Build network times and save coverage Pareto solutions."""
    import matplotlib.pyplot as plt
    import osmnx as ox
    import pandas as pd

    from baq.network.travel import candidate_nodes, load_drive_graph, travel_time_matrix
    from baq.optimize.mclp import coverage_pareto, solve_mclp, solve_shift_mclp
    from baq.risk.model import estimate_rates
    from baq.validation import evaluate_placements

    config = Settings()
    data_path = Path("data/processed/crashes.parquet")
    if not data_path.exists():
        raise typer.BadParameter("run `make transform` first")
    frame = pd.read_parquet(data_path)
    demand = frame.dropna(subset=["latitude", "longitude"]).copy()
    if demand.empty:
        raise typer.BadParameter("no geocoded demand points; see geocoding failures in transform output")
    demand["year"] = pd.to_datetime(demand["accident_date"], errors="coerce").dt.year
    historical = demand[demand.year <= 2024].copy()
    grouped_counts = historical.groupby(["intersection_id", "time_block"], as_index=False)["weighted_crash_count"].sum().rename(columns={"weighted_crash_count": "weighted_count"})
    rates = estimate_rates(grouped_counts, exposure=7.0)
    coordinates = historical.groupby(["intersection_id", "time_block"], as_index=False)[["latitude", "longitude"]].first()
    grouped = rates.merge(coordinates, on=["intersection_id", "time_block"], how="left")
    grouped = grouped.dropna(subset=["latitude", "longitude"]).reset_index(drop=True)
    graph = load_drive_graph(config.osm_place)
    sites = candidate_nodes(graph)
    node_frame = ox.graph_to_gdfs(graph, edges=False).loc[sites]
    site_coordinates = [{"site": i, "latitude": float(row.y), "longitude": float(row.x)}
                        for i, row in enumerate(node_frame.itertuples())]
    times = travel_time_matrix(graph, grouped, sites, Path("data/cache/travel_times.parquet"))
    held_out = demand[demand.year >= 2025]
    test_grouped = held_out.groupby(["intersection_id", "time_block", "latitude", "longitude"], as_index=False)["weighted_crash_count"].sum()
    test_times = (travel_time_matrix(graph, test_grouped, sites, Path("data/cache/test_travel_times.parquet"))
                  if not test_grouped.empty else None)
    all_results: dict[str, Any] = {}
    validation_results: dict[str, Any] = {}
    sensitivity: dict[str, dict[str, float]] = {}
    sensitivity_runs: dict[str, list[dict[str, Any]]] = {}
    demand_locations: dict[str, list[dict[str, float]]] = {}
    shift_travel: dict[str, Any] = {}
    shift_weights: dict[str, Any] = {}
    for block, indices in grouped.groupby("time_block").groups.items():
        idx = list(indices)
        weights = grouped.loc[idx, "expected_rate"].to_numpy()
        demand_locations[str(block)] = grouped.loc[idx, ["latitude", "longitude"]].to_dict(orient="records")
        shift_travel[str(block)] = times[idx]
        shift_weights[str(block)] = weights
        all_results[str(block)] = coverage_pareto(times[idx], grouped.loc[idx, "expected_rate"].to_numpy(),
                                                    threshold, min(max_p, len(sites)))
        sensitivity_runs[str(block)] = [
            {"p": min(p, len(sites)),
             **solve_mclp(times[idx], weights, min(p, len(sites)), minutes).as_dict(),
             "threshold_minutes": minutes}
            for minutes in (3, 4, 5, 8, 10)
        ]
        sensitivity[str(block)] = {str(run["threshold_minutes"]): float(run["objective"])
                                   for run in sensitivity_runs[str(block)]}
        if test_times is not None:
            test_idx = test_grouped.index[test_grouped.time_block == block].tolist()
            if test_idx:
                validation_results[str(block)] = evaluate_placements(
                    times[idx], grouped.loc[idx, "expected_rate"].to_numpy(),
                    test_times[test_idx], test_grouped.loc[test_idx, "weighted_crash_count"].to_numpy(),
                    p=min(p, len(sites)), threshold=threshold,
                    site_coordinates=node_frame[["y", "x"]].to_numpy())
    all_results["_validation_2025_2026"] = validation_results
    all_results["_candidate_sites"] = site_coordinates
    all_results["_demand_points"] = demand_locations
    all_results["_sensitivity"] = sensitivity
    all_results["_sensitivity_runs"] = sensitivity_runs
    shift_result = solve_shift_mclp(shift_travel, shift_weights, min(p, len(sites)),
                                    threshold, max_relocations)
    all_results["_shift_solution"] = shift_result.as_dict()
    Path("data/processed").mkdir(parents=True, exist_ok=True)
    Path("data/processed/optimization.json").write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    Path("docs/img").mkdir(parents=True, exist_ok=True)
    for block, results in all_results.items():
        if block.startswith("_") or not results:
            continue
        curve = pd.DataFrame(results)
        fig, ax = plt.subplots()
        ax.plot(curve["p"], curve["objective"], marker="o")
        ax.set(xlabel="Response units (p)", ylabel="Expected weighted demand covered",
               title=f"Coverage Pareto curve — {block} (T={threshold:g} min)")
        ax.grid(True, alpha=0.25)
        fig.tight_layout()
        fig.savefig(Path("docs/img") / f"coverage_pareto_{block}.png", dpi=160)
        plt.close(fig)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    engine = get_engine(config)
    with engine.begin() as conn:
        for block, results in all_results.items():
            if block.startswith("_"):
                continue
            for solution in results:
                conn.execute(text("""INSERT INTO optimization_runs(parameters, objective, lp_bound,
                    integrality_gap, solve_seconds, git_sha, result) VALUES (:params, :objective,
                    :bound, :gap, :seconds, :sha, CAST(:result AS jsonb))"""), {
                    "params": json.dumps({"p": solution["p"], "threshold_minutes": threshold,
                                          "time_block": block, "mode": "mclp"}),
                    "objective": solution.get("objective"), "bound": solution.get("lp_bound"),
                    "gap": solution.get("integrality_gap"), "seconds": solution.get("solve_seconds"),
                    "sha": sha, "result": json.dumps(solution)})
            for solution in sensitivity_runs[block]:
                conn.execute(text("""INSERT INTO optimization_runs(parameters, objective, lp_bound,
                    integrality_gap, solve_seconds, git_sha, result) VALUES (:params, :objective,
                    :bound, :gap, :seconds, :sha, CAST(:result AS jsonb))"""), {
                    "params": json.dumps({"p": solution["p"],
                                          "threshold_minutes": solution["threshold_minutes"],
                                          "time_block": block, "mode": "mclp_sensitivity"}),
                    "objective": solution.get("objective"), "bound": solution.get("lp_bound"),
                    "gap": solution.get("integrality_gap"), "seconds": solution.get("solve_seconds"),
                    "sha": sha, "result": json.dumps(solution)})
        conn.execute(text("""INSERT INTO optimization_runs(parameters, objective, lp_bound,
            integrality_gap, solve_seconds, git_sha, result) VALUES (:params, :objective,
            :bound, :gap, :seconds, :sha, CAST(:result AS jsonb))"""), {
            "params": json.dumps({"p": p, "threshold_minutes": threshold,
                                  "max_relocations": max_relocations, "mode": "shift"}),
            "objective": shift_result.objective, "bound": shift_result.lp_bound,
            "gap": shift_result.integrality_gap, "seconds": shift_result.solve_seconds,
            "sha": sha, "result": json.dumps(shift_result.as_dict())})
    typer.echo(json.dumps({"blocks": len(all_results), "candidate_sites": len(sites), "output": "data/processed/optimization.json"}))



@app.command()
def report(threshold: float = 4.0, p: int = 5, block: str = "10-16") -> None:
    """Write docs/results.md and a site map from the latest optimization output."""
    from baq.report import write_report

    typer.echo(str(write_report(threshold, p, block)))


if __name__ == "__main__":
    app()
