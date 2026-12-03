# Optimizador de respuesta a siniestros viales de Barranquilla

Proyecto de ingeniería de datos y optimización: ubicar `p` unidades de respuesta para cubrir la mayor proporción ponderada por gravedad de siniestros dentro de `T` minutos. Usa los datos abiertos de accidentalidad del Distrito y una red vial de OpenStreetMap.

El proceso descarga los datos de Socrata con paginación e idempotencia, normaliza gravedad y hora, intenta asociar direcciones con vías OSM, estima riesgo con un modelo Gamma–Poisson y resuelve máxima cobertura con un límite LP. Consulte [README.md](README.md), [diccionario de datos](docs/data_dictionary.md) y [modelo matemático](docs/math.md) para reproducirlo y conocer sus limitaciones.

```bash
uv sync --extra dev --extra dashboard
docker compose up -d --build
make ingest
make transform
make optimize
make test
make dashboard
```

La asociación geográfica es aproximada: una vía coincidente no confirma la intersección ni la coordenada exacta del choque. No se publican métricas de cobertura ni validación hasta ejecutar el proceso con Python 3.12, Docker y acceso a Socrata/OSM.
