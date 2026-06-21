"""
Escritor de archivos Parquet con particionamiento por fecha.

Toma un DataFrame de pandas (generado por sensor_simulator.py) y lo guarda
en formato Parquet particionado por año/mes/día bajo la carpeta data/raw/.

Convención de particionamiento: Hive partitioning
    data/raw/year=YYYY/month=MM/day=DD/sensors_YYYYMMDD.parquet

Esta estructura permite a BigQuery hacer "partition pruning": cuando una query
filtra por fecha, BigQuery solo escanea las carpetas relevantes, ignorando
todo lo demás. Resultado: queries más rápidas y menor costo.
"""

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pathlib import Path
from datetime import datetime, date
import sys
import os

# Agregamos la raíz del proyecto al path para poder importar desde data_generator
sys.path.append(str(Path(__file__).parent.parent))
from data_generator.sensor_simulator import generate_sensor_data


# Ruta base donde se guardan los archivos raw (relativa a la raíz del proyecto)
RAW_DATA_PATH = Path(__file__).parent.parent / "data" / "raw"


def get_partition_path(base_path: Path, target_date: date) -> Path:
    """
    Construye la ruta de partición para una fecha dada.

    Args:
        base_path: carpeta raíz donde viven los datos raw
        target_date: la fecha para la cual construir la ruta

    Returns:
        Path con estructura: base_path/year=YYYY/month=MM/day=DD/

    Ejemplo:
        get_partition_path(Path("data/raw"), date(2024, 1, 15))
        → Path("data/raw/year=2024/month=01/day=15")
    """
    return (
        base_path
        / f"year={target_date.year}"
        / f"month={target_date.month:02d}"
        / f"day={target_date.day:02d}"
    )


def define_parquet_schema() -> pa.Schema:
    """
    Define el schema explícito del archivo Parquet.

    ¿Por qué definir el schema explícitamente en vez de dejarlo inferir a pandas?
    Porque la inferencia automática puede dar sorpresas:
    - pandas puede inferir "timestamp" como object (string) en vez de timestamp
    - "is_valid" puede quedar como int64 (0/1) en vez de bool
    - Si un día no hay anomalías, "anomaly_type" podría inferirse diferente

    Con un schema explícito, garantizamos que BigQuery siempre recibe
    exactamente los tipos que espera, sin importar qué datos lleguen ese día.

    Returns:
        Schema de PyArrow con los tipos de datos correctos para cada columna
    """
    return pa.schema([
        pa.field("timestamp",    pa.timestamp("us", tz="UTC")),  # microsegundos, UTC
        pa.field("tag",          pa.string()),
        pa.field("value",        pa.float64()),
        pa.field("unit",         pa.string()),
        pa.field("anomaly_type", pa.string()),
        pa.field("is_valid",     pa.bool_()),
    ])


def dataframe_to_parquet(
    df: pd.DataFrame,
    target_date: date,
    compression: str = "snappy",
    base_path: Path = None,
) -> Path:
    """
    Convierte un DataFrame a Parquet y lo guarda en la partición correcta.

    Args:
        df: DataFrame con las columnas definidas en define_parquet_schema()
        target_date: fecha de los datos (define la carpeta de partición)
        compression: algoritmo de compresión. "snappy" es el estándar de la industria
                     para datos analíticos: buen balance entre velocidad y compresión.
                     Alternativas: "gzip" (más compresión, más lento), "none" (sin compresión)
        base_path: carpeta raíz donde escribir. Si es None, usa RAW_DATA_PATH
                    (el comportamiento normal en producción). Los tests pueden
                    pasar un directorio temporal acá para no ensuciar data/raw/ real.

    Returns:
        Path del archivo Parquet creado
    """
    if base_path is None:
        base_path = RAW_DATA_PATH
    # 1. Construir y crear la carpeta de partición si no existe
    partition_path = get_partition_path(base_path, target_date)
    partition_path.mkdir(parents=True, exist_ok=True)

    # 2. Nombre del archivo dentro de la partición
    filename = f"sensors_{target_date.strftime('%Y%m%d')}.parquet"
    output_path = partition_path / filename

    # 3. Convertir el timestamp a UTC explícitamente
    #    PyArrow es estricto con zonas horarias: si el timestamp no tiene timezone,
    #    hay que asignársela antes de escribir con schema que define tz="UTC"
    df = df.copy()
    if df["timestamp"].dt.tz is None:
        df["timestamp"] = df["timestamp"].dt.tz_localize("UTC")

    # 4. Convertir DataFrame a tabla de PyArrow con el schema explícito
    schema = define_parquet_schema()
    table = pa.Table.from_pandas(df, schema=schema, preserve_index=False)

    # 5. Escribir el archivo Parquet con compresión Snappy
    pq.write_table(
        table,
        output_path,
        compression=compression,
    )

    return output_path


