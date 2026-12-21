"""Import version 1 campus sensor captures into an isolated dashboard bundle."""
import argparse
from datetime import datetime
import json
import os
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
    return row
