"""
Generador de lecturas de sensores simuladas.

Toma la metadata definida en plant_config.py y genera un DataFrame de pandas
con lecturas realistas: valor base oscilante + ruido gaussiano + anomalías
inyectadas aleatoriamente.

Cambio respecto a la versión anterior:
    - Las anomalías ahora respetan los límites físicos del tag
    - Se agrega columna "is_valid" para marcar lecturas físicamente imposibles
    - Los spikes ahora son valores dentro del rango físico pero fuera del normal
"""

import numpy as np
import pandas as pd
from datetime import datetime

from .plant_config import PLANT_TAGS, get_all_tags

ANOMALY_PROBABILITY = 0.02
ANOMALY_TYPES = ["spike", "stuck", "out_of_range"]


def _generate_base_value(
    tag_config: dict,
    timestamps: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    """Genera el valor base oscilante para un tag a lo largo del tiempo."""
    normal_min = tag_config["normal_min"]
    normal_max = tag_config["normal_max"]
    midpoint = (normal_max + normal_min) / 2
    amplitude = (normal_max - normal_min) / 2
    period_seconds = rng.uniform(3600, 28800)
    phase = rng.uniform(0, 2 * np.pi)
    base_values = midpoint + amplitude * 0.6 * np.sin(
        2 * np.pi * timestamps / period_seconds + phase
    )
    return base_values


def _add_noise(
    base_values: np.ndarray,
    noise_std: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Agrega ruido gaussiano a los valores base."""
    noise = rng.normal(loc=0.0, scale=noise_std, size=len(base_values))
    return base_values + noise


def _inject_anomalies(
    values: np.ndarray,
    tag_config: dict,
    rng: np.random.Generator,
) -> tuple[np.ndarray, list[str]]:
    """
    Inyecta anomalías respetando los límites físicos del tag.

    Cambios clave respecto a la versión anterior:
    - spike: valor entre physical_max*1.1 y physical_max*2.0
      (fuera del rango físico pero no absurdo como 8x el máximo)
    - out_of_range: valor entre physical_min*2 negativo y physical_min*0.5 negativo
      (claramente inválido pero dentro de lo que podría reportar un sensor roto)
    - stuck: sin cambios, sigue siendo el valor congelado
    """
    physical_min = tag_config["physical_min"]
    physical_max = tag_config["physical_max"]

    anomaly_flags = [""] * len(values)
    values = values.copy()

    anomaly_mask = rng.random(len(values)) < ANOMALY_PROBABILITY
    anomaly_indices = np.where(anomaly_mask)[0]

    i = 0
    while i < len(anomaly_indices):
        idx = anomaly_indices[i]
        anomaly_type = rng.choice(ANOMALY_TYPES)

        if anomaly_type == "spike":
            # Spike: entre 1.1x y 2x el límite físico máximo
            values[idx] = rng.uniform(physical_max * 1.1, physical_max * 2.0)
            anomaly_flags[idx] = "spike"
            i += 1

        elif anomaly_type == "stuck":
            stuck_duration = int(rng.uniform(5, 30))
            stuck_value = values[idx]
            end_idx = min(idx + stuck_duration, len(values))
            values[idx:end_idx] = stuck_value
            for j in range(idx, end_idx):
                anomaly_flags[j] = "stuck"
            i += 1

        elif anomaly_type == "out_of_range":
            # Out of range: negativo, entre -1.0x y -0.1x el mínimo físico
            # (para tags con physical_min=0, esto genera valores negativos)
            values[idx] = rng.uniform(-(physical_max * 0.5), -(physical_max * 0.05))
            anomaly_flags[idx] = "out_of_range"
            i += 1

    return values, anomaly_flags


def generate_sensor_data(
    start_time: datetime,
    end_time: datetime,
    frequency_seconds: int = 1,
    seed: int = 42,
) -> pd.DataFrame:
    """
    Función principal. Genera lecturas de todos los tags para un rango de tiempo.

    Agrega columna "is_valid": True si el valor está dentro de los límites físicos,
    False si es una lectura físicamente imposible (spike o out_of_range extremos).
    Los "stuck" pueden ser válidos o inválidos dependiendo del valor congelado.
    """
    rng = np.random.default_rng(seed)

    timestamps_dt = pd.date_range(
        start=start_time, end=end_time, freq=f"{frequency_seconds}s"
    )
    timestamps_numeric = np.array([ts.timestamp() for ts in timestamps_dt])

    all_records = []

    for tag_name in get_all_tags():
        tag_config = PLANT_TAGS[tag_name]

        base_values   = _generate_base_value(tag_config, timestamps_numeric, rng)
        noisy_values  = _add_noise(base_values, tag_config["noise_std"], rng)
        final_values, anomaly_flags = _inject_anomalies(noisy_values, tag_config, rng)
        final_values  = np.round(final_values, 4)

        physical_min = tag_config["physical_min"]
        physical_max = tag_config["physical_max"]

        for i, ts in enumerate(timestamps_dt):
            value = final_values[i]
            is_valid = bool(physical_min <= value <= physical_max)
            all_records.append({
                "timestamp":    ts,
                "tag":          tag_name,
                "value":        value,
                "unit":         tag_config["unit"],
                "anomaly_type": anomaly_flags[i],
                "is_valid":     is_valid,
            })

    df = pd.DataFrame(all_records)
    df = df.sort_values(["timestamp", "tag"]).reset_index(drop=True)
    return df


if __name__ == "__main__":
    print("Generando muestra de datos (5 minutos de simulación)...")
    print()

    start = datetime(2024, 1, 15, 6, 0, 0)
    end   = datetime(2024, 1, 15, 6, 5, 0)

    df = generate_sensor_data(start_time=start, end_time=end, frequency_seconds=1, seed=42)

    print(f"Total de filas generadas:  {len(df):,}")
    print(f"Lecturas válidas:           {df['is_valid'].sum():,}  ({df['is_valid'].mean()*100:.1f}%)")
    print(f"Lecturas inválidas:         {(~df['is_valid']).sum():,}  ({(~df['is_valid']).mean()*100:.1f}%)")
    print()
    print("Distribución de anomalías:")
    print(df['anomaly_type'].value_counts().to_string())
    print()
    print("Estadísticas por tag (solo lecturas válidas):")
    valid_df = df[df['is_valid']]
    print(valid_df.groupby("tag")["value"].agg(["mean", "min", "max"]).round(2).to_string())