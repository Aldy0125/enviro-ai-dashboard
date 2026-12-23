"""Paired synthetic sensor shifts for the Isolation Forest."""
from itertools import combinations

import numpy as np

from dataset.generate_dataset import generate_labeled_dataset
from .train_anomaly_model import FEATURE_COLUMNS, train_anomaly_model

SEEDS = (7, 42, 123, 2026, 17)

# Native units. Bounds follow the generator's clipping policy.
RANGES = {
    "temperature": (20, 45),
    "humidity": (35, 100),
    "pm25": (5, 180),
    "co2": (350, 1500),
    "light": (50, 1000),
    "noise": (30, 95),
}


def scenarios():
    for size in (1, 2, 3):
        for channels in combinations(FEATURE_COLUMNS, size):
            for percent in ((-100, -50, 50, 100) if size < 3 else (-100, 50, 100)):
                yield channels, percent


def shifted(control, channels, percent):
    if not channels or len(set(channels)) != len(channels) or not set(channels) <= RANGES.keys():
        raise ValueError("expected distinct sensor names")
    if type(percent) is not int or not 0 < abs(percent) <= 100:
        raise ValueError("expected a nonzero integer percentage within bounds")
    changed = control.copy()
    for name in channels:
        target = RANGES[name][int(percent > 0)]
        changed[name] = control[name] + (target - control[name]) * (abs(percent) / 100)
    return changed


def prepare(seed=42, rows=1000, trees=100):
    frame, injected = generate_labeled_dataset(rows, seed)
    split = rows * 3 // 4
    control = frame.iloc[split:].loc[~injected[split:], list(FEATURE_COLUMNS)].copy()
    if control.empty:
        raise ValueError("no unmodified observations in holdout")
    _, model = train_anomaly_model(frame.iloc[:split], random_state=seed, n_estimators=trees)
    return model, control


def paired(before, after):
    before, after = np.asarray(before), np.asarray(after)
    if before.ndim != 1 or not before.size or before.shape != after.shape:
        raise ValueError("expected paired nonempty vectors")
    if not np.isfinite(before).all() or not np.isfinite(after).all():
        raise ValueError("expected finite margins")
    old, new = before < 0, after < 0
    return {"samples": len(old), "baseline": int(old.sum()), "flagged": int(new.sum()),
            "new_flags": int((new & ~old).sum()), "cleared": int((old & ~new).sum()),
            "mean_margin_change": round(float((after - before).mean()), 6)}


def evaluate(seed=42, rows=1000, trees=100):
    import pandas as pd

    model, control = prepare(seed, rows, trees)
    cases = list(scenarios())
    blocks = [shifted(control, *case) for case in cases]
    scores = model.decision_function(pd.concat([control, *blocks], ignore_index=True))
    baseline, *results = np.split(scores, len(cases) + 1)
    for (channels, percent), margins in zip(cases, results):
        yield {"channels": "+".join(channels), "percent": percent, **paired(baseline, margins)}


def main():
    import argparse
    import csv
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--seed", type=int, default=42)
    group.add_argument("--reference", type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    if args.reference:
        rows = [dict(seed=seed, **row) for seed in SEEDS for row in evaluate(seed=seed)
                if len(row["channels"].split("+")) == args.reference]
        order = {("+".join(c), p): i for i, (c, p) in enumerate(scenarios())}
        rows.sort(key=lambda row: order[row["channels"], row["percent"]])
    else:
        rows = list(evaluate(seed=args.seed))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
