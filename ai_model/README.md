# Environmental anomaly detection

The model uses scikit-learn Isolation Forest to label unusual environmental sensor records.

## Training

Run from the repository root:

```sh
python ai_model/train_anomaly_model.py
```

Optional parameters:

```sh
python ai_model/train_anomaly_model.py --contamination 0.05 --seed 42 --estimators 100
```

The script reads `dataset/clean_data.csv` and writes:
- `ai_model/anomaly_result.csv`: the input records plus model score and label.
- `ai_model/isolation_forest_model.pkl`: the fitted model artifact.

All paths are resolved relative to the script, not the current working directory.

## Features

The model uses six numeric features:

| Feature | Unit / interpretation |
|---|---|
| temperature | Degrees Celsius |
| humidity | Relative humidity percentage |
| pm25 | PM2.5 concentration |
| co2 | CO2 concentration in ppm |
| light | Light intensity |
| noise | Noise level in dB |

## Parameters

- `contamination=0.05`: expected proportion of outliers; configurable in the range greater than 0 and at most 0.5.
- `random_state=42`: makes training reproducible for the same data and scikit-learn version.
- `n_estimators=100`: number of Isolation Forest trees.

The model stores the raw Isolation Forest prediction in `anomaly_score` (`1` for normal and `-1` for anomaly) and maps it to `anomaly_label` (`Normal` or `Anomaly`).

## Validation

```sh
python -m unittest tests.test_anomaly_model -v
python scripts/validate_datasets.py
```

The training function rejects missing features, non-numeric or non-finite values, invalid contamination settings, and datasets with fewer than two rows.

## Interpretation and limitations

Isolation Forest identifies records that differ from the distribution of the supplied dataset. It does not diagnose pollution exposure, determine regulatory compliance, or prove that a sensor is faulty. The committed dataset is synthetic and contains intentionally injected anomalies; results must not be presented as real-world environmental measurements.

## Interpreting retrained results

New training runs save decision_margin alongside the existing anomaly_score and anomaly_label columns. The historical CSV can still be read without a margin.

- anomaly_score stores the classifier decision, either -1 or 1.
- decision_margin is the signed output of decision_function. A negative value indicates an anomaly. Its magnitude depends on the fitted model.
- The model sees six sensor features. The dashboard uses temperature as the vertical coordinate for markers. It cannot infer which feature caused a prediction.

After retraining, run python scripts/validate_datasets.py from the repository root. It compares labels, margins and input fields before a new CSV is used in the dashboard.

## Chronological evaluation

From the repository root, run the evaluator on repeated synthetic histories.

    python -m ai_model.evaluate --seeds 7 42 123
    python -m ai_model.evaluate --seeds 7 42 123 --paired --strength 0.25 --json

The default split fits the first 750 of 1,000 samples and scores the remaining 250. The generator stores the injected event mask separately. Training uses only the six numeric sensor channels. The Poor status baseline runs on the same holdout. Evaluation leaves the committed CSV and pickle artifacts untouched.

A paired run uses identical random seeds for full and weaker injections. Each scale has its own fitted model. Changes are scaled minus full and use only pairs with defined metrics. Choose the signal strength before evaluating. Tuning on this holdout would make it unsuitable for a final performance estimate.

### Reading the output

| Metric | Interpretation |
|---|---|
| Precision | Fraction of flags on injected samples |
| Recall | Fraction of injected samples flagged |
| False alarm rate | Fraction of non-injected samples flagged |
| Event recall | Fraction of contiguous injection runs with at least one detection |
| Mean delay | Samples from event onset to first detection, among detected events |
| ROC AUC and average precision | Ranking quality using the negative decision margin |

A zero denominator gives null in JSON and n/a in the text summary. Each aggregate includes the number of valid runs. Standard deviation uses the population convention across those runs. The mistakes list highlights up to five errors with the largest absolute margins. An event at the boundary is counted from its first held-out sample.

Full-strength simulations deliberately shift several channels together and can be easy to detect. Perfect scores on this data do not establish performance on deployed sensors. Use paired trials to see how results change as injected values approach background variation.
