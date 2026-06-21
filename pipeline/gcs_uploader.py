"""
Carga de archivos Parquet a Google Cloud Storage.

Toma los archivos Parquet generados localmente en data/raw/
y los sube a GCS manteniendo exactamente la misma estructura
de particionamiento Hive. Esto es crítico: BigQuery va a leer
la estructura de carpetas para identificar las particiones.

Estructura en GCS (idéntica a la local):
    gs://bucket/raw/year=2024/month=01/day=15/sensors_20240115.parquet

Por qué mantener la misma estructura:
    Cuando BigQuery crea una External Table o carga datos desde GCS,
    puede detectar automáticamente las particiones si la estructura
    de carpetas sigue la convención Hive (key=value). Si cambiamos
    la estructura al subir, perdemos esa ventaja.
"""

from google.cloud import storage
from pathlib import Path
import sys

# Ruta local de datos raw
LOCAL_RAW_PATH = Path(__file__).parent.parent / "data" / "raw"

GCS_BUCKET_NAME = "mining-pipeline-learning-raw"
GCS_PREFIX      = "raw"   # carpeta dentro del bucket donde van los datos


def get_gcs_blob_name(local_file: Path) -> str:
    """
    Convierte una ruta local a su equivalente en GCS.

    Ejemplo:
        local:  data/raw/year=2024/month=01/day=15/sensors_20240115.parquet
        en GCS: raw/year=2024/month=01/day=15/sensors_20240115.parquet

    Args:
        local_file: Path del archivo local

    Returns:
        String con la ruta relativa dentro del bucket
    """
    # Tomamos la parte de la ruta desde "year=" en adelante
    # relative_to() nos da la ruta relativa respecto a LOCAL_RAW_PATH
    relative_path = local_file.relative_to(LOCAL_RAW_PATH)

    # Unimos con el prefijo GCS y convertimos separadores a "/" (estándar en GCS)
    return f"{GCS_PREFIX}/{relative_path.as_posix()}"


def upload_file(
    client: storage.Client,
    bucket: storage.Bucket,
    local_file: Path,
    verbose: bool = True,
) -> dict:
    """
    Sube un archivo individual a GCS.

    Args:
        client:     cliente de GCS autenticado
        bucket:     objeto Bucket de destino
        local_file: Path del archivo local a subir
        verbose:    si True, imprime progreso

    Returns:
        Diccionario con métricas de la operación
    """
    blob_name = get_gcs_blob_name(local_file)
    blob      = bucket.blob(blob_name)

    local_size_mb = round(local_file.stat().st_size / (1024 * 1024), 2)

    if verbose:
        print(f"  Subiendo: {local_file.name}")
        print(f"    → gs://{GCS_BUCKET_NAME}/{blob_name}")
        print(f"    → Tamaño: {local_size_mb} MB")

    # upload_from_filename lee el archivo local y lo sube a GCS
    # content_type le dice a GCS qué tipo de archivo es (útil para la consola web)
    blob.upload_from_filename(
        str(local_file),
        content_type="application/octet-stream",
    )

    if verbose:
        print(f"✓ Subido correctamente")

    return {
        "local_path": str(local_file),
        "gcs_path":   f"gs://{GCS_BUCKET_NAME}/{blob_name}",
        "size_mb":    local_size_mb,
        "status":     "success",
    }


def upload_all_parquet_files(verbose: bool = True) -> list[dict]:
    """
    Sube todos los archivos Parquet de data/raw/ a GCS.

    Flujo:
    1. Crea un cliente de GCS (usa Application Default Credentials automáticamente)
    2. Obtiene referencia al bucket
    3. Encuentra todos los .parquet en data/raw/ recursivamente
    4. Sube cada uno manteniendo la estructura de carpetas

    Returns:
        Lista de diccionarios con el resultado de cada archivo subido
    """
    # El cliente busca credenciales automáticamente en este orden:
    # 1. Variable de entorno GOOGLE_APPLICATION_CREDENTIALS
    # 2. gcloud auth application-default (que es lo que configuramos)
    # 3. Credenciales del entorno si corre en GCP (Cloud Run, GCE, etc.)
    client = storage.Client()
    bucket = client.bucket(GCS_BUCKET_NAME)

    # Verificar que el bucket existe antes de intentar subir
    #if not bucket.exists():
        #print(f"ERROR: El bucket '{GCS_BUCKET_NAME}' no existe.")
        #print(f"Crealo con: gcloud storage buckets create gs://{GCS_BUCKET_NAME} --location=us-central1")
        #sys.exit(1)

    # Nota: no llamamos a bucket.exists() porque requiere el permiso
    # storage.buckets.get, que el Service Account de este pipeline
    # no tiene por diseño (principio de mínimo privilegio -- solo damos
    # acceso a objetos, no a administración del bucket). Si el bucket
    # no existe, la subida va a fallar más abajo con un error igualmente
    # claro, así que esta verificación previa no es estrictamente necesaria.

    # Encontrar todos los Parquet recursivamente
    parquet_files = sorted(LOCAL_RAW_PATH.rglob("*.parquet"))

    if not parquet_files:
        print("No se encontraron archivos Parquet en data/raw/")
        print("Corré pipeline/parquet_writer.py primero.")
        sys.exit(1)

    if verbose:
        print(f"Archivos encontrados: {len(parquet_files)}")
        print(f"Destino: gs://{GCS_BUCKET_NAME}/{GCS_PREFIX}/")
        print()

    results = []
    for i, local_file in enumerate(parquet_files, 1):
        if verbose:
            print(f"[{i}/{len(parquet_files)}]")
        result = upload_file(client, bucket, local_file, verbose=verbose)
        results.append(result)
        if verbose:
            print()

    return results


if __name__ == "__main__":
    print("=" * 60)
    print("PIPELINE: Carga de Parquet a Google Cloud Storage")
    print("=" * 60)
    print()

    results = upload_all_parquet_files(verbose=True)

    # Resumen final
    successful = [r for r in results if r["status"] == "success"]
    total_mb   = sum(r["size_mb"] for r in successful)

    print("=" * 60)
    print("RESUMEN")
    print("=" * 60)
    print(f"Archivos subidos:  {len(successful)}/{len(results)}")
    print(f"Tamaño total:      {total_mb:.2f} MB")
    print()
    print("Archivos en GCS:")
    for r in successful:
        print(f"  {r['gcs_path']}")
    print()
    print("Podés verificar en la consola web:")
    print(f"  https://console.cloud.google.com/storage/browser/{GCS_BUCKET_NAME}")