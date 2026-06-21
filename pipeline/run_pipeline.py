"""
Orquestador del pipeline batch completo: genera datos simulados, los guarda
en Parquet, los sube a Cloud Storage, y los carga en BigQuery.

Este es el punto de entrada único que corre el contenedor Docker.

Variables de entorno que controlan el comportamiento:
    PIPELINE_DATE: fecha a procesar (YYYY-MM-DD). Default: ayer.
    SKIP_GCP: si está seteada a "true", salta los pasos de GCS/BigQuery
              (útil para probar solo la parte local, sin credenciales).
"""

from datetime import date, timedelta
import os

from pipeline.parquet_writer import generate_and_save_day
from pipeline.gcs_uploader import upload_all_parquet_files
from pipeline.bigquery_loader import (
    create_table_if_not_exists,
    load_parquet_from_gcs,
    verify_loaded_data,
)
from google.cloud import bigquery


def get_dates_to_process() -> list[date]:
    """Determina qué fecha(s) procesar, vía PIPELINE_DATE o por defecto ayer."""
    fecha_env = os.environ.get("PIPELINE_DATE")

    if fecha_env:
        año, mes, dia = map(int, fecha_env.split("-"))
        return [date(año, mes, dia)]

    ayer = date.today() - timedelta(days=1)
    return [ayer]


def should_skip_gcp() -> bool:
    """
    Permite correr el pipeline SOLO localmente (sin GCP) seteando
    SKIP_GCP=true. Útil para pruebas rápidas sin necesitar credenciales.
    """
    return os.environ.get("SKIP_GCP", "false").lower() == "true"


def main():
    print("=" * 60)
    print("ORQUESTADOR DEL PIPELINE BATCH COMPLETO")
    print("=" * 60)
    print()

    fechas = get_dates_to_process()
    skip_gcp = should_skip_gcp()

    print(f"Fechas a procesar: {fechas}")
    print(f"Pasos de GCP: {'OMITIDOS (SKIP_GCP=true)' if skip_gcp else 'incluidos'}")
    print()

    # --- Etapa 1: generación + escritura local en Parquet ---
    print("-" * 60)
    print("ETAPA 1: Generación de datos y escritura en Parquet")
    print("-" * 60)
    for fecha in fechas:
        generate_and_save_day(fecha, seed=42)
        print()

    if skip_gcp:
        print("Pipeline completado (sin pasos de GCP).")
        return

    # --- Etapa 2: subida a Cloud Storage ---
    print("-" * 60)
    print("ETAPA 2: Carga a Google Cloud Storage")
    print("-" * 60)
    upload_all_parquet_files(verbose=True)

    # --- Etapa 3: carga a BigQuery ---
    print("-" * 60)
    print("ETAPA 3: Carga a BigQuery")
    print("-" * 60)
    client = bigquery.Client()
    create_table_if_not_exists(client)
    load_parquet_from_gcs(client, verbose=True)
    verify_loaded_data(client)

    print()
    print("=" * 60)
    print("Pipeline completado: generación → Parquet → GCS → BigQuery")
    print("=" * 60)


if __name__ == "__main__":
    main()