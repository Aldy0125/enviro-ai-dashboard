# Environmental dataset

This folder contains the raw synthetic sensor dataset and the preprocessing pipeline.

## Files

- `generate_dataset.py`: creates a reproducible 1,000-row sensor dataset by default.
- `raw_data.csv`: committed raw dataset.
- `preprocess_data.py`: validates, cleans, and enriches raw sensor records.
- `clean_data.csv`: committed preprocessed dataset.

## Generate

Run from the repository root:

```sh
python dataset/generate_dataset.py
```

Optional parameters:

```sh
python dataset/generate_dataset.py --rows 1000 --seed 42
```

The default seed and dataset size preserve the original project configuration. The generator uses a local random-state instance rather than modifying NumPy's global random state. Output is always written next to the script, regardless of the current working directory.

## Preprocess

```sh
python dataset/preprocess_data.py
```

The preprocessing function:
1. Validates the required raw columns.
2. Parses timestamps and rejects invalid values.
3. Converts numeric sensor columns and fills missing numeric values with their column mean.
4. Removes duplicate records.
5. Derives date, hour, air-quality category, and environmental-condition category.
6. Rounds numeric readings to two decimal places.

## Categories

Air quality uses PM2.5:
- Good: at or below 35.
- Moderate: above 35 and at or below 75.
- Poor: above 75.

Environmental condition uses PM2.5, CO2, temperature, and noise:
- Unsafe: PM2.5 above 100, CO2 above 1000, temperature above 38, or noise above 80.
- Warning: at least one moderate threshold is exceeded.
- Normal: no warning/unsafe threshold is exceeded.

## Validate artifacts

From the repository root:

```sh
python scripts/validate_datasets.py
```

The validator checks schema, finite numeric values, timestamps, derived date/hour columns, category values, row-count consistency, and agreement between Isolation Forest score and label. It does not alter any CSV file.

## Data limitations

The dataset is synthetic and includes deliberately injected anomalies. It is useful for demonstrating the pipeline and dashboard, but it is not a substitute for calibrated real-world sensor readings or environmental-health measurements.
