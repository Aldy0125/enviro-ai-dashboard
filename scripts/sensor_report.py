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


def select(frame, start=None, end=None):
    for value in (start, end):
        if value is not None and date.fromisoformat(value).isoformat() != value:
            raise ValueError("use YYYY-MM-DD")
    if start and end and start > end:
        raise ValueError("reversed date range")
    if start:
        frame = frame[frame.timestamp.str[:10] >= start]
    if end:
        frame = frame[frame.timestamp.str[:10] <= end]
    if frame.empty:
        raise ValueError("no samples in range")
    return frame.reset_index(drop=True)


def build(frame, channels=None):
    keys = list(analytics.UNITS) if channels is None else list(channels)
    if not keys or len(keys) != len(set(keys)) or set(keys) - set(analytics.UNITS):
        raise ValueError("choose distinct sensor channels")
    result = {"version": 1, "first": frame.timestamp.iloc[0], "last": frame.timestamp.iloc[-1],
              "coverage": analytics.density(frame),
              "profiles": [analytics.profile(frame, key) for key in keys]}
    result["gaps"] = analytics.gaps(frame)
    result["flatlines"] = {key: analytics.flatlines(frame, key) for key in keys}
    result["episodes"] = analytics.episodes(frame)
    result["agreement"] = analytics.agreement(frame)
    result["flagged"] = int(frame.anomaly_label.eq("Anomaly").sum())
    result["relationships"] = [item for item in analytics.strongest(frame)
                               if item["a"] in keys and item["b"] in keys][:5]
    result["days"] = {key: analytics.buckets(frame, key) for key in keys}
    result["contrast"] = {key: analytics.contrast(frame, key) for key in keys}
    return result


def markdown(report):
    coverage = report["coverage"]
    lines = ["# Sensor window", "", f"{report['first']} through {report['last']}", "",
             f"{coverage['samples']} samples · {report['flagged']} flagged · "
             f"{coverage['interruptions']} irregular intervals", "",
             "| Channel | Unit | Minimum | Mean | Median | P95 | Maximum |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for row in report["profiles"]:
        lines.append(f"| {row['channel']} | {row['unit']} | {row['min']['value']} | "
                     f"{row['mean']} | {row['p50']} | {row['p95']} | {row['max']['value']} |")
    lines += ["", "## Flagged runs", ""]
    if not report["episodes"]:
        lines.append("No flagged samples.")
    for event in report["episodes"][:20]:
        lines.append(f"- {event['first']} to {event['last']} · {event['samples']} samples")
    if len(report["episodes"]) > 20:
        lines.append("- Additional runs are included in JSON.")
    lines += ["", "Each run joins consecutive flagged samples ten minutes apart. "
              "Model flags are statistical observations."]
    return "\n".join(lines)


def daily_csv(report):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["day", "channel", "unit", "samples", "low", "mean", "high"])
    for channel, rows in report["days"].items():
        for row in rows:
            writer.writerow([row["period"], channel, analytics.UNITS[channel], row["samples"],
                             row["low"], row["mean"], row["high"]])
    return output.getvalue().rstrip()


def quality_csv(report):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["type", "channel", "from", "through", "elapsed_seconds", "repeated_samples"])
    for gap in report["gaps"]:
        writer.writerow(["irregular", "", gap["after"], gap["before"], gap["seconds"], ""])
    for channel, items in report["flatlines"].items():
        for row in items:
            writer.writerow(["constant", channel, row["first"], row["last"],
                             600 * (row["samples"] - 1), row["samples"]])
    return output.getvalue().rstrip()


def main(argv=None):
    formats = {"json": lambda report: json.dumps(report, indent=2, allow_nan=False),
               "markdown": markdown, "daily": daily_csv, "quality": quality_csv}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT)
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--channels", nargs="+", choices=analytics.UNITS)
    parser.add_argument("--format", choices=formats, default="markdown")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--min-density", type=float, help="fail below this percent on the ten-minute grid")
    args = parser.parse_args(argv)
    try:
        frame = select(load(args.input), args.start, args.end)
        report = build(frame, args.channels)
        if args.min_density is not None and not 0 <= args.min_density <= 100:
            raise ValueError("invalid minimum density")
        text = formats[args.format](report)
        if args.output:
            def private(path, flags):
                return os.open(path, flags, 0o600)

            with open(args.output, "x", encoding="utf-8", opener=private) as file:
                file.write(text + "\n")
        else:
            print(text)
        density = report["coverage"]["density_pct"]
        if args.min_density is not None and (density is None or density < args.min_density):
            print("Insufficient or irregular coverage", file=sys.stderr)
            return 1
        return 0
    except (ValueError, OSError, OverflowError) as error:
        print(f"Report failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