def generate_and_save_day(
    target_date: date,
    seed: int = 42,
    verbose: bool = True,
) -> dict:
    """
    Pipeline completo para un día: genera datos + valida + guarda en Parquet.

    Este es el punto de entrada principal que vamos a llamar desde el orquestador
    (más adelante en el proyecto). Por ahora lo llamamos directamente para probar.

    Args:
        target_date: fecha del día a procesar
        seed: semilla para reproducibilidad
        verbose: si True, imprime estadísticas del proceso

    Returns:
        Diccionario con métricas del proceso (útil para logging y monitoreo)
    """
    if verbose:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] Procesando {target_date}...")

    # Definir ventana de tiempo: todo el día, de 00:00:00 a 23:59:59
    start_time = datetime.combine(target_date, datetime.min.time())  # 00:00:00
    end_time   = datetime.combine(target_date, datetime.max.time().replace(microsecond=0))  # 23:59:59

    # Generar datos simulados para todo el día
    df = generate_sensor_data(
        start_time=start_time,
        end_time=end_time,
        frequency_seconds=1,
        seed=seed,
    )

    # Guardar en Parquet
    output_path = dataframe_to_parquet(df, target_date)

    # Calcular tamaño del archivo generado
    file_size_mb = output_path.stat().st_size / (1024 * 1024)

    # Métricas del proceso
    metrics = {
        "date":             str(target_date),
        "total_rows":       len(df),
        "valid_rows":       int(df["is_valid"].sum()),
        "invalid_rows":     int((~df["is_valid"]).sum()),
        "anomaly_counts":   df["anomaly_type"].value_counts().to_dict(),
        "output_path":      str(output_path),
        "file_size_mb":     round(file_size_mb, 2),
    }

    if verbose:
        print(f"  → Filas totales:    {metrics['total_rows']:,}")
        print(f"  → Filas válidas:    {metrics['valid_rows']:,} ({metrics['valid_rows']/metrics['total_rows']*100:.1f}%)")
        print(f"  → Filas inválidas:  {metrics['invalid_rows']:,} ({metrics['invalid_rows']/metrics['total_rows']*100:.1f}%)")
        print(f"  → Archivo:          {output_path}")
        print(f"  → Tamaño:           {file_size_mb:.2f} MB")

    return metrics


if __name__ == "__main__":
    print("=" * 60)
    print("PIPELINE: Generación y escritura de datos en Parquet")
    print("=" * 60)
    print()

    # Procesamos 3 días consecutivos para ver el particionamiento en acción
    fechas = [
        date(2024, 1, 15),
        date(2024, 1, 16),
        date(2024, 1, 17),
    ]

    resultados = []
    for i, fecha in enumerate(fechas):
        resultado = generate_and_save_day(fecha, seed=42 + i)
        resultados.append(resultado)
        print()

    # Resumen final
    print("=" * 60)
    print("RESUMEN")
    print("=" * 60)
    total_filas = sum(r["total_rows"] for r in resultados)
    total_mb    = sum(r["file_size_mb"] for r in resultados)
    print(f"Días procesados:  {len(resultados)}")
    print(f"Filas totales:    {total_filas:,}")
    print(f"Tamaño total:     {total_mb:.2f} MB")
    print()
    print("Estructura de archivos generada:")
    for r in resultados:
        print(f"  {r['output_path']}  ({r['file_size_mb']} MB)")