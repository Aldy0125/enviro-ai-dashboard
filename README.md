# Enviro AI Dashboard

**AI-Based Interactive Dashboard for Environmental Monitoring Using Anomaly Detection**

A web dashboard for synthetic environmental sensor time-series data. The project includes a reproducible data pipeline, Isolation Forest anomaly detection, a Flask dashboard API, a static Chart.js frontend, and a separate FastAPI endpoint for the latest BMKG earthquake bulletin.

## Project overview

The environmental dataset contains temperature, humidity, PM2.5, CO2, light intensity, noise level, and a rule-based environment status. Data is generated deterministically, cleaned, analyzed with Isolation Forest, and exposed through the Flask API for dashboard visualization.

The BMKG earthquake endpoint is an additional service in the same repository. It runs separately from the Flask dashboard API.

## Features

- Reproducible synthetic sensor dataset generation.
- Timestamp parsing, missing-value handling, duplicate removal, and derived environmental categories.
- Isolation Forest anomaly detection with configurable contamination and random seed.
- Flask API for raw data, cleaned data, summary statistics, anomaly records, and visualization data.
- FastAPI endpoint that normalizes the latest BMKG earthquake XML bulletin into JSON.
- Chart.js dashboard with data-range filtering, anomaly visualization, and environmental insights.
- Dataset schema checks, safe API error responses, restricted local CORS origins, and safe DOM rendering.
- Automated tests for APIs, data processing, model training, and BMKG XML/error handling.

## Dataset variables

| Variable | Description |
|---|---|
| timestamp | Sensor record time |
| temperature | Temperature in Celsius |
| humidity | Relative humidity percentage |
| pm25 | PM2.5 concentration |
| co2 | CO2 concentration in ppm |
| light | Light intensity |
| noise | Noise level in dB |
| status | Generated environmental status |
| date, hour | Date and hour derived from timestamp |
| air_quality | Category derived from PM2.5 |
| environment_condition | Normal, Warning, or Unsafe |
| anomaly_score | Isolation Forest prediction: 1 or -1 |
| anomaly_label | Normal or Anomaly |

## AI/ML method

The model uses scikit-learn's Isolation Forest algorithm. It analyzes six numeric features:

- Temperature
- Humidity
- PM2.5
- CO2
- Light intensity
- Noise level

The default contamination is 5%, the default random seed is 42, and the default estimator count is 100. These values are configurable from the training CLI. The model output labels records as **Normal** or **Anomaly**.

## Project structure

```text
enviro-ai-dashboard/
├── ai_model/
│   ├── train_anomaly_model.py
│   ├── anomaly_result.csv
│   └── isolation_forest_model.pkl
├── backend/
│   └── app.py
├── dataset/
│   ├── generate_dataset.py
│   ├── preprocess_data.py
│   ├── raw_data.csv
│   └── clean_data.csv
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── script.js
├── tests/
│   ├── test_flask_api.py
│   ├── test_data_pipeline.py
│   ├── test_anomaly_model.py
│   └── test_bmkg_api.py
├── main.py
├── requirements.txt
└── README.md
```

## Installation

Use Python 3.10 or newer.

```sh
python -m venv .venv
```

Activate the environment:

Windows PowerShell:
```powershell
.venv\Scripts\Activate.ps1
```

Linux/macOS:
```sh
source .venv/bin/activate
```

Install dependencies from the repository root:

```sh
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Run the environmental data pipeline

All scripts resolve their input and output paths relative to their own files. They can be run from the repository root.

### 1. Generate raw sensor data

```sh
python dataset/generate_dataset.py
```

Optional arguments:

```sh
python dataset/generate_dataset.py --rows 1000 --seed 42
```

The default output is `dataset/raw_data.csv`. The generator uses a local random-state object, so it does not alter NumPy's global random state.

### 2. Preprocess the dataset

```sh
python dataset/preprocess_data.py
```

The output is `dataset/clean_data.csv`. Preprocessing validates required columns and timestamps, converts numeric fields, fills missing numeric values with column means, removes duplicates, and creates derived categories.

### 3. Train the anomaly detection model

```sh
python ai_model/train_anomaly_model.py
```

Optional parameters:

```sh
python ai_model/train_anomaly_model.py --contamination 0.05 --seed 42 --estimators 100
```

The script creates:
- `ai_model/anomaly_result.csv`
- `ai_model/isolation_forest_model.pkl`

### 4. Run the Flask dashboard API

From the repository root:

```sh
python backend/app.py
```

The dashboard API listens on `http://127.0.0.1:5000`.

