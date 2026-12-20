"""Train an Isolation Forest model for environmental anomaly detection."""
from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

ROOT_DIR = Path(__file__).resolve().parents[1]
CLEAN_DATA_PATH = ROOT_DIR / "dataset" / "clean_data.csv"
OUTPUT_DATA_PATH = ROOT_DIR / "ai_model" / "anomaly_result.csv"
MODEL_PATH = ROOT_DIR / "ai_model" / "isolation_forest_model.pkl"

FEATURE_COLUMNS = ("temperature", "humidity", "pm25", "co2", "light", "noise")


def train_anomaly_model(
    dataframe: pd.DataFrame,
    contamination: float = 0.05,
    random_state: int = 42,
    n_estimators: int = 100,
) -> tuple[pd.DataFrame, IsolationForest]:
    """Fit Isolation Forest and return an annotated copy plus the fitted model."""
    if type(contamination) not in (int, float) or not 0 < contamination <= 0.5:
        raise ValueError("contamination must be greater than 0 and at most 0.5")
    if type(n_estimators) is not int or n_estimators < 1:
        raise ValueError("n_estimators must be a positive integer")
    if type(random_state) is not int or not 0 <= random_state < 2**32:
        raise ValueError("random_state must be an integer in [0, 2**32)")
    if not isinstance(dataframe, pd.DataFrame):
        raise TypeError("dataframe must be a pandas DataFrame")

    missing_columns = set(FEATURE_COLUMNS).difference(dataframe.columns)
    if missing_columns:
        raise ValueError(f"Missing model features: {', '.join(sorted(missing_columns))}")
    if len(dataframe) < 2:
        raise ValueError("at least two records are required to train the model")

    features = dataframe.loc[:, list(FEATURE_COLUMNS)].apply(pd.to_numeric, errors="coerce")
    if features.isna().any().any() or not np.isfinite(features.to_numpy()).all():
        raise ValueError("model features must contain only finite numeric values")

    model = IsolationForest(
        n_estimators=n_estimators,
        contamination=contamination,
        random_state=random_state,
    )
    predictions = model.fit_predict(features)

    result = dataframe.copy()
    result["anomaly_score"] = predictions
    result["anomaly_label"] = np.where(predictions == -1, "Anomaly", "Normal")
    result["decision_margin"] = model.decision_function(features)
    return result, model


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contamination", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--estimators", type=int, default=100)
    args = parser.parse_args()

    dataframe = pd.read_csv(CLEAN_DATA_PATH)
    result, model = train_anomaly_model(
        dataframe,
        contamination=args.contamination,
        random_state=args.seed,
        n_estimators=args.estimators,
    )

    OUTPUT_DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUTPUT_DATA_PATH, index=False)
    joblib.dump(model, MODEL_PATH)

    total_anomaly = int((result["anomaly_label"] == "Anomaly").sum())
    total_normal = int((result["anomaly_label"] == "Normal").sum())

    print("Anomaly detection completed successfully.")
    print(f"Result file created: {OUTPUT_DATA_PATH}")
    print(f"Model file created: {MODEL_PATH}")
    print(f"Total data: {len(result)}")
    print(f"Normal data: {total_normal}")
    print(f"Anomaly data: {total_anomaly}")
    print(result[["timestamp", "temperature", "humidity", "pm25", "co2", "noise", "anomaly_label"]].head())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
