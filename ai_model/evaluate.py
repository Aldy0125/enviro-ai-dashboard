"""Evaluate Isolation Forest on a chronological synthetic holdout."""
import argparse
import json
import math
import sys

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from dataset.generate_dataset import generate_labeled_dataset
from .train_anomaly_model import FEATURE_COLUMNS, train_anomaly_model


def split(num_rows, seed, fraction=0.25, strength=1.0):
    if type(num_rows) is not int or not 40 <= num_rows <= 50000:
        raise ValueError("sample count must be between 40 and 50000")
    if not 0.1 <= fraction <= 0.5:
        raise ValueError("holdout fraction must be between 0.1 and 0.5")
    data, truth = generate_labeled_dataset(num_rows, seed, strength=strength)
    cut = num_rows - math.ceil(num_rows * fraction)
    return data.iloc[:cut].copy(), data.iloc[cut:].copy(), truth[cut:]


def confusion(truth, predicted):
    truth, predicted = np.asarray(truth), np.asarray(predicted)
    if truth.ndim != 1 or truth.size == 0 or truth.shape != predicted.shape:
        raise ValueError("expected aligned non-empty vectors")
    if truth.dtype.kind != "b" or predicted.dtype.kind != "b":
        raise ValueError("expected boolean vectors")
    return {"tp": int((truth & predicted).sum()), "tn": int((~truth & ~predicted).sum()),
            "fp": int((~truth & predicted).sum()), "fn": int((truth & ~predicted).sum())}


def ratio(numerator, denominator):
    return round(numerator / denominator, 6) if denominator else None


def metrics(truth, predicted):
    result = confusion(truth, predicted)
    tp, fp, fn = result["tp"], result["fp"], result["fn"]
    result.update(precision=ratio(tp, tp + fp), recall=ratio(tp, tp + fn),
                  f1=ratio(2 * tp, 2 * tp + fp + fn))
    tn = result["tn"]
    result.update(false_alarm_rate=ratio(fp, fp + tn), specificity=ratio(tn, tn + fp),
                  flagged_rate=ratio(tp + fp, len(truth)), prevalence=ratio(tp + fn, len(truth)))
    return result


def ranking(truth, margins):
    margins = np.asarray(margins, dtype=float)
    if margins.ndim != 1 or not np.isfinite(margins).all():
        raise ValueError("expected finite model margins")
    confusion(truth, margins < 0)
    if len(np.unique(truth)) < 2:
        return {"roc_auc": None, "average_precision": None}
    return {"roc_auc": round(float(roc_auc_score(truth, -margins)), 6),
            "average_precision": round(float(average_precision_score(truth, -margins)), 6)}


def episodes(truth, predicted):
    confusion(truth, predicted)
    delays = []
    start = None
    for i, (actual, flag) in enumerate(zip(truth, predicted)):
        if not actual:
            start = None
            continue
        if start is None:
            start = i
            delays.append(None)
        if flag and delays[-1] is None:
            delays[-1] = i - start
    detected = [value for value in delays if value is not None]
    return {"events": len(delays), "detected": len(detected),
            "event_recall": ratio(len(detected), len(delays)),
            "mean_delay_samples": ratio(sum(detected), len(detected))}


def mistakes(test, truth, margins, limit=5):
    scores = np.asarray(margins, dtype=float)
    predicted = scores < 0
    confusion(truth, predicted)
    if len(test) != len(scores) or not np.isfinite(scores).all() or type(limit) is not int or limit < 0:
        raise ValueError("invalid mistake report")
    indices = np.flatnonzero(predicted != truth)
    ordered = sorted(indices, key=lambda i: -abs(scores[i]))
    return [{"timestamp": test.iloc[i]["timestamp"].isoformat(),
             "kind": "false_alarm" if predicted[i] else "miss",
             "margin": round(float(scores[i]), 8)} for i in ordered[:limit]]


