"""
Tests para parquet_writer.py

Usamos el fixture tmp_path de pytest -- una carpeta temporal que pytest
crea automáticamente para cada test y borra al terminar. Esto evita
que los tests escriban en la carpeta real data/raw/ del proyecto.
"""

from datetime import date, datetime
import pyarrow.parquet as pq

from pipeline.parquet_writer import (
    get_partition_path,
    dataframe_to_parquet,
    define_parquet_schema,
)
from data_generator.sensor_simulator import generate_sensor_data


def test_get_partition_path_construye_la_ruta_correcta(tmp_path):
    """
    Verifica la convención de Hive partitioning: year=YYYY/month=MM/day=DD

    tmp_path es un fixture que pytest inyecta automáticamente -- un Path
    apuntando a una carpeta temporal única para este test.
    """
    resultado = get_partition_path(tmp_path, date(2024, 3, 7))

    # Usamos .name (el último segmento de la ruta) para no depender de si
    # el sistema operativo usa "/" o "\" como separador.
    assert resultado.name == "day=07"
    assert resultado.parent.name == "month=03"
    assert resultado.parent.parent.name == "year=2024"


def test_mes_y_dia_quedan_con_cero_a_la_izquierda(tmp_path):
    """
    Marzo es mes 3, pero la convención Hive espera 'month=03', no 'month=3'.
    Si mezclás ambos formatos en distintos archivos, BigQuery podría tratarlos
    como particiones DISTINTAS en vez del mismo mes -- un bug silencioso.
    """
    resultado = get_partition_path(tmp_path, date(2024, 3, 7))
    assert "month=03" in str(resultado)
    assert "day=07" in str(resultado)


def test_dataframe_to_parquet_crea_el_archivo(tmp_path):
    """
    Test de integración: generamos una muestra chica de datos reales
    y verificamos que efectivamente se cree un archivo .parquet físico.
    """
    start = datetime(2024, 5, 10, 6, 0, 0)
    end   = datetime(2024, 5, 10, 6, 0, 10)
    df = generate_sensor_data(start_time=start, end_time=end, seed=1)

    output_path = dataframe_to_parquet(
        df,
        target_date=date(2024, 5, 10),
        base_path=tmp_path,
    )

    assert output_path.exists()
    assert output_path.name == "sensors_20240510.parquet"


def test_datos_leidos_de_vuelta_coinciden_con_los_originales(tmp_path):
    """
    Verifica el ciclo completo escribir -> leer: no alcanza con que el
    archivo "exista", tiene que contener exactamente los datos que le dimos.
    """
    start = datetime(2024, 5, 10, 6, 0, 0)
    end   = datetime(2024, 5, 10, 6, 0, 5)
    df_original = generate_sensor_data(start_time=start, end_time=end, seed=1)

    output_path = dataframe_to_parquet(
        df_original,
        target_date=date(2024, 5, 10),
        base_path=tmp_path,
    )

    df_leido = pq.read_table(output_path).to_pandas()

    assert len(df_leido) == len(df_original)
    assert set(df_leido["tag"].unique()) == set(df_original["tag"].unique())
    assert df_leido["value"].sum() == df_original["value"].sum()


def test_schema_tiene_los_tipos_correctos():
    """
    Verifica que el schema explícito sea el esperado -- si alguien cambia
    define_parquet_schema() sin querer, este test lo detecta inmediatamente
    en vez de que el error aparezca recién cuando BigQuery rechace la carga.
    """
    schema = define_parquet_schema()
    nombres_columnas = [field.name for field in schema]

    assert nombres_columnas == ["timestamp", "tag", "value", "unit", "anomaly_type", "is_valid"]

    # Verificamos algunos tipos específicos críticos para BigQuery
    tipos_por_nombre = {field.name: str(field.type) for field in schema}
    assert "bool" in tipos_por_nombre["is_valid"]
    assert "double" in tipos_por_nombre["value"]


def test_particiones_distintas_no_se_pisan_entre_si(tmp_path):
    """
    Verifica que generar datos para DOS fechas distintas produce DOS
    archivos en DOS carpetas de partición distintas, sin que uno
    sobreescriba al otro.
    """
    start1 = datetime(2024, 6, 1, 0, 0, 0)
    end1   = datetime(2024, 6, 1, 0, 0, 5)
    df1 = generate_sensor_data(start_time=start1, end_time=end1, seed=1)

    start2 = datetime(2024, 6, 2, 0, 0, 0)
    end2   = datetime(2024, 6, 2, 0, 0, 5)
    df2 = generate_sensor_data(start_time=start2, end_time=end2, seed=2)

    path1 = dataframe_to_parquet(df1, target_date=date(2024, 6, 1), base_path=tmp_path)
    path2 = dataframe_to_parquet(df2, target_date=date(2024, 6, 2), base_path=tmp_path)

    # Deben ser archivos distintos, en carpetas distintas
    assert path1 != path2
    assert path1.exists()
    assert path2.exists()
    assert "day=01" in str(path1)
    assert "day=02" in str(path2)