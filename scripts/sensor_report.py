"""Create reproducible offline sensor summaries from a scored CSV."""
import argparse
import csv
from datetime import date
import io
import json
import os
from pathlib import Path
import sys

import pandas as pd

from backend import analytics

DEFAULT = Path(__file__).resolve().parents[1] / "ai_model/anomaly_result.csv"


def load(path=DEFAULT):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 32 * 1024**2:
        raise ValueError("expected a scored CSV up to 32 MiB")
    required = {"timestamp", "anomaly_label", "environment_condition", *analytics.UNITS}
    frame = pd.read_csv(path, usecols=lambda key: key in required, nrows=65537)
    if frame.empty or len(frame) > 65536 or set(frame) != required:
        raise ValueError("expected 1 to 65536 scored samples and all sensor channels")
    return validate(frame)


def validate(frame):
    analytics.times(frame)
    for key in analytics.UNITS:
        frame[key] = analytics.values(frame, key).to_numpy()
    if not frame["anomaly_label"].isin(["Normal", "Anomaly"]).all():
        raise ValueError("unsupported anomaly label")
    if not frame["environment_condition"].isin(["Normal", "Warning", "Unsafe"]).all():
        raise ValueError("unsupported environment condition")
    frame["timestamp"] = analytics.times(frame).dt.strftime("%Y-%m-%d %H:%M:%S").to_numpy()
    if not frame["humidity"].between(0, 100).all() or frame["temperature"].lt(-273.15).any():
        raise ValueError("invalid humidity or temperature")
    if frame[["pm25", "co2", "light"]].lt(0).any().any():
        raise ValueError("negative concentration or light")
    return frame
