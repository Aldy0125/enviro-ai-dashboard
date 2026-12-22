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


def times(frame):
    result = pd.to_datetime(frame["timestamp"], format="%Y-%m-%d %H:%M:%S").reset_index(drop=True)
    if result.isna().any() or not result.is_monotonic_increasing or result.duplicated().any():
        raise ValueError("expected distinct chronological timestamps")
    return result


def percentiles(series):
    levels = [5, 25, 50, 75, 95]
    if series.empty:
        return {f"p{level}": None for level in levels}
    quantiles = series.quantile([v / 100 for v in levels])
    return {f"p{level}": round(float(value), 4) for level, value in zip(levels, quantiles)}


def dispersion(series):
    if series.empty:
        return dict(span=None, std=None, iqr=None)
    q1, q3 = series.quantile([0.25, 0.75])
    return {"span": round(float(series.max() - series.min()), 4),
            "std": round(float(series.std(ddof=0)), 4), "iqr": round(float(q3 - q1), 4)}


def extremes(frame, channel):
    series = values(frame, channel)
    if series.empty:
        return {"min": None, "max": None}
    result = {}
    for key, index in (("min", series.idxmin()), ("max", series.idxmax())):
        result[key] = {"value": float(series.iloc[index]), "timestamp": frame.iloc[index]["timestamp"]}
    return result


def slope(frame, channel):
    if len(frame) < 2:
        return None
    stamps = times(frame)
    hours = (stamps - stamps.iloc[0]).dt.total_seconds() / 3600
    centered = hours - hours.mean()
    series = values(frame, channel)
    return round(float(centered.dot(series - series.mean()) / centered.dot(centered)), 6)


def change(series):
    if len(series) < 2:
        return {"delta": None, "percent": None}
    first, last = float(series.iloc[0]), float(series.iloc[-1])
    diff = last - first
    return {"delta": round(diff, 4), "percent": round(100 * diff / abs(first), 4) if first else None}


def profile(frame, channel):
    data = values(frame, channel)
    return {"channel": channel, "unit": UNITS[channel], "samples": len(data),
            "mean": None if data.empty else round(float(data.mean()), 4),
            "per_hour": slope(frame, channel), "change": change(data),
            **percentiles(data), **dispersion(data), **extremes(frame, channel)}


def gaps(frame):
    seconds = times(frame).diff().dt.total_seconds()
    return [{"after": frame.iloc[i-1]["timestamp"], "before": frame.iloc[i]["timestamp"],
             "seconds": int(seconds.iloc[i]),
             "skipped_slots": int(seconds.iloc[i] / 600) - 1 if seconds.iloc[i] % 600 == 0 else None}
            for i in range(1, len(seconds)) if seconds.iloc[i] != 600]


def density(frame):
    interruptions = gaps(frame)
    regular = all(row["skipped_slots"] is not None for row in interruptions)
    expected = len(frame) + sum(row["skipped_slots"] for row in interruptions) if regular else None
    return {"samples": len(frame), "expected": expected, "interruptions": len(interruptions),
            "density_pct": round(100 * len(frame) / expected, 3) if expected else None}


def segments(frame):
    breaks = times(frame).diff().dt.total_seconds().ne(600).cumsum()
    return [group.reset_index(drop=True) for _, group in frame.groupby(breaks.to_numpy())]


def rolling(frame, channel, width=6):
    if type(width) is not int or not 2 <= width <= 144:
        raise ValueError("expected a rolling width from 2 to 144")
    series = values(frame, channel)
    breaks = times(frame).diff().dt.total_seconds().ne(600)
    # A complete trailing window has exactly width-1 contiguous transitions.
    ready = (~breaks).astype(int).rolling(width - 1).sum().eq(width - 1)
    means = series.rolling(width).mean().where(ready)
    return [None if pd.isna(v) else round(float(v), 4) for v in means]


def jumps(frame, channel, count=5):
    delta = values(frame, channel).diff()
    eligible = times(frame).diff().dt.total_seconds().eq(600)
    indices = delta[eligible].abs().nlargest(count).index
    return [{"timestamp": frame.iloc[i]["timestamp"], "change": round(float(delta[i]), 4)}
            for i in indices]


