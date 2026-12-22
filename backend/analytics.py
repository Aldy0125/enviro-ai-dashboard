"""Descriptive summaries for a chronological selection of observed readings."""
import math

import numpy as np
import pandas as pd

UNITS = {"temperature": "°C", "humidity": "%", "pm25": "µg/m³",
         "co2": "ppm", "light": "lux", "noise": "dB"}


def values(frame, channel):
    if channel not in UNITS or channel not in frame:
        raise ValueError("unsupported channel")
    result = pd.to_numeric(frame[channel], errors="raise").astype(float)
    if not np.isfinite(result).all():
        raise ValueError("non-finite reading")
    return result.reset_index(drop=True)
