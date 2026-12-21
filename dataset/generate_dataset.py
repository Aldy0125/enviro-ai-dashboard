"""Generate a deterministic synthetic environmental sensor dataset."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_ROWS = 1000
DEFAULT_SEED = 42
DEFAULT_START_TIME = datetime(2026, 1, 1, 0, 0, 0)


def generate_labeled_dataset(
    num_rows: int = DEFAULT_ROWS,
    seed: int = DEFAULT_SEED,
    start_time: datetime = DEFAULT_START_TIME,
    strength: float = 1.0,
) -> tuple[pd.DataFrame, np.ndarray]:
    """Generate reproducible environmental readings and injected anomalies."""
    if type(num_rows) is not int or num_rows <= 0:
        raise ValueError("num_rows must be a positive integer")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed must fit an unsigned 32-bit integer")
    if not isinstance(start_time, datetime) or start_time.tzinfo is not None:
        raise ValueError("expected a timezone-naive start datetime")

    if type(strength) not in (int, float) or not 0 < strength <= 1:
        raise ValueError("strength must be in (0, 1]")

    rng = np.random.RandomState(seed)
    timestamps = [
        start_time + timedelta(minutes=10 * index)
        for index in range(num_rows)
    ]

    temperature = rng.normal(loc=29, scale=2.5, size=num_rows)
    humidity = rng.normal(loc=70, scale=8, size=num_rows)
    pm25 = rng.normal(loc=35, scale=12, size=num_rows)
    co2 = rng.normal(loc=550, scale=100, size=num_rows)
    light = rng.normal(loc=450, scale=150, size=num_rows)
    noise = rng.normal(loc=55, scale=8, size=num_rows)

    anomaly_count = max(1, int(num_rows * 0.05))
    anomaly_indices = rng.choice(num_rows, size=anomaly_count, replace=False)

    temperature[anomaly_indices] += strength * rng.uniform(8, 15, size=anomaly_count)
    humidity[anomaly_indices] += strength * rng.uniform(15, 25, size=anomaly_count)
    pm25[anomaly_indices] += strength * rng.uniform(60, 120, size=anomaly_count)
    co2[anomaly_indices] += strength * rng.uniform(400, 800, size=anomaly_count)
    noise[anomaly_indices] += strength * rng.uniform(15, 30, size=anomaly_count)

    temperature = np.clip(temperature, 20, 45)
    humidity = np.clip(humidity, 35, 100)
    pm25 = np.clip(pm25, 5, 180)
    co2 = np.clip(co2, 350, 1500)
    light = np.clip(light, 50, 1000)
    noise = np.clip(noise, 30, 95)

    poor = (pm25 > 100) | (co2 > 1000) | (temperature > 38) | (noise > 80)
    moderate = (pm25 > 50) | (co2 > 800) | (temperature > 33) | (noise > 65)
    status = np.where(poor, "Poor", np.where(moderate, "Moderate", "Good"))

    frame = pd.DataFrame({
        "timestamp": timestamps,
        "temperature": np.round(temperature, 2),
        "humidity": np.round(humidity, 2),
        "pm25": np.round(pm25, 2),
        "co2": np.round(co2, 2),
        "light": np.round(light, 2),
        "noise": np.round(noise, 2),
        "status": status,
    })
    injected = np.zeros(num_rows, dtype=bool)
    injected[anomaly_indices] = True
    return frame, injected


def generate_dataset(
    num_rows: int = DEFAULT_ROWS,
    seed: int = DEFAULT_SEED,
    start_time: datetime = DEFAULT_START_TIME,
) -> pd.DataFrame:
    """Keep synthetic event labels separate from the public sensor schema."""
    return generate_labeled_dataset(num_rows, seed, start_time)[0]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()

    dataframe = generate_dataset(num_rows=args.rows, seed=args.seed)
    output_path = Path(__file__).resolve().with_name("raw_data.csv")
    dataframe.to_csv(output_path, index=False)

    print(f"Dataset created: {output_path}")
    print(f"Rows: {len(dataframe)}")
    print(dataframe.head())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