def experiment(num_rows=1000, seed=42, fraction=0.25, contamination=0.05, trees=100, strength=1.0):
    train, test, truth = split(num_rows, seed, fraction, strength)
    if type(trees) is not int or not 1 <= trees <= 500:
        raise ValueError("expected 1 to 500 trees")
    _, model = train_anomaly_model(train, contamination, seed, trees)
    margins = model.decision_function(test.loc[:, list(FEATURE_COLUMNS)])
    predicted = margins < 0
    baseline = test["status"].eq("Poor").to_numpy()
    return {"seed": seed, "strength": strength, "trees": trees, "contamination": contamination,
            "train_rows": len(train), "test_rows": len(test),
            "train_end": train.timestamp.iloc[-1].isoformat(),
            "test_start": test.timestamp.iloc[0].isoformat(),
            "poor_status_baseline": metrics(truth, baseline),
            "metrics": metrics(truth, predicted), "ranking": ranking(truth, margins),
            "events": episodes(truth, predicted), "mistakes": mistakes(test, truth, margins)}


def aggregate(runs):
    if not runs:
        raise ValueError("no evaluation results")
    summary = {}
    for section, keys in (("metrics", ["precision", "recall", "f1", "false_alarm_rate"]),
                          ("ranking", ["roc_auc", "average_precision"]),
                          ("events", ["event_recall", "mean_delay_samples"])):
        for key in keys:
            values = [r[section][key] for r in runs if r[section][key] is not None]
            summary[key] = {"valid_runs": len(values),
                            "mean": round(float(np.mean(values)), 6) if values else None,
                            "std": round(float(np.std(values)), 6) if values else None}
    return summary


def benchmark(seeds, **settings):
    if not 1 <= len(seeds) <= 10 or len(set(seeds)) != len(seeds):
        raise ValueError("choose one to ten distinct seeds")
    runs = [experiment(seed=seed, **settings) for seed in seeds]
    return {"source": "synthetic", "runs": runs, "summary": aggregate(runs)}


def paired(seeds, strength, **settings):
    """Compare a weaker signal to full strength on the same randomized samples."""
    if not 0 < strength < 1:
        raise ValueError("paired runs need a strength below one")
    full = benchmark(seeds, strength=1.0, **settings)
    mild = benchmark(seeds, strength=strength, **settings)
    differences = {}
    for key in ("precision", "recall", "f1", "false_alarm_rate"):
        pairs = [(a["metrics"][key], b["metrics"][key]) for a, b in zip(full["runs"], mild["runs"])]
        deltas = [b - a for a, b in pairs if a is not None and b is not None]
        differences[key] = {"pairs": len(deltas), "mean_change": ratio(sum(deltas), len(deltas))}
    return {"full": full, "scaled": mild, "scaled_minus_full": differences}


def display(report):
    scale = report["runs"][0]["strength"]
    lines = [f"Synthetic chronological holdout · strength {scale}", "Seed | Train | Test | TP | FP | FN | TN"]
    for run in report["runs"]:
        m = run["metrics"]
        lines.append(f"{run['seed']} | {run['train_rows']} | {run['test_rows']} | "
                     f"{m['tp']} | {m['fp']} | {m['fn']} | {m['tn']}")
    for key, item in report["summary"].items():
        value = "n/a" if item["mean"] is None else f"{item['mean']:.4f}"
        lines.append(f"{key}: {value} ({item['valid_runs']} valid runs)")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=1000)
    parser.add_argument("--seeds", nargs="+", type=int, default=[42])
    parser.add_argument("--holdout", type=float, default=0.25)
    parser.add_argument("--trees", type=int, default=100)
    parser.add_argument("--contamination", type=float, default=0.05)
    parser.add_argument("--strength", type=float, default=1.0, help="injection scale in (0, 1]")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--paired", action="store_true", help="also fit a full-strength reference")
    args = parser.parse_args(argv)
    try:
        run = paired if args.paired else benchmark
        report = run(args.seeds, num_rows=args.rows, fraction=args.holdout,
                     contamination=args.contamination, trees=args.trees, strength=args.strength)
        if args.json:
            print(json.dumps(report, allow_nan=False, indent=2))
        elif args.paired:
            print(display(report["full"]))
            print(display(report["scaled"]))
            print("Scaled minus full", json.dumps(report["scaled_minus_full"]))
        else:
            print(display(report))
        return 0
    except ValueError as error:
        print(f"Evaluation error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
