"""Paired trials for small shifts and opposing sensor movements."""
import csv
from itertools import combinations
import sys

import numpy as np
import pandas as pd

from .sensitivity import FEATURE_COLUMNS, SEEDS, paired, prepare, shifted


def cases():
    for name in FEATURE_COLUMNS:
        for percent in (-25, 25):
            yield ((name, percent),)
    for first, second in combinations(FEATURE_COLUMNS, 2):
        for a, b in ((25, -25), (50, -50), (100, -100)):
            for sign in (1, -1):
                yield ((first, a * sign), (second, b * sign))


def apply_case(base, case):
    result = base
    for name, percent in case:
        result = shifted(result, (name,), percent)
    return result


def trials(seed, rows=1000, trees=100):
    model, base = prepare(seed, rows, trees)
    grid = list(cases())
    blocks = [base] + [apply_case(base, case) for case in grid]
    scores = model.decision_function(pd.concat(blocks, ignore_index=True))
    original, *results = np.split(scores, len(blocks))
    for case, scores in zip(grid, results):
        label = " ".join(f"{name}{pct:+d}" for name, pct in case)
        yield {"case": label, "seed": seed, **paired(original, scores)}


def main():
    runs = [list(trials(seed)) for seed in SEEDS]
    writer = csv.DictWriter(sys.stdout, fieldnames=list(runs[0][0]), lineterminator="\n")
    writer.writeheader()
    for group in zip(*runs):
        writer.writerows(group)


if __name__ == "__main__":
    main()
