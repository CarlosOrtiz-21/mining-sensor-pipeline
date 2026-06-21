"""
Carga de datos desde GCS hacia una tabla nativa de BigQuery.

Crea (si no existe) una tabla particionada por fecha y clusterizada por tag,
y carga los archivos Parquet desde GCS usando un "load job" de BigQuery.

Nota de diseño importante:
    La API de load jobs de BigQuery solo soporta UN comodín (*) por URI,
    no patrones multinivel como raw/*/*/*/*.parquet ni recursivos (**).
    Por eso, en vez de depender de un patrón glob, listamos explícitamente
    los archivos Parquet en GCS usando el cliente de Storage y pasamos
    la lista completa de URIs al load job. Esto es más robusto y es el
    patrón recomendado cuando la cantidad de archivos es manejable.

Decisiones de diseño de la tabla:
    - Partitioning por timestamp (día): permite "partition pruning" --
      queries que filtran por fecha solo escanean las particiones relevantes.
    - Clustering por tag: dentro de cada partición, los datos quedan
      físicamente ordenados por tag, acelerando queries que filtran por sensor.
    - Tabla nativa (no external): los datos se copian a almacenamiento
      interno de BigQuery para máxima performance de query.
"""

from google.cloud import bigquery
from google.cloud import storage

PROJECT_ID  = "mining-data-pipeline-learning"
DATASET_ID  = "mining_sensors"
TABLE_ID    = "sensor_readings"
GCS_BUCKET  = "mining-pipeline-learning-raw"
GCS_PREFIX  = "raw/"

FULL_TABLE_ID = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"


def list_parquet_uris_in_gcs(bucket_name: str, prefix: str) -> list[str]:
    """
    Lista todos los archivos .parquet dentro de un bucket/prefix de GCS
    y devuelve sus URIs completas (gs://...).
    """
    storage_client = storage.Client()
    blobs = storage_client.list_blobs(bucket_name, prefix=prefix)

    uris = [
        f"gs://{bucket_name}/{blob.name}"
        for blob in blobs
        if blob.name.endswith(".parquet")
    ]
    return uris


def create_table_if_not_exists(client: bigquery.Client) -> bigquery.Table:
    """
    Crea la tabla con partitioning y clustering si todavía no existe.
    Si ya existe, simplemente la retorna (operación idempotente).
    """
    schema = [
        bigquery.SchemaField("timestamp",    "TIMESTAMP", mode="REQUIRED"),
        bigquery.SchemaField("tag",          "STRING",    mode="REQUIRED"),
        bigquery.SchemaField("value",        "FLOAT64",   mode="REQUIRED"),
        bigquery.SchemaField("unit",         "STRING",    mode="NULLABLE"),
        bigquery.SchemaField("anomaly_type", "STRING",    mode="NULLABLE"),
        bigquery.SchemaField("is_valid",     "BOOLEAN",   mode="REQUIRED"),
    ]

    table = bigquery.Table(FULL_TABLE_ID, schema=schema)

    table.time_partitioning = bigquery.TimePartitioning(
        type_=bigquery.TimePartitioningType.DAY,
        field="timestamp",
    )

    table.clustering_fields = ["tag"]

    table = client.create_table(table, exists_ok=True)

    return table


def load_parquet_from_gcs(client: bigquery.Client, verbose: bool = True) -> bigquery.LoadJob:
    """
    Lanza un load job que lee los Parquet de GCS (listados explícitamente)
    y los inserta en BigQuery.
    """
    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET,
        write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
    )

    parquet_uris = list_parquet_uris_in_gcs(GCS_BUCKET, prefix=GCS_PREFIX)

    if not parquet_uris:
        raise RuntimeError(
            f"No se encontraron archivos .parquet en gs://{GCS_BUCKET}/{GCS_PREFIX}"
        )

    if verbose:
        print(f"Archivos encontrados: {len(parquet_uris)}")
        for uri in parquet_uris:
            print(f"  - {uri}")
        print()
        print(f"Destino: {FULL_TABLE_ID}")
        print()

    load_job = client.load_table_from_uri(
        parquet_uris,
        FULL_TABLE_ID,
        job_config=job_config,
    )

    if verbose:
        print(f"  Job ID: {load_job.job_id}")
        print(f"  Esperando a que termine...")

    load_job.result()

    if verbose:
        print(f"  ✓ Job completado")

    return load_job


def verify_loaded_data(client: bigquery.Client) -> None:
    """
    Corre queries de verificación sobre la tabla recién cargada.
    """
    query = f"""
        SELECT
            COUNT(*)                                       AS total_rows,
            COUNT(DISTINCT tag)                            AS unique_tags,
            MIN(timestamp)                                 AS min_timestamp,
            MAX(timestamp)                                 AS max_timestamp,
            COUNTIF(is_valid)                              AS valid_rows,
            COUNTIF(NOT is_valid)                          AS invalid_rows,
            ROUND(100 * AVG(CAST(is_valid AS INT64)), 2)   AS pct_valid
        FROM `{FULL_TABLE_ID}`
    """

    print()
    print("Verificación post-carga:")
    print()

    results = client.query(query).result()
    for row in results:
        print(f"  Filas totales:    {row.total_rows:,}")
        print(f"  Tags únicos:      {row.unique_tags}")
        print(f"  Rango temporal:   {row.min_timestamp} → {row.max_timestamp}")
        print(f"  Filas válidas:    {row.valid_rows:,} ({row.pct_valid}%)")
        print(f"  Filas inválidas:  {row.invalid_rows:,}")


if __name__ == "__main__":
    print("=" * 60)
    print("PIPELINE: Carga de datos GCS → BigQuery")
    print("=" * 60)
    print()

    client = bigquery.Client(project=PROJECT_ID)

    print("Verificando/creando tabla...")
    table = create_table_if_not_exists(client)
    print(f"  ✓ Tabla lista: {table.full_table_id}")
    print(f"  ✓ Particionada por: timestamp (día)")
    print(f"  ✓ Clusterizada por: tag")
    print()

    load_parquet_from_gcs(client, verbose=True)

    verify_loaded_data(client)

    print()
    print("=" * 60)
    print(f"Podés explorar la tabla en:")
    print(f"https://console.cloud.google.com/bigquery?project={PROJECT_ID}")
    print("=" * 60)