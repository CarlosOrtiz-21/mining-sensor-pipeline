# Mining Sensor Data Pipeline — Batch Ingestion to GCP

> A simulated industrial data pipeline that generates, validates, and loads mining sensor data (historian-style time series) into Google Cloud Platform, using Parquet, Cloud Storage, and BigQuery — fully containerized with Docker.

**Author:** Carlos Ortiz — [GitHub](https://github.com/CarlosOrtiz-21) · [LinkedIn](https://www.linkedin.com/in/carlosortizg/)

> **Disclaimer:** This is an independent, educational portfolio project. It was inspired by the technical requirements of a public job posting for a Data Engineer role at a mining-tech company, used here only as a realistic learning scenario. This project is **not affiliated with, endorsed by, or built for any specific employer**. All data is synthetically generated; no real industrial or proprietary data is used.

> Part of a broader Data Engineering portfolio series — see [all projects](https://github.com/CarlosOrtiz-21) on my profile.

---

## 1. What this project does

This pipeline simulates a full batch ingestion flow for industrial sensor data, similar to what a mining operation's historian system (PI System, SCADA, etc.) would produce, and moves it into a cloud-native analytics stack:

```
┌─────────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐     ┌────────────────┐
│  Sensor          │     │  Parquet      │     │  Cloud       │     │  BigQuery     │     │  SQL Analytics  │
│  Simulator       │ ──► │  Writer       │ ──► │  Storage     │ ──► │  (native      │ ──► │  (partition     │
│  (12 tags,       │     │  (Hive        │     │  (raw layer) │     │  table,       │     │  pruning,       │
│  4 plant areas)  │     │  partitioned) │     │              │     │  partitioned + │     │  clustering,    │
│                   │     │               │     │              │     │  clustered)    │     │  anomaly SQL)   │
└─────────────────┘     └──────────────┘     └─────────────┘     └──────────────┘     └────────────────┘
```

The simulator generates realistic sensor behavior: oscillating baseline signal (sine wave), Gaussian noise, and injected anomalies (spikes, stuck sensors, out-of-range readings) — with physical validity checks (`is_valid`) so downstream consumers can distinguish "operationally anomalous" from "physically impossible" readings.

## 2. Tech stack

| Layer | Technology |
|---|---|
| Language / package management | Python 3.11, `uv` |
| Data generation & transformation | pandas, numpy |
| Columnar storage | Apache Parquet (PyArrow), Snappy compression |
| Cloud storage | Google Cloud Storage (Hive-partitioned raw layer) |
| Data warehouse | Google BigQuery (native table, time-partitioned, clustered) |
| Containerization | Docker (multi-stage build with `uv`) |
| Identity / auth | Dedicated GCP Service Account, least-privilege IAM roles |
| Testing | pytest (20 automated tests) |

## 3. Architecture & design decisions

This section documents the *why* behind each major choice — the kind of detail an interviewer would probe for.

### 3.1 Hive-style partitioning (`year=/month=/day=`)
Data is partitioned by date both in GCS (folder structure) and in BigQuery (native `TimePartitioning` by day). This enables **partition pruning**: a query filtering on a date range only scans the relevant partitions instead of the full table, reducing both cost and latency. Verified directly in this project — see Section 6.

### 3.2 Clustering by `tag`
On top of date partitioning, the BigQuery table is clustered by `tag`. Most operational queries filter by a specific piece of equipment (e.g., "show me CRUSHER_01 vibration"), so clustering keeps physically related rows together on disk, speeding up those filters.

### 3.3 Explicit schema, not inferred
Both the Parquet writer and the BigQuery loader use an explicit schema (`pyarrow.schema(...)` / `bigquery.SchemaField(...)`) instead of letting the tools infer types. This avoids silent type drift (e.g., `is_valid` becoming `int64` instead of `bool` on a day with no anomalies) — a common source of broken downstream pipelines.

### 3.4 Physical validity vs. normal operating range
Each sensor tag has two distinct ranges: `normal_min/max` (where the equipment typically operates) and `physical_min/max` (the absolute limits physics allows). This distinction allows the pipeline to flag truly impossible readings (`is_valid = False`) separately from values that are merely outside normal operation but still physically plausible — mirroring how real data-quality validation works against historian data.

### 3.5 Single load-job URI limitation
BigQuery's `load_table_from_uri` only supports a single wildcard per URI — it does **not** support multi-level glob patterns (`*/*/*/*.parquet`) or recursive wildcards (`**`) the way a local filesystem glob would. The loader instead lists Parquet files explicitly via the GCS client and passes the full URI list to the load job — a pattern that scales fine for moderate file counts and avoids ambiguous wildcard behavior.

### 3.6 Service Account with least-privilege IAM
The containerized pipeline authenticates as a dedicated Service Account (`mining-pipeline-sa`), not a personal Google identity. It holds exactly three roles: `storage.objectAdmin` (read/write objects, not bucket administration), `bigquery.dataEditor`, and `bigquery.jobUser`. The credentials file is mounted into the container at runtime as a read-only volume — never baked into the image — keeping secrets out of the image layers and image registry.

### 3.7 Docker layer caching
The `Dockerfile` copies `pyproject.toml` + `uv.lock` and installs dependencies **before** copying the application code. Since dependencies change far less often than code, this lets Docker cache the (slow) `uv sync` step across rebuilds, so iterating on code is fast — only the changed layer and everything after it gets rebuilt.

### 3.8 `WRITE_TRUNCATE` load strategy
The BigQuery load job uses `WRITE_TRUNCATE` (replace all data on each load) rather than `WRITE_APPEND`. This keeps the pipeline idempotent during development — re-running it never produces duplicates. A production version processing incremental daily loads would switch to `WRITE_APPEND` with partition-level overwrite logic instead.

## 4. Project structure

```
proyecto-1-batch-pipeline/
├── data_generator/
│   ├── plant_config.py       # Sensor tag metadata (12 tags, 4 plant areas)
│   └── sensor_simulator.py   # Signal + noise + anomaly generation
├── pipeline/
│   ├── parquet_writer.py     # Hive-partitioned Parquet writer, explicit schema
│   ├── gcs_uploader.py       # Upload to Cloud Storage
│   ├── bigquery_loader.py    # Partitioned + clustered BigQuery table & load job
│   └── run_pipeline.py       # Single entry point orchestrating the full flow
├── docker/
│   └── Dockerfile            # Multi-stage build (uv + Python 3.11-slim)
├── tests/
│   ├── test_plant_config.py
│   ├── test_sensor_simulator.py
│   └── test_parquet_writer.py
├── data/                     # Generated locally (gitignored)
├── pyproject.toml
└── README.md
```

## 5. How to run it

### 5.1 Local (Python + uv)

```bash
uv sync
uv run python -m pipeline.run_pipeline
```

By default, processes "yesterday." Override the date and control GCP steps via environment variables:

```bash
# Windows PowerShell
$env:PIPELINE_DATE="2024-05-01"
$env:GOOGLE_APPLICATION_CREDENTIALS="gcp-credentials.json"
uv run python -m pipeline.run_pipeline

# Local-only run, no GCP credentials needed
$env:SKIP_GCP="true"
uv run python -m pipeline.run_pipeline
```

### 5.2 Containerized (Docker)

```bash
docker build -f docker/Dockerfile -t mining-pipeline:v1 .

docker run --rm `
  -e PIPELINE_DATE=2024-05-01 `
  -e GOOGLE_APPLICATION_CREDENTIALS=/app/credentials/gcp-credentials.json `
  -v "${PWD}/data:/app/data" `
  -v "${PWD}/gcp-credentials.json:/app/credentials/gcp-credentials.json:ro" `
  mining-pipeline:v1
```

> The credentials file is **never** copied into the image — it's mounted as a read-only volume at runtime. See Section 3.6.

### 5.3 GCP setup (one-time)

```bash
# Create the bucket
gcloud storage buckets create gs://mining-pipeline-learning-raw --location=us-central1

# Create the BigQuery dataset
bq mk --location=us-central1 --dataset YOUR_PROJECT_ID:mining_sensors

# Create the Service Account + least-privilege roles
gcloud iam service-accounts create mining-pipeline-sa
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:mining-pipeline-sa@YOUR_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"
# ...(bigquery.dataEditor, bigquery.jobUser — see Section 3.6)

gcloud iam service-accounts keys create gcp-credentials.json \
  --iam-account=mining-pipeline-sa@YOUR_PROJECT_ID.iam.gserviceaccount.com
```

## 6. Sample analytics — partition pruning in action

Querying without a date filter scans the full table; filtering by `DATE(timestamp)` lets BigQuery skip irrelevant partitions entirely:

```sql
-- Scans all partitions
SELECT COUNT(*) FROM `project.mining_sensors.sensor_readings`;

-- Scans only the 2024-01-15 partition
SELECT COUNT(*) FROM `project.mining_sensors.sensor_readings`
WHERE DATE(timestamp) = '2024-01-15';
```

Anomaly breakdown by plant area, derived from the tag naming convention (`AREA.EQUIPMENT.VARIABLE`):

```sql
SELECT
    SPLIT(tag, '.')[OFFSET(0)] AS area,
    COUNTIF(anomaly_type = 'stuck') AS stuck_events,
    COUNTIF(anomaly_type = 'spike') AS spike_events
FROM `project.mining_sensors.sensor_readings`
GROUP BY area
ORDER BY stuck_events DESC;
```

## 7. Testing

20 automated tests with pytest, covering:
- Plant metadata integrity (physical vs. normal ranges, no duplicate tags)
- Statistical correctness of the simulator (reproducibility via seed, anomaly rate within expected bounds, physical validity of all "valid" readings)
- Parquet write/read round-trip integrity and Hive partition path correctness

```bash
uv run pytest -v
```

## 8. Possible next steps

- Switch the load strategy to incremental (`WRITE_APPEND` + partition-level overwrite) for true daily batch processing
- Add Cloud Monitoring / alerting on data quality metrics (`pct_valid`, anomaly rate)
- Orchestrate with Cloud Composer / Airflow for scheduled daily runs (see Project 3 in this series)

---

---

# Pipeline de Datos de Sensores Mineros — Ingesta Batch a GCP

> Un pipeline de datos industriales simulados que genera, valida, y carga datos de sensores mineros (series de tiempo estilo historian) en Google Cloud Platform, usando Parquet, Cloud Storage y BigQuery — completamente contenerizado con Docker.

**Autor:** Carlos Ortiz — [GitHub](https://github.com/CarlosOrtiz-21) · [LinkedIn](https://www.linkedin.com/in/carlosortizg/)

> **Aclaración:** Este es un proyecto de portafolio independiente con fines educativos. Fue inspirado en los requisitos técnicos de una oferta de trabajo pública para un rol de Data Engineer en una empresa de tecnología minera, usada aquí únicamente como escenario realista de aprendizaje. Este proyecto **no está afiliado, respaldado, ni fue construido para ningún empleador específico**. Todos los datos son generados sintéticamente; no se usa información industrial o propietaria real.

> Parte de una serie más amplia de portafolio en Data Engineering — ver [todos los proyectos](https://github.com/CarlosOrtiz-21) en mi perfil.

---

## 1. Qué hace este proyecto

Este pipeline simula un flujo completo de ingesta batch para datos de sensores industriales, similar a lo que produciría un sistema historian de una operación minera (PI System, SCADA, etc.), y los mueve hacia un stack analítico cloud-native:

```
┌─────────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐     ┌────────────────┐
│  Simulador de    │     │  Escritor     │     │  Cloud       │     │  BigQuery     │     │  Analítica SQL  │
│  Sensores        │ ──► │  Parquet      │ ──► │  Storage     │ ──► │  (tabla       │ ──► │  (partition      │
│  (12 tags,       │     │  (particionado│     │  (capa raw)  │     │  nativa,      │     │  pruning,        │
│  4 áreas)         │     │  Hive)        │     │              │     │  particionada+│     │  clustering,     │
│                   │     │               │     │              │     │  clusterizada)│     │  SQL anomalías)  │
└─────────────────┘     └──────────────┘     └─────────────┘     └──────────────┘     └────────────────┘
```

El simulador genera comportamiento realista de sensores: señal base oscilante (onda seno), ruido gaussiano, y anomalías inyectadas (picos, sensores congelados, lecturas fuera de rango) — con validación de coherencia física (`is_valid`) para que los consumidores río abajo puedan distinguir entre "anómalo operacionalmente" y "físicamente imposible".

## 2. Stack tecnológico

| Capa | Tecnología |
|---|---|
| Lenguaje / gestión de paquetes | Python 3.11, `uv` |
| Generación y transformación de datos | pandas, numpy |
| Almacenamiento columnar | Apache Parquet (PyArrow), compresión Snappy |
| Almacenamiento en nube | Google Cloud Storage (capa raw particionada estilo Hive) |
| Data warehouse | Google BigQuery (tabla nativa, particionada por tiempo, clusterizada) |
| Contenerización | Docker (build multi-stage con `uv`) |
| Identidad / autenticación | Service Account dedicado, roles IAM de mínimo privilegio |
| Testing | pytest (20 tests automatizados) |

## 3. Arquitectura y decisiones de diseño

Esta sección documenta el *por qué* detrás de cada decisión importante — el tipo de detalle que un entrevistador indagaría.

### 3.1 Particionamiento estilo Hive (`year=/month=/day=`)
Los datos se particionan por fecha tanto en GCS (estructura de carpetas) como en BigQuery (`TimePartitioning` nativo por día). Esto habilita **partition pruning**: una query que filtra por rango de fechas solo escanea las particiones relevantes en vez de la tabla completa, reduciendo costo y latencia. Verificado directamente en este proyecto — ver Sección 6.

### 3.2 Clustering por `tag`
Además del particionamiento por fecha, la tabla de BigQuery está clusterizada por `tag`. La mayoría de las queries operacionales filtran por un equipo específico (ej. "mostrame la vibración del CRUSHER_01"), así que el clustering mantiene físicamente juntas las filas relacionadas en disco, acelerando esos filtros.

### 3.3 Schema explícito, no inferido
Tanto el escritor de Parquet como el cargador de BigQuery usan un schema explícito (`pyarrow.schema(...)` / `bigquery.SchemaField(...)`) en vez de dejar que las herramientas infieran los tipos. Esto evita desviaciones silenciosas de tipo (ej. que `is_valid` termine como `int64` en vez de `bool` en un día sin anomalías) — una fuente común de pipelines río abajo rotos.

### 3.4 Validez física vs. rango normal de operación
Cada tag de sensor tiene dos rangos distintos: `normal_min/max` (donde opera típicamente el equipo) y `physical_min/max` (los límites absolutos que la física permite). Esta distinción permite que el pipeline marque lecturas verdaderamente imposibles (`is_valid = False`) por separado de valores que están fuera de lo normal pero siguen siendo físicamente plausibles — reflejando cómo funciona realmente la validación de calidad de datos contra un historian real.

### 3.5 Limitación de un solo comodín por load job
`load_table_from_uri` de BigQuery solo soporta un comodín por URI — **no** soporta patrones glob multinivel (`*/*/*/*.parquet`) ni comodines recursivos (`**`) como sí lo haría un glob de sistema de archivos local. El cargador en cambio lista los archivos Parquet explícitamente vía el cliente de GCS y pasa la lista completa de URIs al load job — un patrón que escala bien para cantidades moderadas de archivos y evita comportamiento ambiguo de comodines.

### 3.6 Service Account con IAM de mínimo privilegio
El pipeline contenerizado se autentica como un Service Account dedicado (`mining-pipeline-sa`), no como una identidad personal de Google. Tiene exactamente tres roles: `storage.objectAdmin` (lectura/escritura de objetos, no administración del bucket), `bigquery.dataEditor`, y `bigquery.jobUser`. El archivo de credenciales se monta dentro del contenedor en tiempo de ejecución como volumen de solo lectura — nunca se incluye dentro de la imagen — manteniendo los secretos fuera de las capas de la imagen y del registro de imágenes.

### 3.7 Cacheo de capas de Docker
El `Dockerfile` copia `pyproject.toml` + `uv.lock` e instala las dependencias **antes** de copiar el código de la aplicación. Como las dependencias cambian con mucha menos frecuencia que el código, esto permite que Docker cachee el paso (lento) de `uv sync` entre reconstrucciones, así que iterar sobre el código es rápido — solo se reconstruye la capa modificada y todo lo que viene después.

### 3.8 Estrategia de carga `WRITE_TRUNCATE`
El load job de BigQuery usa `WRITE_TRUNCATE` (reemplaza todos los datos en cada carga) en vez de `WRITE_APPEND`. Esto mantiene el pipeline idempotente durante el desarrollo — volver a correrlo nunca produce duplicados. Una versión de producción que procese cargas diarias incrementales cambiaría a `WRITE_APPEND` con lógica de sobreescritura a nivel de partición.

## 4. Estructura del proyecto

```
proyecto-1-batch-pipeline/
├── data_generator/
│   ├── plant_config.py       # Metadata de tags de sensores (12 tags, 4 áreas)
│   └── sensor_simulator.py   # Generación de señal + ruido + anomalías
├── pipeline/
│   ├── parquet_writer.py     # Escritor Parquet particionado Hive, schema explícito
│   ├── gcs_uploader.py       # Carga a Cloud Storage
│   ├── bigquery_loader.py    # Tabla BigQuery particionada + clusterizada y load job
│   └── run_pipeline.py       # Punto de entrada único que orquesta el flujo completo
├── docker/
│   └── Dockerfile            # Build multi-stage (uv + Python 3.11-slim)
├── tests/
│   ├── test_plant_config.py
│   ├── test_sensor_simulator.py
│   └── test_parquet_writer.py
├── data/                     # Generado localmente (ignorado por git)
├── pyproject.toml
└── README.md
```

## 5. Cómo correrlo

### 5.1 Local (Python + uv)

```bash
uv sync
uv run python -m pipeline.run_pipeline
```

Por defecto procesa "ayer". Sobrescribí la fecha y controlá los pasos de GCP vía variables de entorno:

```powershell
# Windows PowerShell
$env:PIPELINE_DATE="2024-05-01"
$env:GOOGLE_APPLICATION_CREDENTIALS="gcp-credentials.json"
uv run python -m pipeline.run_pipeline

# Corrida solo local, sin necesitar credenciales de GCP
$env:SKIP_GCP="true"
uv run python -m pipeline.run_pipeline
```

### 5.2 Contenerizado (Docker)

```bash
docker build -f docker/Dockerfile -t mining-pipeline:v1 .

docker run --rm `
  -e PIPELINE_DATE=2024-05-01 `
  -e GOOGLE_APPLICATION_CREDENTIALS=/app/credentials/gcp-credentials.json `
  -v "${PWD}/data:/app/data" `
  -v "${PWD}/gcp-credentials.json:/app/credentials/gcp-credentials.json:ro" `
  mining-pipeline:v1
```

> El archivo de credenciales **nunca** se copia dentro de la imagen — se monta como volumen de solo lectura en tiempo de ejecución. Ver Sección 3.6.

### 5.3 Setup de GCP (una sola vez)

```bash
# Crear el bucket
gcloud storage buckets create gs://mining-pipeline-learning-raw --location=us-central1

# Crear el dataset de BigQuery
bq mk --location=us-central1 --dataset TU_PROJECT_ID:mining_sensors

# Crear el Service Account + roles de mínimo privilegio
gcloud iam service-accounts create mining-pipeline-sa
gcloud projects add-iam-policy-binding TU_PROJECT_ID \
  --member="serviceAccount:mining-pipeline-sa@TU_PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"
# ...(bigquery.dataEditor, bigquery.jobUser — ver Sección 3.6)

gcloud iam service-accounts keys create gcp-credentials.json \
  --iam-account=mining-pipeline-sa@TU_PROJECT_ID.iam.gserviceaccount.com
```

## 6. Ejemplo de analítica — partition pruning en acción

Consultar sin filtro de fecha escanea la tabla completa; filtrar por `DATE(timestamp)` permite a BigQuery saltarse particiones irrelevantes por completo:

```sql
-- Escanea todas las particiones
SELECT COUNT(*) FROM `project.mining_sensors.sensor_readings`;

-- Escanea solo la partición del 2024-01-15
SELECT COUNT(*) FROM `project.mining_sensors.sensor_readings`
WHERE DATE(timestamp) = '2024-01-15';
```

Desglose de anomalías por área de planta, derivado de la convención de nombres de tag (`ÁREA.EQUIPO.VARIABLE`):

```sql
SELECT
    SPLIT(tag, '.')[OFFSET(0)] AS area,
    COUNTIF(anomaly_type = 'stuck') AS eventos_stuck,
    COUNTIF(anomaly_type = 'spike') AS eventos_spike
FROM `project.mining_sensors.sensor_readings`
GROUP BY area
ORDER BY eventos_stuck DESC;
```

## 7. Testing

20 tests automatizados con pytest, cubriendo:
- Integridad de la metadata de la planta (rangos físicos vs. normales, sin tags duplicados)
- Corrección estadística del simulador (reproducibilidad vía seed, tasa de anomalías dentro de lo esperado, validez física de todas las lecturas "válidas")
- Integridad del ciclo escribir/leer de Parquet y corrección de rutas de partición Hive

```bash
uv run pytest -v
```

## 8. Posibles próximos pasos

- Cambiar la estrategia de carga a incremental (`WRITE_APPEND` + sobreescritura a nivel de partición) para procesamiento batch diario real
- Agregar Cloud Monitoring / alertas sobre métricas de calidad de datos (`pct_valid`, tasa de anomalías)
- Orquestar con Cloud Composer / Airflow para corridas diarias programadas (ver Proyecto 3 de esta serie)
