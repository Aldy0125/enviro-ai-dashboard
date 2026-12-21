"""Import version 1 campus sensor captures into an isolated dashboard bundle."""
import argparse
from datetime import datetime
import json
from tempfile import TemporaryDirectory
from pathlib import Path
import re
import sys

import pandas as pd

from .preprocess_data import NUMERIC_COLUMNS, environment_condition, preprocess_dataframe


def unique(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def parse(line):
    try:
        row = json.loads(line, object_pairs_hook=unique)
    except RecursionError as error:
        raise ValueError("excessive JSON nesting") from error
    fields = {"device", "sequence", "version", "timestamp", *NUMERIC_COLUMNS}
    if not isinstance(row, dict) or set(row) != fields:
        raise ValueError("unexpected sensor fields")
    if type(row["version"]) is not int or row["version"] != 1:
        raise ValueError("unsupported sensor version")
    name = row["device"]
    if not isinstance(name, str) or name == "collector" or not re.fullmatch(r"[a-z][a-z0-9-]{0,30}", name):
        raise ValueError("invalid device identity")
    if type(row["sequence"]) is not int or not 1 <= row["sequence"] <= 2**31 - 1:
        raise ValueError("invalid sequence")
    stamp = row["timestamp"]
    if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", stamp):
        raise ValueError("invalid UTC timestamp")
    when = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    if not 1678 <= when.year <= 2261:
        raise ValueError("timestamp outside dashboard range")
    row["timestamp"] = when.isoformat(sep=" ")
    for field in NUMERIC_COLUMNS:
        value = row[field]
        if type(value) not in (float, int) or not -1e9 <= value <= 1e9:
            raise ValueError(f"invalid {field}")
    if row["temperature"] < -273.15 or not 0 <= row["humidity"] <= 100:
        raise ValueError("invalid climate reading")
    if min(row["pm25"], row["co2"], row["light"]) < 0:
        raise ValueError("negative light or concentration")
    return row


def load(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 32 * 1024**2:
        raise ValueError("expected a file up to 32 MiB")
    with path.open("rb") as source:
        for index, line in enumerate(iter(lambda: source.readline(4097), b""), 1):
            if index > 65536 or len(line) > 4096:
                raise ValueError(f"capture limit exceeded at line {index}")
            try:
                yield parse(line.decode("utf-8"))
            except ValueError as error:
                raise ValueError(f"line {index}: {error}") from error


def select(rows, device=None):
    found = set()
    selected = []
    for row in rows:
        found.add(row["device"])
        if len(found) > 32:
            raise ValueError("too many devices")
        if device is None or row["device"] == device:
            selected.append(row)
    if device is None and len(found) > 1:
        raise ValueError("select one device from the capture")
    if not selected:
        raise ValueError("no matching readings")
    return selected


def ordered(rows):
    samples = {}
    for row in rows:
        index = row["sequence"]
        if index in samples and samples[index] != row:
            raise ValueError(f"conflicting reading {index}")
        samples[index] = row
    return [samples[n] for n in sorted(samples)]


def check_clock(rows):
    for a, b in zip(rows, rows[1:]):
        seconds = (datetime.fromisoformat(b["timestamp"]) - datetime.fromisoformat(a["timestamp"])).total_seconds()
        if seconds != 600 * (b["sequence"] - a["sequence"]):
            raise ValueError(f"inconsistent clock at sequence {b['sequence']}")


def delivery(rows, device=None, expected=None):
    selected = select(rows, device)
    data = ordered(selected)
    check_clock(data)
    last = data[-1]["sequence"]
    expected = last if expected is None else expected
    if type(expected) is not int or not last <= expected <= 2**31 - 1:
        raise ValueError("expected count below final sequence or out of range")
    stats = {"device": data[0]["device"], "timezone": "UTC", "expected": expected,
             "received": len(selected), "unique": len(data), "missing": expected - len(data),
             "duplicates": len(selected) - len(data),
             "loss_pct": round(100 * (expected - len(data)) / expected, 4)}
    return data, stats


def raw_frame(data):
    frame = pd.DataFrame(data, columns=["timestamp", *NUMERIC_COLUMNS])
    conditions = frame.apply(environment_condition, axis=1)
    frame["status"] = conditions.map({"Normal": "Good", "Warning": "Moderate", "Unsafe": "Poor"})
    return frame


def prepare(path, device=None, expected=None, max_loss=None):
    from ai_model.train_anomaly_model import train_anomaly_model

    rows, stats = delivery(load(path), device, expected)
    if max_loss is not None:
        if not 0 <= max_loss <= 100:
            raise ValueError("loss budget must be a percentage")
        if stats["missing"] * 100 > max_loss * stats["expected"]:
            raise ValueError("delivery loss exceeds budget")
    if len(rows) < 2:
        raise ValueError("at least two unique samples required")
    raw = raw_frame(rows)
    clean = preprocess_dataframe(raw)
    scored, _ = train_anomaly_model(clean)
    stats["flagged"] = int(scored["anomaly_label"].eq("Anomaly").sum())
    return (raw, clean, scored), stats


FILES = ("raw_data.csv", "clean_data.csv", "anomaly_result.csv")


def save(folder, frames, stats):
    folder = Path(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    from scripts.validate_datasets import validate_files

    try:
        with TemporaryDirectory(dir=folder) as temp:
            stage = Path(temp)
            for name, frame in zip(FILES, frames, strict=True):
                frame.to_csv(stage / name, index=False, mode="x")
            errors = validate_files(*(stage / name for name in FILES))
            if errors:
                raise ValueError("invalid bundle: " + ", ".join(errors))
            for name in FILES:
                (stage / name).rename(folder / name)
            with (folder / "delivery.json").open("x", encoding="utf-8") as handle:
                json.dump(stats, handle, allow_nan=False, indent=2)
                handle.write("\n")
    except Exception:
        for name in (*FILES, "delivery.json"):
            (folder / name).unlink(missing_ok=True)
        folder.rmdir()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--device")
    parser.add_argument("--expected", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--inspect", action="store_true", help="check delivery without fitting or writing")
    parser.add_argument("--max-loss", type=float, help="maximum percent missing for training")
    args = parser.parse_args(argv)
    try:
        if args.inspect == bool(args.output):
            raise ValueError("choose either --inspect or --output")
        if args.inspect and args.max_loss is not None:
            raise ValueError("--max-loss requires --output")
        if args.inspect:
            _, stats = delivery(load(args.capture), args.device, args.expected)
            print(json.dumps(stats, indent=2))
            return 0
        frames, stats = prepare(args.capture, args.device, args.expected, args.max_loss)
        save(args.output, frames, stats)
        print(json.dumps(stats, indent=2))
        return 0
    except (ValueError, OSError) as error:
        print(f"Import error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
