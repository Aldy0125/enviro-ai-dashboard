"""Clean environmental sensor data and derive dashboard categories."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent
RAW_DATA_PATH = DATA_DIR / "raw_data.csv"
CLEAN_DATA_PATH = DATA_DIR / "clean_data.csv"

REQUIRED_COLUMNS = {
    "timestamp", "temperature", "humidity", "pm25", "co2", "light", "noise", "status"
}
NUMERIC_COLUMNS = ("temperature", "humidity", "pm25", "co2", "light", "noise")


def air_quality_category(pm25: float) -> str:
    if pm25 <= 35:
        return "Good"
    if pm25 <= 75:
        return "Moderate"
    return "Poor"


def environment_condition(row: pd.Series) -> str:
    if row["pm25"] > 100 or row["co2"] > 1000 or row["temperature"] > 38 or row["noise"] > 80:
        return "Unsafe"
    if row["pm25"] > 50 or row["co2"] > 800 or row["temperature"] > 33 or row["noise"] > 65:
        return "Warning"
    return "Normal"


def preprocess_dataframe(raw_dataframe: pd.DataFrame) -> pd.DataFrame:
    """Validate, clean, and enrich a raw environmental sensor dataframe."""
    if not isinstance(raw_dataframe, pd.DataFrame):
        raise TypeError("raw_dataframe must be a pandas DataFrame")

    missing_columns = REQUIRED_COLUMNS.difference(raw_dataframe.columns)
    if missing_columns:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing_columns))}")

    dataframe = raw_dataframe.copy()
    dataframe["timestamp"] = pd.to_datetime(dataframe["timestamp"], errors="coerce")
    if dataframe["timestamp"].isna().any():
        raise ValueError("timestamp contains missing or invalid values")

    for column in NUMERIC_COLUMNS:
        dataframe[column] = pd.to_numeric(dataframe[column], errors="coerce")
        if dataframe[column].isna().all():
            raise ValueError(f"{column} contains no usable numeric values")
        if np.isinf(dataframe[column]).any():
            raise ValueError(f"{column} contains infinite values")
        dataframe[column] = dataframe[column].fillna(dataframe[column].mean())
        if not np.isfinite(dataframe[column]).all():
            raise ValueError(f"{column} imputation produced non-finite values")

    if not dataframe["status"].isin(["Good", "Moderate", "Poor"]).all():
        raise ValueError("unsupported sensor status")

    dataframe = dataframe.drop_duplicates().reset_index(drop=True)
    if dataframe.empty:
        raise ValueError("dataset contains no records after duplicate removal")

    # Derive categories from the same two-decimal measurements saved in CSV.
    # Otherwise values close to a threshold may have a contradictory label.
    for column in NUMERIC_COLUMNS:
        dataframe[column] = dataframe[column].round(2)

    dataframe["date"] = dataframe["timestamp"].dt.date
    dataframe["hour"] = dataframe["timestamp"].dt.hour
    dataframe["air_quality"] = dataframe["pm25"].apply(air_quality_category)
    dataframe["environment_condition"] = dataframe.apply(environment_condition, axis=1)

    return dataframe


def main() -> int:
    raw_dataframe = pd.read_csv(RAW_DATA_PATH)
    clean_dataframe = preprocess_dataframe(raw_dataframe)
    clean_dataframe.to_csv(CLEAN_DATA_PATH, index=False)

    print("Preprocessing completed successfully.")
    print(f"Clean dataset created: {CLEAN_DATA_PATH}")
    print(clean_dataframe.head())
    print(f"Total rows: {len(clean_dataframe)}")
    print("\nMissing values:")
    print(clean_dataframe.isnull().sum())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
