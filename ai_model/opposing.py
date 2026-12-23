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
