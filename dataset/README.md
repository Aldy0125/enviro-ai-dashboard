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

## Import a campus capture

The version 1 [campus simulator](https://github.com/Aldy0125/enterprise-network-automation-monitoring/tree/main/netauto/iot) exports UTF-8 JSON Lines. The bundled fixture contains nine deliveries from lab-east with two duplicates and one missing sequence. The importer sorts seven unique samples and retains the time gap.

    python -m dataset.telemetry tests/fixtures/campus.jsonl --inspect --expected 8
    python -m dataset.telemetry tests/fixtures/campus.jsonl --output imports/example --expected 8 --max-loss 12.5

Each line must contain version, device, sequence, timestamp, temperature, humidity, pm25, co2, light and noise. Timestamps must use UTC with second precision and a trailing Z. The dashboard stores UTC as a calendar date and clock time. Intervals between consecutive sequence numbers are ten minutes.

For a fleet file, pass --device lab-east or another single device. With no --expected value, the highest received sequence determines the denominator. Include the original sample count to detect losses at the end. Loss limits apply to training. The inspection command only describes delivery.

The reader caps input at 32 MiB, 65,536 messages, 4,096 bytes per line and 32 devices. Conflicting messages for one device and sequence are rejected. Identical repeats contribute to the duplicate count.