def flatlines(frame, channel, minimum=6):
    if type(minimum) is not int or minimum < 2:
        raise ValueError("expected at least two samples")
    series = values(frame, channel)
    switched = series.ne(series.shift()) | times(frame).diff().dt.total_seconds().ne(600)
    result = []
    starts = np.flatnonzero(switched.to_numpy())
    lengths = np.diff(np.append(starts, len(series)))
    for i in np.flatnonzero(lengths >= minimum):
        first, length = int(starts[i]), int(lengths[i])
        result.append({"first": frame.iloc[first]["timestamp"],
                       "last": frame.iloc[first + length - 1]["timestamp"],
                       "samples": length, "value": float(series.iloc[first])})
    return result


def episodes(frame):
    flagged = frame[frame["anomaly_label"].eq("Anomaly")]
    return [{"first": group.iloc[0]["timestamp"], "last": group.iloc[-1]["timestamp"],
             "samples": len(group), "span_minutes": 10 * (len(group) - 1),
             "peak_pm25": float(group["pm25"].max()), "peak_co2": float(group["co2"].max())}
            for group in segments(flagged)]


def agreement(frame):
    return {condition: {label: int((frame["environment_condition"].eq(condition)
                                   & frame["anomaly_label"].eq(label)).sum())
                        for label in ("Normal", "Anomaly")}
            for condition in ("Normal", "Warning", "Unsafe")}


def contrast(frame, channel):
    data = values(frame, channel)
    mask = frame["anomaly_label"].eq("Anomaly").to_numpy()
    a, b = data[mask], data[~mask]
    return {"anomaly_mean": round(float(a.mean()), 4) if len(a) else None,
            "normal_mean": round(float(b.mean()), 4) if len(b) else None,
            "difference": round(float(a.mean() - b.mean()), 4) if len(a) and len(b) else None}


def correlations(frame):
    matrix = frame[list(UNITS)].astype(float).corr(min_periods=3)
    return {x: {y: None if pd.isna(matrix.at[x, y]) else round(float(matrix.at[x, y]), 5)
                for y in UNITS} for x in UNITS}


def strongest(frame):
    matrix = correlations(frame)
    rows = [{"a": x, "b": y, "r": value} for x, row in matrix.items()
            for y, value in row.items() if x < y and value is not None]
    return sorted(rows, key=lambda row: -abs(row["r"]))


def buckets(frame, channel, period="day"):
    if period not in ("hour", "day"):
        raise ValueError("invalid aggregation period")
    key = frame["timestamp"].str.slice(0, 13 if period == "hour" else 10)
    data = values(frame, channel)
    groups = data.groupby(key.to_numpy())
    return [{"period": stamp, "samples": len(group), "low": float(group.min()),
             "high": float(group.max()), "mean": round(float(group.mean()), 4)}
            for stamp, group in groups]


def diurnal(frame, channel):
    hours = times(frame).dt.hour.to_numpy()
    data = values(frame, channel)
    groups = data.groupby(hours)
    return [{"hour": int(hour), "samples": len(group), "median": float(group.median())}
            for hour, group in groups]


def comparison(frame, channel, width):
    if type(width) is not int or width < 1 or width * 2 > len(frame):
        raise ValueError("two full windows required")
    data = values(frame, channel)
    earlier, recent = data.iloc[-2*width:-width], data.iloc[-width:]
    return {"window": width, "earlier": round(float(earlier.mean()), 4),
            "recent": round(float(recent.mean()), 4),
            "delta": round(float(recent.mean() - earlier.mean()), 4)}


def histogram(frame, channel, bins=10):
    if type(bins) is not int or not 2 <= bins <= 40:
        raise ValueError("expected 2–40 bins")
    data = values(frame, channel)
    if data.empty:
        return []
    counts, edges = np.histogram(data, bins=bins)
    return [{"low": float(edges[i]), "high": float(edges[i+1]), "count": int(count)}
            for i, count in enumerate(counts)]


def exceedance(frame, channel, limit):
    if type(limit) not in (int, float) or not math.isfinite(limit):
        raise ValueError("expected a finite threshold")
    data = values(frame, channel)
    count = int(data.gt(limit).sum())
    return {"limit": limit, "above": count, "samples": len(data),
            "above_pct": round(100 * count / len(data), 3) if len(data) else None}


def robust_outliers(frame, channel, cutoff=3.5):
    data = values(frame, channel)
    if len(data) < 3:
        return []
    diff = data - data.median()
    mad = diff.abs().median()
    if not mad:
        return []
    scores = 0.67449 * diff / mad
    return [{"timestamp": frame.iloc[i]["timestamp"], "value": float(data[i]),
             "modified_z": round(float(scores[i]), 4)} for i in scores[scores.abs() > cutoff].index]
