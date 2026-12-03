.PHONY: up down ingest transform optimize test dashboard
up:
	docker compose up -d --build
down:
	docker compose down
ingest:
	uv run baq ingest
transform:
	uv run baq transform
	uv run dbt build --project-dir dbt --profiles-dir dbt
optimize:
	uv run baq optimize
test:
	uv run pytest
dashboard:
	uv run --extra dashboard streamlit run app/dashboard.py