| Endpoint | Description |
|---|---|
| `/` | API status and endpoint list |
| `/api/data/raw` | Raw environmental dataset |
| `/api/data/clean` | Cleaned environmental dataset |
| /api/summary | Summary statistics |
| /api/daily | Daily sample counts, anomaly percentages and peak PM2.5 |
| `/api/anomaly` | Anomaly records only |
| `/api/visualization` | Data prepared for dashboard charts |

### Query sensor history

The summary, daily, visualization and anomaly endpoints accept inclusive start and end dates (YYYY-MM-DD), a label (Normal or Anomaly), a condition (Normal, Warning or Unsafe) and a limit from 1 to 10,000. Filters run before the most recent N samples are selected. Omitting limit includes all matches. The anomaly endpoint always requires the Anomaly label.

    curl "http://127.0.0.1:5000/api/daily?start=2026-01-01&end=2026-01-03"
    curl "http://127.0.0.1:5000/api/visualization?label=Anomaly&condition=Unsafe&limit=5"

A valid empty window returns an empty array or a summary with zero counts and null statistics. Malformed, unknown or repeated filters return HTTP 400.

By default, CORS permits the local Live Server origins `http://127.0.0.1:5500` and `http://localhost:5500`. Set `ENVIRO_CORS_ORIGINS` to a comma-separated allowlist to change this. The API returns a structured HTTP 503 response if a required dataset is missing or invalid. Flask debug mode is disabled by default; enable it only for local development with `FLASK_DEBUG=1`.

### 5. Run the BMKG earthquake API (optional)

This is a separate FastAPI service. In another terminal:

```sh
python main.py
```

It listens on `http://127.0.0.1:8000`.

| Endpoint | Description |
|---|---|
| `/` | API health check |
| `/api/v1/gempa-realtime` | Latest BMKG earthquake bulletin as JSON |

The BMKG request uses a timeout. Upstream timeout returns HTTP 504; unavailable or invalid upstream data returns HTTP 502. Tests mock the upstream request and do not depend on BMKG availability.

## Run the frontend

Keep the Flask API running, then open `frontend/index.html` using VS Code Live Server.

Default local URL:

```text
http://127.0.0.1:5500/frontend/index.html
```

The frontend displays summary cards, temperature/humidity trends, PM2.5/CO2 trends, anomaly markers, a dataset overview, and a paginated readings table. API connection status is shown in the header.

The API URL defaults to `http://127.0.0.1:5000`. To override it, define `window.ENVIRO_API_BASE_URL` in a script before `frontend/script.js` is loaded.

### Explore the dashboard

The top cards describe the full dataset currently served by Flask. Choose a date range, model label and sensor condition to update the charts, selection statistics and table. Reset returns to the latest 50 readings. The table displays twenty rows per page, newest first. CSV exports include the entire selection in chronological order.

### Read a trend across gaps

In Selection trends, choose a sensor and switch from observed readings to the 6-sample mean. Fifty uninterrupted samples produce 45 plotted averages. Every gap restarts the six-reading window. A sparse selection may leave no complete windows. Choose Observed readings to see the individual points again.

Minimum, median, P95, maximum and the daily table always use the raw selection. The vertical range follows the plotted series. Review the timestamps when comparing two selections because the interval between samples may vary. A constant reading can reflect a stable signal or a sensor problem.

The SVG trend, filters, daily table, pagination and CSV download work when the Chart.js CDN is unavailable. The dashboard still requires the Flask API for sensor readings. Use Refresh data to retry both requests.

## Try a campus sensor capture

From the repository root, create a private test bundle and launch Flask using the new folder. The [import guide](dataset/README.md) explains the fixture and the simulator integration.

    python -m dataset.telemetry tests/fixtures/campus.jsonl --expected 8 --output imports/example

In Windows PowerShell, start the API with the following commands.

    $env:ENVIRO_DATA_DIR = "imports/example"
    python backend/app.py

