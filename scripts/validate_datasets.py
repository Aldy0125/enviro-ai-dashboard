#!/usr/bin/env python3
"""Validate consistency and quality across raw, clean, and anomaly datasets."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[1]
RAW_PATH = ROOT_DIR / "dataset" / "raw_data.csv"
CLEAN_PATH = ROOT_DIR / "dataset" / "clean_data.csv"
ANOMALY_PATH = ROOT_DIR / "ai_model" / "anomaly_result.csv"

NUMERIC_COLUMNS = ("temperature", "humidity", "pm25", "co2", "light", "noise")
RAW_COLUMNS = {"timestamp", *NUMERIC_COLUMNS, "status"}
CLEAN_COLUMNS = RAW_COLUMNS | {"date", "hour", "air_quality", "environment_condition"}
ANOMALY_COLUMNS = CLEAN_COLUMNS | {"anomaly_score", "anomaly_label"}


def validate_dataframes(
    raw: pd.DataFrame,
    clean: pd.DataFrame,
    anomaly: pd.DataFrame,
) -> list[str]:
    errors: list[str] = []
    datasets = (
        ("raw", raw, RAW_COLUMNS),
        ("clean", clean, CLEAN_COLUMNS),
        ("anomaly", anomaly, ANOMALY_COLUMNS),
    )

    for name, dataframe, required in datasets:
        missing = required.difference(dataframe.columns)
        if missing:
            errors.append(f"{name}: missing columns: {', '.join(sorted(missing))}")
        if dataframe.empty:
            errors.append(f"{name}: dataset must contain at least one row")

    if errors:
        return errors

    for name, dataframe in (("raw", raw), ("clean", clean), ("anomaly", anomaly)):
        timestamps = pd.to_datetime(dataframe["timestamp"], errors="coerce")
        if timestamps.isna().any():
            errors.append(f"{name}: timestamp contains missing or invalid values")

        for column in NUMERIC_COLUMNS:
            values = pd.to_numeric(dataframe[column], errors="coerce")
            if values.isna().any() or not np.isfinite(values.to_numpy(dtype=float)).all():
                errors.append(f"{name}: {column} must contain finite numeric values")

        humidity = pd.to_numeric(dataframe["humidity"], errors="coerce")
        if not humidity.between(0, 100).all():
            errors.append(f"{name}: humidity outside 0-100 percent")
        for column in ("pm25", "co2", "light"):
            if pd.to_numeric(dataframe[column], errors="coerce").lt(0).any():
                errors.append(f"{name}: negative {column}")

        if name != "raw" and timestamps.duplicated().any():
            errors.append(f"{name}: duplicate sample timestamp")
        if not timestamps.isna().any() and not timestamps.is_monotonic_increasing:
            errors.append(f"{name}: timestamps must be chronological")

    if len(clean) > len(raw):
        errors.append("clean: row count cannot exceed raw dataset row count")
    if len(anomaly) != len(clean):
        errors.append("anomaly: row count must match clean dataset row count")

    if len(clean) == len(raw):
        raw_timestamps = pd.to_datetime(raw["timestamp"], errors="coerce").reset_index(drop=True)
        clean_timestamps = pd.to_datetime(clean["timestamp"], errors="coerce").reset_index(drop=True)
        if not raw_timestamps.equals(clean_timestamps):
            errors.append("clean: timestamps must preserve the raw record order when row counts match")

    if len(clean) < len(raw):
        unique = raw.drop_duplicates(subset=sorted(RAW_COLUMNS))
        original = pd.to_datetime(unique["timestamp"], errors="coerce").reset_index(drop=True)
        filtered = pd.to_datetime(clean["timestamp"], errors="coerce").reset_index(drop=True)
        if not original.equals(filtered):
            errors.append("clean: only duplicate raw records may be removed")

    clean_timestamps = pd.to_datetime(clean["timestamp"], errors="coerce")
    if not clean_timestamps.isna().any():
        clean_dates = pd.to_datetime(clean["date"], errors="coerce")
        if clean_dates.isna().any() or not clean_dates.dt.date.reset_index(drop=True).equals(
            clean_timestamps.dt.date.reset_index(drop=True)
        ):
            errors.append("clean: date values must match timestamp calendar dates")

        clean_hours = pd.to_numeric(clean["hour"], errors="coerce")
        if clean_hours.isna().any() or not clean_hours.eq(clean_timestamps.dt.hour).all():
            errors.append("clean: hour values must match timestamp hours")

    if len(clean) == len(anomaly):
        for column in sorted(CLEAN_COLUMNS - {"timestamp"}):
            actual = anomaly[column].reset_index(drop=True)
            expected = clean[column].reset_index(drop=True)
            if not actual.equals(expected):
                errors.append(f"anomaly: {column} differs from clean input")

    allowed_status = {"Good", "Moderate", "Poor"}
    if raw["status"].isna().any() or not set(raw["status"].dropna().unique()).issubset(allowed_status):
        errors.append("raw: status contains an unsupported category")

    if clean["air_quality"].isna().any() or not set(clean["air_quality"].dropna().unique()).issubset({"Good", "Moderate", "Poor"}):
        errors.append("clean: air_quality contains an unsupported category")
    if clean["environment_condition"].isna().any() or not set(clean["environment_condition"].dropna().unique()).issubset({"Normal", "Warning", "Unsafe"}):
        errors.append("clean: environment_condition contains an unsupported category")

    original = raw.drop_duplicates(subset=sorted(RAW_COLUMNS)).reset_index(drop=True)
    if len(clean) == len(original):
        for column in NUMERIC_COLUMNS:
            expected = pd.to_numeric(original[column], errors="coerce").round(2)
            actual = pd.to_numeric(clean[column], errors="coerce").reset_index(drop=True)
            if not actual.eq(expected).all():
                errors.append(f"clean: {column} differs from rounded raw records")
        if not original["status"].equals(clean["status"].reset_index(drop=True)):
            errors.append("clean: status changed during preprocessing")

    allowed_labels = {"Normal", "Anomaly"}
    if anomaly["anomaly_label"].isna().any() or not set(anomaly["anomaly_label"].dropna().unique()).issubset(allowed_labels):
        errors.append("anomaly: anomaly_label contains an unsupported category")

    if "decision_margin" in anomaly:
        margin = pd.to_numeric(anomaly["decision_margin"], errors="coerce")
        if not np.isfinite(margin).all() or not margin.lt(0).eq(anomaly["anomaly_label"].eq("Anomaly")).all():
            errors.append("anomaly: invalid or inconsistent decision margin")

    scores = pd.to_numeric(anomaly["anomaly_score"], errors="coerce")
    if scores.isna().any() or not set(scores.unique()).issubset({-1, 1}):
        errors.append("anomaly: anomaly_score must contain only -1 or 1")
    else:
        expected_labels = scores.map({1: "Normal", -1: "Anomaly"}).reset_index(drop=True)
        actual_labels = anomaly["anomaly_label"].reset_index(drop=True)
        if not expected_labels.equals(actual_labels):
            errors.append("anomaly: anomaly_score and anomaly_label are inconsistent")

    if len(anomaly) == len(clean):
        clean_timestamps = pd.to_datetime(clean["timestamp"], errors="coerce").reset_index(drop=True)
        anomaly_timestamps = pd.to_datetime(anomaly["timestamp"], errors="coerce").reset_index(drop=True)
        if not clean_timestamps.equals(anomaly_timestamps):
            errors.append("anomaly: timestamps must match the clean dataset in the same order")

    return errors


def validate_files(raw_path: Path = RAW_PATH, clean_path: Path = CLEAN_PATH, anomaly_path: Path = ANOMALY_PATH) -> list[str]:
    try:
        raw = pd.read_csv(raw_path)
        clean = pd.read_csv(clean_path)
        anomaly = pd.read_csv(anomaly_path)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeError) as exc:
        return [f"unable to read dataset files: {exc}"]
    return validate_dataframes(raw, clean, anomaly)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW_PATH)
    parser.add_argument("--clean", type=Path, default=CLEAN_PATH)
    parser.add_argument("--anomaly", type=Path, default=ANOMALY_PATH)
    args = parser.parse_args()

    errors = validate_files(args.raw, args.clean, args.anomaly)
    if errors:
        print("Dataset validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print("Dataset validation passed.")
    print(f"Raw rows: {len(pd.read_csv(args.raw))}")
    print(f"Clean rows: {len(pd.read_csv(args.clean))}")
    print(f"Anomaly result rows: {len(pd.read_csv(args.anomaly))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
