"""
Definición de la planta minera simulada.

Este archivo es METADATA pura: describe qué sensores (tags) existen,
en qué área de la planta, y cuál es su rango normal de operación.
No genera ningún dato todavía -- eso lo hace otro archivo que construiremos después.

Convención de nombres de tag (estándar en la industria):
    ÁREA.EQUIPO.VARIABLE

Ejemplo: CRUSHING.CRUSHER_01.VIBRATION

Diferencia entre rangos:
    normal_min / normal_max  -> donde opera el equipo en condiciones normales
    physical_min / physical_max -> límites absolutos que la física no puede superar.
                                   Cualquier lectura fuera de este rango es inválida.
"""

PLANT_TAGS = {
    # ÁREA: CHANCADO (crushing)
    "CRUSHING.CRUSHER_01.VIBRATION": {
        "unit": "mm/s",
        "normal_min": 2.0,
        "normal_max": 6.0,
        "noise_std": 0.3,
        "physical_min": 0.0,
        "physical_max": 20.0,
    },
    "CRUSHING.CRUSHER_01.MOTOR_TEMP": {
        "unit": "celsius",
        "normal_min": 60.0,
        "normal_max": 85.0,
        "noise_std": 1.5,
        "physical_min": 0.0,
        "physical_max": 150.0,
    },
    "CRUSHING.CRUSHER_02.VIBRATION": {
        "unit": "mm/s",
        "normal_min": 2.0,
        "normal_max": 6.0,
        "noise_std": 0.3,
        "physical_min": 0.0,
        "physical_max": 20.0,
    },
    "CRUSHING.CRUSHER_02.MOTOR_TEMP": {
        "unit": "celsius",
        "normal_min": 60.0,
        "normal_max": 85.0,
        "noise_std": 1.5,
        "physical_min": 0.0,
        "physical_max": 150.0,
    },

    # ÁREA: MOLIENDA (grinding)
    "GRINDING.MILL_01.POWER_DRAW": {
        "unit": "kW",
        "normal_min": 3000.0,
        "normal_max": 4200.0,
        "noise_std": 50.0,
        "physical_min": 0.0,
        "physical_max": 6000.0,
    },
    "GRINDING.MILL_01.BEARING_TEMP": {
        "unit": "celsius",
        "normal_min": 45.0,
        "normal_max": 70.0,
        "noise_std": 1.0,
        "physical_min": 0.0,
        "physical_max": 120.0,
    },

    # ÁREA: TRANSPORTE (conveyor belts)
    "CONVEYOR.BELT_01.TONNAGE": {
        "unit": "tons_per_hour",
        "normal_min": 800.0,
        "normal_max": 1200.0,
        "noise_std": 25.0,
        "physical_min": 0.0,
        "physical_max": 2000.0,
    },
    "CONVEYOR.BELT_01.SPEED": {
        "unit": "m_per_s",
        "normal_min": 2.5,
        "normal_max": 3.5,
        "noise_std": 0.05,
        "physical_min": 0.0,
        "physical_max": 6.0,
    },
    "CONVEYOR.BELT_02.TONNAGE": {
        "unit": "tons_per_hour",
        "normal_min": 600.0,
        "normal_max": 950.0,
        "noise_std": 20.0,
        "physical_min": 0.0,
        "physical_max": 1800.0,
    },

    # ÁREA: BOMBEO (pumping)
    "PUMPING.PUMP_01.PRESSURE": {
        "unit": "psi",
        "normal_min": 45.0,
        "normal_max": 55.0,
        "noise_std": 0.8,
        "physical_min": 0.0,
        "physical_max": 120.0,
    },
    "PUMPING.PUMP_01.FLOW_RATE": {
        "unit": "liters_per_min",
        "normal_min": 1500.0,
        "normal_max": 1800.0,
        "noise_std": 15.0,
        "physical_min": 0.0,
        "physical_max": 3000.0,
    },
    "PUMPING.PUMP_02.PRESSURE": {
        "unit": "psi",
        "normal_min": 40.0,
        "normal_max": 50.0,
        "noise_std": 0.8,
        "physical_min": 0.0,
        "physical_max": 120.0,
    },
}


def get_all_tags() -> list[str]:
    """Devuelve la lista de todos los nombres de tag definidos en la planta."""
    return list(PLANT_TAGS.keys())


def get_tag_config(tag_name: str) -> dict:
    """Devuelve la configuración completa de un tag específico."""
    return PLANT_TAGS[tag_name]


if __name__ == "__main__":
    print(f"Total de tags definidos en la planta: {len(get_all_tags())}")
    print()
    for tag in get_all_tags():
        config = get_tag_config(tag)
        print(f"  {tag}")
        print(f"    -> unidad: {config['unit']}")
        print(f"       rango normal:   [{config['normal_min']}, {config['normal_max']}]")
        print(f"       límites físicos: [{config['physical_min']}, {config['physical_max']}]")