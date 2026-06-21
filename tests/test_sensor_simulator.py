"""
Tests para sensor_simulator.py

Estos tests verifican el comportamiento ESTADÍSTICO del generador,
no solo que "no explote". Usamos seed fija para que los resultados
sean reproducibles -- el mismo seed siempre genera los mismos datos.
"""

import pytest
from datetime import datetime
from data_generator.sensor_simulator import generate_sensor_data
from data_generator.plant_config import get_all_tags, get_tag_config


# Fixture: una función especial de pytest que prepara datos reutilizables
# para varios tests, evitando repetir la misma generación una y otra vez.
@pytest.fixture
def sample_data():
    """
    Genera una muestra pequeña (2 minutos) una sola vez, y pytest la
    reutiliza en cada test que la pida como parámetro. Esto hace que
    los tests corran más rápido (no regeneramos datos en cada test)
    y que todos los tests usen exactamente la misma muestra.
    """
    start = datetime(2024, 1, 15, 6, 0, 0)
    end   = datetime(2024, 1, 15, 6, 2, 0)  # 2 minutos = 120 segundos
    return generate_sensor_data(start_time=start, end_time=end, frequency_seconds=1, seed=42)


def test_genera_la_cantidad_correcta_de_filas(sample_data):
    """
    2 minutos = 121 segundos (incluye el segundo 0 y el segundo 120)
    × 12 tags = 1,452 filas esperadas.
    """
    n_tags = len(get_all_tags())
    filas_esperadas = 121 * n_tags
    assert len(sample_data) == filas_esperadas


def test_todos_los_tags_aparecen_en_los_datos(sample_data):
    """
    Cada tag definido en plant_config.py debe aparecer al menos una vez
    en los datos generados -- si faltara alguno, significaría que el loop
    de generación se saltó un tag silenciosamente.
    """
    tags_en_datos   = set(sample_data["tag"].unique())
    tags_esperados  = set(get_all_tags())
    assert tags_en_datos == tags_esperados


def test_columnas_son_las_esperadas(sample_data):
    """El DataFrame debe tener exactamente estas 6 columnas, ni más ni menos."""
    columnas_esperadas = {"timestamp", "tag", "value", "unit", "anomaly_type", "is_valid"}
    assert set(sample_data.columns) == columnas_esperadas


def test_mismo_seed_genera_datos_identicos():
    """
    Verificación clave de reproducibilidad: correr el generador dos veces
    con el mismo seed debe producir EXACTAMENTE los mismos valores.
    Esto es lo que nos permite testear código con aleatoriedad de forma confiable.
    """
    start = datetime(2024, 1, 15, 6, 0, 0)
    end   = datetime(2024, 1, 15, 6, 0, 30)

    df1 = generate_sensor_data(start_time=start, end_time=end, seed=99)
    df2 = generate_sensor_data(start_time=start, end_time=end, seed=99)

    # .equals() compara dos DataFrames celda por celda
    assert df1.equals(df2)


def test_distinto_seed_genera_datos_distintos():
    """
    Contraprueba del test anterior: si cambiamos el seed, los valores
    (específicamente dónde caen las anomalías y el ruido) deben diferir.
    Esto confirma que el seed realmente está siendo usado, y no ignorado
    por accidente en algún punto del código.
    """
    start = datetime(2024, 1, 15, 6, 0, 0)
    end   = datetime(2024, 1, 15, 6, 0, 30)

    df1 = generate_sensor_data(start_time=start, end_time=end, seed=1)
    df2 = generate_sensor_data(start_time=start, end_time=end, seed=2)

    assert not df1.equals(df2)


def test_lecturas_validas_estan_dentro_del_rango_fisico(sample_data):
    """
    Test de coherencia física: para CADA tag, todas las lecturas marcadas
    como is_valid=True deben caer dentro de [physical_min, physical_max].

    Este es exactamente el bug que encontramos a mano hace un rato
    (temperaturas de -107°C). Ahora queda automatizado: si alguien rompe
    esto en el futuro -- sin querer, editando el simulador --, este test
    lo va a detectar inmediatamente en vez de que lo notemos por casualidad
    mirando estadísticas a ojo.
    """
    for tag_name in get_all_tags():
        config = get_tag_config(tag_name)
        datos_del_tag = sample_data[
            (sample_data["tag"] == tag_name) & (sample_data["is_valid"] == True)
        ]

        if len(datos_del_tag) == 0:
            continue  # puede pasar que en una muestra chica no haya lecturas válidas de ese tag

        assert datos_del_tag["value"].min() >= config["physical_min"], (
            f"Tag '{tag_name}' tiene una lectura válida por debajo de physical_min"
        )
        assert datos_del_tag["value"].max() <= config["physical_max"], (
            f"Tag '{tag_name}' tiene una lectura válida por encima de physical_max"
        )


def test_porcentaje_de_anomalias_es_razonable():
    """
    Test estadístico con margen de tolerancia: configuramos ANOMALY_PROBABILITY=0.02
    (2%), así que en una muestra GRANDE esperamos que aproximadamente el 2% de las
    filas tengan alguna anomalía -- pero no exactamente 2.000%, porque es un proceso
    aleatorio. Usamos un rango tolerante (entre 1% y 15%) en vez de un número exacto,
    porque los "stuck" pueden inflar el conteo (cada evento dura varios segundos).

    Esto NO es una prueba de "el código no tiene bugs" -- es una prueba de
    "el comportamiento estadístico general sigue siendo razonable". Si este
    test fallara (ej. devolviera 80% de anomalías), sería una señal fuerte
    de que algo se rompió en la lógica de inyección.
    """
    start = datetime(2024, 1, 15, 0, 0, 0)
    end   = datetime(2024, 1, 15, 1, 0, 0)  # 1 hora completa, muestra más grande

    df = generate_sensor_data(start_time=start, end_time=end, frequency_seconds=1, seed=42)

    pct_con_anomalia = (df["anomaly_type"] != "").mean() * 100

    assert 1.0 <= pct_con_anomalia <= 15.0, (
        f"Porcentaje de anomalías ({pct_con_anomalia:.2f}%) fuera del rango esperado [1%, 15%]"
    )


def test_no_hay_valores_nulos(sample_data):
    """
    Ninguna columna debería tener valores nulos (NaN/None) -- un dato
    faltante en un pipeline real causaría errores río abajo en BigQuery
    o en modelos de ML que consuman estos datos.
    """
    assert sample_data.isnull().sum().sum() == 0