# Optimizador de respuesta a siniestros viales de Barranquilla

Proyecto de ingeniería de datos y optimización: ubicar `p` unidades de respuesta para cubrir la mayor proporción, ponderada por gravedad, de siniestros viales dentro de `T` minutos. Usa los datos abiertos de accidentalidad del Distrito (datos.gov.co, `yb9r-2dsi`) y la red vial de OpenStreetMap.

El proceso descarga los datos de Socrata con paginación e idempotencia, normaliza gravedad y hora, geocodifica cada dirección a la intersección OSM de sus dos vías, estima el riesgo con un modelo Gamma–Poisson (Bayes empírico) y resuelve el problema de máxima cobertura (MCLP) con su cota LP. Consulte [README.md](README.md), [resultados](docs/results.md), [diccionario de datos](docs/data_dictionary.md) y [modelo matemático](docs/math.md).

## Resultados (medidos el 2026-12-03)

- **Geocodificación:** 82,2 % de los 28.865 registros ubicados en la red OSM; 71,0 % en la intersección exacta de las dos vías.
- **Cobertura con 5 unidades y T = 4 min:** entre 78,0 % y 81,5 % de la demanda ponderada por franja horaria.
- **Validación fuera de muestra:** con ajuste hasta 2024 y prueba en 2025–2026, el MCLP cubre entre 76,3 % y 81,1 %. Las comparaciones dan:
  - ubicación aleatoria: entre 35,7 % y 43,2 %;
  - cuadrícula uniforme: entre 21,6 % y 32,4 %;
  - heurística voraz: entre 76,5 % y 82,1 %, un resultado comparable.
- **Solver:** todas las soluciones son óptimas probadas, con brecha frente a la relajación LP ≤ 0,55 %.

```bash
uv sync --extra dev --extra dashboard
docker compose up -d --build
make ingest
make transform
make optimize
uv run baq report
make test
make dashboard
```

Limitaciones: la geocodificación ubica la intersección, no el punto exacto del choque. Los tiempos de viaje usan velocidades de flujo libre de OSM, sin tráfico. Los datos son reportes policiales, con su sesgo de registro.
