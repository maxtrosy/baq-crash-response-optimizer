# Barranquilla Crash Response Optimizer

An open-data data engineering and mathematical optimization project asking: **given `p` response units, where should they be stationed in each time block to cover the largest severity-weighted share of reported road crashes within `T` minutes?** It uses the Barranquilla district crash dataset and OpenStreetMap drive networks.

## Architecture

```mermaid
flowchart LR
  API[datos.gov.co Socrata] --> ING[Paginated incremental ingestion]
  ING --> PG[(PostgreSQL 16 + PostGIS)]
  PG --> DBT[dbt staging / intermediate / marts]
  PG --> TR[Normalize, geocode to OSM road segments]
  OSM[OpenStreetMap via OSMnx] --> TR
  TR --> R[Gamma-Poisson risk]
  R --> N[Travel-time matrix]
  OSM --> N
  N --> OPT[MCLP / p-median]
  OPT --> OUT[Parquet + optimization run audit]
  OUT --> UI[Streamlit dashboard]
  ING -. monthly .-> AF[Airflow LocalExecutor]
```

## Data and licensing

The pipeline reads [Accidentalidad en Barranquilla](https://www.datos.gov.co/Transporte/Accidentalidad-en-Barranquilla/yb9r-2dsi), dataset id `yb9r-2dsi`. The live API was verified on 2026-12-03: 28,865 rows and source values/fields are documented in [docs/data_dictionary.md](docs/data_dictionary.md). Socrata metadata attributes the dataset to Alcaldía Distrital de Barranquilla with CC BY-SA 4.0 terms. OSM data are © OpenStreetMap contributors and subject to the ODbL. Source records are not committed; the pipeline downloads them on demand.

## Current results

No coverage, geocoding, or out-of-sample metric is reported here yet: the repository was initially empty and the local environment did not have Python/uv installed. The API count and schema inspection above are the only measured data results. Run the commands below in a Python 3.12 + uv environment with Docker to generate actual metrics. The transform command reports geocoding success and failures; optimization writes run parameters, objective, bound, gap, time and git SHA to `optimization_runs`.

## Run

Requirements: Python 3.12, [uv](https://docs.astral.sh/uv/), Docker Compose, and internet access to Socrata and OSM. Copy `.env.example` to `.env`; set `SOCRATA_APP_TOKEN` only if you have one.

```bash
uv sync --extra dev --extra dashboard
make up
make ingest
make transform
make optimize
make test
make dashboard
```

Airflow is at `http://localhost:8080` (`admin` / `admin` in this development compose setup); its monthly DAG runs ingestion. Streamlit is at `http://localhost:8501`. `make transform` also runs dbt after writing geocodes into PostgreSQL. Raw/processed files and cache are ignored by Git. Re-run ingestion safely; raw content hashes make it idempotent.

## Model and validation

Risk shrinkage and MCLP equations are in [docs/math.md](docs/math.md). Configuration defaults are fatal/injury/damage weights 10/3/1. Time blocks are 00–06, 06–10, 10–16, 16–20, and 20–24. The solver exports a p=1..20 coverage curve and 5/8/10/15-minute sensitivity comparison. It fits on events through 2024 and evaluates 2025 onward against seeded random, greedy hotspot, and uniform spatial-grid baselines. Shift placement is jointly optimized with a default cap of two units relocated between adjacent blocks (`baq optimize --max-relocations N`).

## Limitations and next steps

- Addresses are matched to an OSM road name and represented by an edge point. Exact crash/intersection geocoding is not established; inspect the generated failure reasons and low confidence before operational use. Ingestion's hash key preserves changed source payloads as additional versions rather than overwriting older payloads.
- The source reports police-recorded incidents and has reporting bias; current-year rows may be preliminary.
- OSM-derived travel times use road speeds, not live or historical traffic. Unreachable paths are not covered.
- Candidate sites are a deterministic sample of graph nodes, not vetted depots or legal staging areas. No actual unit positions are supplied.
- Weighted counts are not literal Poisson counts; the Gamma–Poisson model is an approximate empirical Bayes risk smoother.
- dbt models materialize raw-to-analytic layers after the transform stage writes cleaned, geocoded records to PostgreSQL.
- Coverage charts are exported to `docs/img/` by `make optimize`; generated plots are ignored by Git until results are reviewed.

## License

Project code: MIT. See [LICENSE](LICENSE). Data licenses remain those of the cited providers.
