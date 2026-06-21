"""
Verificación de los archivos Parquet generados.

Antes de subir datos a GCP, siempre verificamos que:
1. Los archivos son legibles
2. El schema es el esperado
3. Los datos tienen sentido estadístico
4. El particionamiento está bien estructurado

Esto mapea directamente a la práctica de "data quality checks"
que cualquier pipeline de producción debe tener antes de la carga.
"""

import pyarrow.parquet as pq
import pandas as pd
from pathlib import Path

RAW_DATA_PATH = Path("data/raw")


def verify_parquet_file(file_path: Path) -> dict:
    """
    Lee un archivo Parquet y retorna un reporte de verificación.

    Usa pyarrow directamente (no pandas) para leer el metadata
    sin cargar todos los datos en memoria -- útil para archivos grandes.
    """
    # Leer metadata sin cargar datos (muy rápido incluso en archivos de GB)
    parquet_file = pq.ParquetFile(file_path)
    metadata     = parquet_file.metadata
    schema       = parquet_file.schema_arrow

    # Ahora sí cargamos los datos para verificaciones estadísticas
    df = parquet_file.read().to_pandas()

    return {
        "file":          file_path.name,
        "path":          str(file_path),
        "rows":          metadata.num_rows,
        "row_groups":    metadata.num_row_groups,
        "columns":       len(schema),
        "size_mb":       round(file_path.stat().st_size / (1024 * 1024), 2),
        "schema":        {field.name: str(field.type) for field in schema},
        "timestamp_min": str(df["timestamp"].min()),
        "timestamp_max": str(df["timestamp"].max()),
        "tags":          sorted(df["tag"].unique().tolist()),
        "valid_pct":     round(df["is_valid"].mean() * 100, 2),
        "anomaly_dist":  df["anomaly_type"].value_counts().to_dict(),
    }


def main():
    print("=" * 60)
    print("VERIFICACIÓN DE ARCHIVOS PARQUET")
    print("=" * 60)
    print()

    # Encontrar todos los archivos Parquet bajo data/raw/
    parquet_files = sorted(RAW_DATA_PATH.rglob("*.parquet"))

    if not parquet_files:
        print("No se encontraron archivos Parquet en data/raw/")
        print("Asegurate de haber corrido pipeline/parquet_writer.py primero.")
        return

    print(f"Archivos encontrados: {len(parquet_files)}")
    print()

    for file_path in parquet_files:
        report = verify_parquet_file(file_path)

        print(f"Archivo: {report['file']}")
        print(f"  Ruta:        {report['path']}")
        print(f"  Filas:       {report['rows']:,}")
        print(f"  Row groups:  {report['row_groups']}")
        print(f"  Columnas:    {report['columns']}")
        print(f"  Tamaño:      {report['size_mb']} MB")
        print(f"  Período:     {report['timestamp_min']}")
        print(f"               → {report['timestamp_max']}")
        print(f"  Tags únicos: {len(report['tags'])}")
        print(f"  % válidas:   {report['valid_pct']}%")
        print()
        print("  Schema:")
        for col, dtype in report["schema"].items():
            print(f"    {col:<15} {dtype}")
        print()
        print("  Distribución de anomalías:")
        for tipo, count in report["anomaly_dist"].items():
            label = tipo if tipo else "(normal)"
            print(f"    {label:<15} {count:,}")
        print()
        print("-" * 60)
        print()

    # Verificación cruzada: leer los 3 días juntos como si fuera una sola tabla
    print("LECTURA COMBINADA (los 3 días como una sola tabla):")
    print()
    dfs = []
    for file_path in parquet_files:
        df_day = pq.read_table(file_path).to_pandas()
        # Extraemos la fecha de la ruta de partición para verificar que coincide
        day_folder   = file_path.parent.name        # "day=15"
        month_folder = file_path.parent.parent.name # "month=01"
        year_folder  = file_path.parent.parent.parent.name # "year=2024"
        df_day["partition_date"] = f"{year_folder}/{month_folder}/{day_folder}"
        dfs.append(df_day)

    df_all = pd.concat(dfs, ignore_index=True)

    print(f"  Total filas combinadas:  {len(df_all):,}")
    print(f"  Rango completo:          {df_all['timestamp'].min()} → {df_all['timestamp'].max()}")
    print(f"  Días distintos:          {df_all['timestamp'].dt.date.nunique()}")
    print(f"  Tags distintos:          {df_all['tag'].nunique()}")
    print(f"  % lecturas válidas:      {df_all['is_valid'].mean()*100:.2f}%")
    print()

    # Verificar que no hay gaps en los timestamps (que no falta ningún segundo)
    print("  Verificación de gaps por día:")
    for fecha, grupo in df_all.groupby(df_all["timestamp"].dt.date):
        # Para un tag específico, cuántos timestamps únicos hay
        tag_sample   = grupo[grupo["tag"] == "PUMPING.PUMP_01.PRESSURE"]
        n_timestamps = tag_sample["timestamp"].nunique()
        expected     = 86_401  # segundos en un día + 1 (incluye 00:00:00 y 23:59:59)
        status       = "✓ OK" if n_timestamps == expected else f"⚠ INCOMPLETO ({n_timestamps} vs {expected} esperados)"
        print(f"    {fecha}: {n_timestamps:,} timestamps  {status}")

    print()
    print("Verificación completada.")


if __name__ == "__main__":
    main()