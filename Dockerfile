FROM python:3.12-slim
WORKDIR /workspace
RUN apt-get update && apt-get install -y --no-install-recommends build-essential g++ && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir '.[dashboard]'
COPY app ./app
CMD ["streamlit", "run", "app/dashboard.py", "--server.address=0.0.0.0"]
