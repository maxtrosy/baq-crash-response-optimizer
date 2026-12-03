# Data dictionary

## Source inspection

Queried the live Socrata endpoint `https://www.datos.gov.co/resource/yb9r-2dsi.json` on 2026-12-03. The API returned **28,865 rows** for the unfiltered count query. A source metadata request reports **Accidentalidad en Barranquilla**, attribution to Alcaldía Distrital de Barranquilla, and **Creative Commons Attribution-ShareAlike 4.0 International**. The dataset description says current-year data are preliminary and may change.

Observed top-level keys on returned records:

| Field | Observed meaning/use |
|---|---|
| `fecha_accidente` | ISO datetime; event date/time used for watermark and date |
| `hora_accidente` | String time, e.g. `01:30:00:am`; parsed to hour |
| `gravedad_accidente` | Observed values `Con heridos`, `Solo daños`, `Con muertos` |
| `clase_accidente` | Source crash class, e.g. `Atropello`, `Choque` |
| `sitio_exacto_accidente` | Colombian-style location/address, e.g. `CL 87 9H 24`, `CL 110 CR 46`, `AV CIRCUNVALAR CR 9G` |
| `cant_heridos_en_sitio_accidente` | Optional source-reported injured count; may be absent |
| `cantidad_accidentes` | Source count, observed as numeric string such as `1.0` |
| `a_o_accidente` | Source year as string |
| `mes_accidente` | Spanish/English source month label, sample `January` |
| `dia_accidente` | Source weekday label, sample `Mon` |

No stable source row identifier was present in the observed schema. Ingestion therefore uses SHA-256 over canonicalized full JSON as its deterministic idempotency key. The record hash is content-based: a source correction changes the hash and adds a new raw row rather than updating the old version.

To sample address shapes, queried distinct non-null `sitio_exacto_accidente` values grouped and ordered by frequency. High-frequency real examples included `CL 110 CR 9G` (77), `CL 110 CR 6` (66), `VIA 40 CL 85` (53), `AV CIRCUNVALAR CR 9G` (41), `CALLE 110 CARRERA 43` (32), and `CR 38 CL 110` (25). Parser tests include these observed forms. Other edge cases in the tests exercise plate addresses and letter suffixes; those are parser cases, not claims about their frequency in the source.

Severity normalization maps `Con muertos` to ordinal 3 / fatal, `Con heridos` to 2 / injury, and `Solo daños` to 1 / damage-only. Weights default to 10/3/1 and are configurable via environment. Unknown values are retained as `unknown` with weight zero.

Addresses are parsed into road type, road number, optional cross-street, and optional plate. Geocoding matches a normalized road name against OSM way names and uses a representative point on a matched way. This is explicitly a low-confidence road-level approximation, not a validated intersection or crash coordinate. Unparseable addresses and absent OSM roads carry separate failure reasons. The share is calculated by the transform command and displayed in the dashboard; it must not be interpreted as precise address-level geocoding.