After stopping Flask, run Remove-Item Env:ENVIRO_DATA_DIR to restore the normal dataset for future launches. On Linux or WSL, use a command-scoped variable.

    ENVIRO_DATA_DIR=imports/example python backend/app.py

Open the usual dashboard. Check for the imported UTC label and seven total readings. The [model evaluation guide](ai_model/README.md) explains how to test performance using separate training and holdout data.

    python -m ai_model.evaluate --paired --strength 0.25 --seeds 7 42 123


## Inspect trends and gaps

    python -m scripts.sensor_report --channels temperature humidity --format markdown
    python -m scripts.sensor_report --format daily --start 2026-01-01 --end 2026-01-02

These commands run from the repository root without starting Flask. The [analytics reference](backend/ANALYTICS.md) describes report formats and HTTP endpoints. Measurements filtered out by a selection may create apparent gaps.


## Run tests

From the repository root:

```sh
python -m compileall -q backend dataset ai_model tests main.py
python -m unittest discover -s tests -v
node --check frontend/script.js
node --test tests/readings.test.js
```

Tests cover Flask endpoint responses, schema validation, CORS allowlisting, deterministic data generation, preprocessing compatibility, Isolation Forest validation and artifacts, BMKG XML parsing, upstream timeouts, and error mapping. The dataset validator additionally checks consistency across raw, clean, and anomaly-result CSV files.

With Chrome and the Python playwright package installed, run python scripts/browser_smoke.py for desktop and mobile checks. These tests intercept API requests and simulate a missing chart CDN.

GitHub Actions runs these checks for pushes to `main` and pull requests. No live BMKG request is made during tests.

## Sensor sensitivity study

Run `python -m ai_model.sensitivity --seed 42` for a fresh paired trial.
Run `python -m ai_model.sensitivity --reference 2` to reproduce
`ai_model/benchmarks/2_channels.csv` on standard output. Use 1 or 3 for
the other tables. Reference versions were Python 3.13.13, NumPy 2.4.2,
pandas 3.0.1 and scikit-learn 1.8.0. Model margins can vary by version.

Each seed trains 100 trees on the first 750 generated readings at 5%
contamination. The control group contains the remaining readings without
generator-injected anomalies. Each trial moves selected values toward their
lower (negative) or upper (positive) generator bounds by the given percentage.
Singles and pairs use both half and full shifts in each direction. Triples
use full downward and both upward shifts. These bounds define synthetic
experiments only. They have no safety interpretation.

The 144 cases share controls within each of five seeds. Baseline and flagged
count negative decision margins before and after each shift. New flags and
cleared flags count transitions in opposite directions. Mean margin change
is the average shifted margin minus the original margin.

| Channels moved to upper bound | Flagged / evaluated | Flag rate |
| --- | ---: | ---: |
| One | 1,421 / 7,092 | 20.0% |
| Two | 16,503 / 17,730 | 93.1% |
| Three | 23,640 / 23,640 | 100% |

Totals pool repeated perturbations of the same readings. A single extreme
sensor often goes unflagged in this setup. These rates measure model
sensitivity under synthetic shifts and cannot estimate field accuracy.
The study never loads or replaces the saved model.

### Opposing sensor shifts

Run `python -m ai_model.opposing` to print 510 paired results. The study
uses the same five seeds and training protocol as the sensitivity study.
A case such as `temperature+50 humidity-50` moves temperature halfway to
its upper bound and humidity halfway to its lower bound. Signs indicate
direction within each sensor's range, so equal percentages do not imply
equal physical changes.

The files in `ai_model/benchmarks` group rows by channel count and shift
magnitude. Each pair is tested in both directions. Counts pool reused
observations and describe synthetic behavior only.

| Reference file | Flagged | Evaluated |
| --- | ---: | ---: |
| single_25.csv | 59 | 14,184 |
| pair_25.csv | 351 | 35,460 |
| pair_50.csv | 3,415 | 35,460 |
| pair_100.csv | 23,343 | 35,460 |

## Current generated dataset summary

The committed model result contains 1,000 records. The original project run reported approximately 950 normal records and 50 anomalies. Re-training can produce a different split if the dataset or model parameters change.

## Repository

https://github.com/Aldy0125/enviro-ai-dashboard
