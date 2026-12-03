"""Monthly Socrata ingestion schedule."""

from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG("baq_monthly_crash_ingest", start_date=datetime(2025, 1, 1), schedule="@monthly",
         catchup=False, tags=["baq", "ingestion"]) as dag:
    BashOperator(task_id="ingest", bash_command="PYTHONPATH=/opt/airflow/src python -m baq.cli ingest")
