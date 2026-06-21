"""
Tests para plant_config.py

Verificamos que la metadata de la planta esté bien formada:
- Todos los tags tienen los campos requeridos
- Los rangos físicos contienen a los rangos normales (no al revés)
- No hay tags duplicados
"""

import pytest
from data_generator.plant_config import PLANT_TAGS, get_all_tags, get_tag_config


def test_hay_al_menos_un_tag_definido():
    """La planta debe tener al menos un tag configurado."""
    tags = get_all_tags()
    assert len(tags) > 0


def test_todos_los_tags_tienen_campos_requeridos():
    """
    Cada tag debe tener exactamente estos 6 campos -- si falta alguno,
    el simulador va a fallar más adelante con un KeyError confuso.
    Mejor detectarlo acá, con un mensaje claro.
    """
    campos_requeridos = {
        "unit", "normal_min", "normal_max",
        "noise_std", "physical_min", "physical_max",
    }

    for tag_name, config in PLANT_TAGS.items():
        campos_presentes = set(config.keys())
        assert campos_requeridos.issubset(campos_presentes), (
            f"El tag '{tag_name}' no tiene todos los campos requeridos. "
            f"Faltan: {campos_requeridos - campos_presentes}"
        )


def test_rango_normal_esta_dentro_del_rango_fisico():
    """
    Regla de negocio crítica: el rango 'normal' de operación SIEMPRE
    debe estar contenido dentro del rango 'físico' posible.
    Si normal_max > physical_max, es una inconsistencia de diseño:
    estaríamos diciendo que el equipo opera normalmente en un valor
    que es físicamente imposible.
    """
    for tag_name, config in PLANT_TAGS.items():
        assert config["physical_min"] <= config["normal_min"], (
            f"Tag '{tag_name}': normal_min ({config['normal_min']}) "
            f"es menor que physical_min ({config['physical_min']})"
        )
        assert config["normal_max"] <= config["physical_max"], (
            f"Tag '{tag_name}': normal_max ({config['normal_max']}) "
            f"es mayor que physical_max ({config['physical_max']})"
        )


def test_normal_min_es_menor_que_normal_max():
    """El mínimo normal nunca puede ser mayor que el máximo normal."""
    for tag_name, config in PLANT_TAGS.items():
        assert config["normal_min"] < config["normal_max"], (
            f"Tag '{tag_name}': normal_min debe ser menor que normal_max"
        )


def test_no_hay_tags_duplicados():
    """
    PLANT_TAGS es un diccionario, así que técnicamente no puede tener
    keys duplicadas (Python lo previene automáticamente). Pero este test
    documenta esa garantía explícitamente como regla de negocio.
    """
    tags = get_all_tags()
    assert len(tags) == len(set(tags))


def test_get_tag_config_lanza_error_para_tag_inexistente():
    """
    Si alguien pide la configuración de un tag que no existe,
    esperamos que falle de forma clara (KeyError), no que devuelva
    algo silenciosamente incorrecto como None.

    pytest.raises() verifica que el código DENTRO del bloque 'with'
    efectivamente lance la excepción esperada.
    """
    with pytest.raises(KeyError):
        get_tag_config("TAG.QUE.NO.EXISTE")