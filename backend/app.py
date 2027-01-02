"""Flask API for the Enviro AI environmental monitoring dashboard."""
from __future__ import annotations

import json
from datetime import date
import logging
import os
from pathlib import Path

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request
from flask_cors import CORS

if __package__:
    from . import analytics
else:
    import analytics

ROOT_DIR = Path(__file__).resolve().parents[1]
RAW_DATA_PATH = ROOT_DIR / "dataset" / "raw_data.csv"
CLEAN_DATA_PATH = ROOT_DIR / "dataset" / "clean_data.csv"
ANOMALY_DATA_PATH = ROOT_DIR / "ai_model" / "anomaly_result.csv"

RAW_COLUMNS = {
    "timestamp", "temperature", "humidity", "pm25", "co2", "light", "noise", "status"
}
CLEAN_COLUMNS = RAW_COLUMNS | {
    "date", "hour", "air_quality", "environment_condition"
}
ANOMALY_COLUMNS = {
    "timestamp", "temperature", "humidity", "pm25", "co2", "light", "noise",
    "status", "air_quality", "environment_condition", "anomaly_label"
}
SUMMARY_NUMERIC_COLUMNS = ("temperature", "humidity", "pm25", "co2", "noise")
CATEGORY_VALUES = {
    "status": ("Good", "Moderate", "Poor"),
    "air_quality": ("Good", "Moderate", "Poor"),
    "environment_condition": ("Normal", "Warning", "Unsafe"),
    "anomaly_label": ("Normal", "Anomaly"),
}


class DatasetUnavailable(Exception):
    """Raised when a dashboard dataset is missing, empty, or malformed."""


def _default_cors_origins() -> list[str]:
    configured = os.getenv(
        "ENVIRO_CORS_ORIGINS",
        "http://127.0.0.1:5500,http://localhost:5500",
    )
    return [origin.strip() for origin in configured.split(",") if origin.strip()]


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        DATA_SOURCE="synthetic",
        RAW_DATA_PATH=str(RAW_DATA_PATH),
        CLEAN_DATA_PATH=str(CLEAN_DATA_PATH),
        ANOMALY_DATA_PATH=str(ANOMALY_DATA_PATH),
        CORS_ORIGINS=_default_cors_origins(),
    )
    bundle = os.getenv("ENVIRO_DATA_DIR")
    if bundle:
        folder = Path(bundle)
        app.config.update(
            DATA_SOURCE="imported",
            RAW_DATA_PATH=str(folder / "raw_data.csv"),
            CLEAN_DATA_PATH=str(folder / "clean_data.csv"),
            ANOMALY_DATA_PATH=str(folder / "anomaly_result.csv"),
        )
    if test_config:
        app.config.update(test_config)

    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})

    def read_dataset(path_key: str, required_columns: set[str]) -> pd.DataFrame:
        path = Path(app.config[path_key])
        try:
            dataframe = pd.read_csv(path)
        except FileNotFoundError as exc:
            app.logger.error("Dataset file is missing: %s", path.name)
            raise DatasetUnavailable from exc
        except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeError) as exc:
            app.logger.error("Dataset file is invalid: %s", path.name)
            raise DatasetUnavailable from exc
        except OSError as exc:
            app.logger.error("Dataset file cannot be read: %s", path.name)
            raise DatasetUnavailable from exc

        if dataframe.empty:
            app.logger.error("Dataset file has no records: %s", path.name)
            raise DatasetUnavailable

        missing = required_columns.difference(dataframe.columns)
        if missing:
            app.logger.error(
                "Dataset schema mismatch in %s; missing columns: %s",
                path.name,
                ", ".join(sorted(missing)),
            )
            raise DatasetUnavailable
        for column in (*SUMMARY_NUMERIC_COLUMNS, "light"):
            dataframe[column] = pd.to_numeric(dataframe[column], errors="coerce")
            if not np.isfinite(dataframe[column]).all():
                app.logger.error("Invalid sensor column: %s", column)
                raise DatasetUnavailable
        # Match the physical bounds enforced by telemetry imports and offline reports.
        # Noise is intentionally not constrained: negative decibel readings are possible.
        if (dataframe["temperature"].lt(-273.15).any()
                or not dataframe["humidity"].between(0, 100).all()
                or dataframe[["pm25", "co2", "light"]].lt(0).any().any()):
            app.logger.error("Sensor reading outside physical bounds in %s", path.name)
            raise DatasetUnavailable
        for column, allowed in CATEGORY_VALUES.items():
            if column in required_columns and not dataframe[column].isin(allowed).all():
                app.logger.error("Invalid categorical column in %s: %s", path.name, column)
                raise DatasetUnavailable
        stamps = pd.to_datetime(dataframe["timestamp"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
        if stamps.isna().any():
            raise DatasetUnavailable
        if path_key != "RAW_DATA_PATH" and (not stamps.is_monotonic_increasing or stamps.duplicated().any()):
            raise DatasetUnavailable
        # Filters, calendar buckets, and the frontend use fixed-width timestamps.
        # Pandas also accepts unpadded fields, so expose a canonical representation.
        dataframe["timestamp"] = stamps.dt.strftime("%Y-%m-%d %H:%M:%S")
        return dataframe

    def records(dataframe: pd.DataFrame):
        # Pandas JSON conversion maps NaN/NaT to JSON null and timestamps to ISO strings.
        return json.loads(dataframe.to_json(orient="records", date_format="iso"))

    @app.errorhandler(DatasetUnavailable)
    def handle_dataset_unavailable(_error):
        return jsonify({
            "error": "dataset_unavailable",
            "message": "The requested dataset is unavailable or does not match the expected schema.",
        }), 503

    @app.get("/")
    def home():
        return jsonify({
            "message": "Enviro AI Dashboard API is running",
            "available_endpoints": [
                "/api/data/raw",
                "/api/data/clean",
                "/api/summary",
                "/api/analytics",
                "/api/daily",
                "/api/anomaly",
                "/api/visualization",
            ],
        })

    @app.get("/api/data/raw")
    def get_raw_data():
        dataframe = read_dataset("RAW_DATA_PATH", RAW_COLUMNS)
        return jsonify(records(dataframe))

    @app.get("/api/data/clean")
    def get_clean_data():
        dataframe = read_dataset("CLEAN_DATA_PATH", CLEAN_COLUMNS)
        return jsonify(records(dataframe))

    @app.get("/api/summary")
    def get_summary():
        dataframe = selected()
        if dataframe.empty:
            fields = {f"average_{c}": None for c in SUMMARY_NUMERIC_COLUMNS}
            fields.update({f"max_{c}": None for c in ("temperature", "pm25", "co2")})
            return jsonify(source=app.config["DATA_SOURCE"], total_data=0, total_normal=0, total_anomaly=0, **fields)
        total_data = len(dataframe)
        total_normal = int((dataframe["anomaly_label"] == "Normal").sum())
        total_anomaly = int((dataframe["anomaly_label"] == "Anomaly").sum())

        return jsonify({
            "source": app.config["DATA_SOURCE"],
            "total_data": total_data,
            "total_normal": total_normal,
            "total_anomaly": total_anomaly,
            "average_temperature": round(float(dataframe["temperature"].mean()), 2),
            "average_humidity": round(float(dataframe["humidity"].mean()), 2),
            "average_pm25": round(float(dataframe["pm25"].mean()), 2),
            "average_co2": round(float(dataframe["co2"].mean()), 2),
            "average_noise": round(float(dataframe["noise"].mean()), 2),
            "max_temperature": round(float(dataframe["temperature"].max()), 2),
            "max_pm25": round(float(dataframe["pm25"].max()), 2),
            "max_co2": round(float(dataframe["co2"].max()), 2),
        })

    def window(dataframe, extra=()):
        allowed = {"start", "end", "limit", "condition", "label", *extra}
        if any(k not in allowed or len(request.args.getlist(k)) != 1 for k in request.args):
            raise ValueError("unknown or repeated filter")
        label = request.args.get("label")
        if request.endpoint == "get_anomaly_data":
            label = "Anomaly"
        if label is not None:
            if label not in CATEGORY_VALUES["anomaly_label"]:
                raise ValueError("label must be Normal or Anomaly")
            dataframe = dataframe[dataframe["anomaly_label"] == label]
        condition = request.args.get("condition")
        if condition is not None:
            if condition not in CATEGORY_VALUES["environment_condition"]:
                raise ValueError("unsupported environment condition")
            dataframe = dataframe[dataframe["environment_condition"] == condition]
        start, end = request.args.get("start"), request.args.get("end")
        for value in (start, end):
            if value is not None and date.fromisoformat(value).isoformat() != value:
                raise ValueError("dates must use YYYY-MM-DD")
        if start and end and start > end:
            raise ValueError("start must not follow end")
        if start:
            dataframe = dataframe[dataframe["timestamp"].str[:10] >= start]
        if end:
            dataframe = dataframe[dataframe["timestamp"].str[:10] <= end]
        if "limit" in request.args:
            raw = request.args["limit"]
            if not raw.isascii() or not raw.isdigit() or len(raw) > 5 or not 1 <= int(raw) <= 10000:
                raise ValueError("limit must be an integer from 1 to 10000")
            dataframe = dataframe.tail(int(raw))
        return dataframe

    def selected(extra=()):
        frame = read_dataset("ANOMALY_DATA_PATH", ANOMALY_COLUMNS)
        try:
            return window(frame, extra)
        except ValueError as exc:
            raise InvalidFilter(str(exc)) from exc

    class InvalidFilter(Exception):
        pass

    @app.errorhandler(InvalidFilter)
    def invalid_filter(error):
        return jsonify(error="invalid_filter", message=str(error)), 400

    def integer_option(key, default):
        text = request.args.get(key, str(default))
        if not text.isascii() or not text.isdigit() or len(text) > 5:
            raise InvalidFilter(f"invalid {key}")
        return int(text)

    @app.get("/api/analytics/<view>/<channel>")
    def channel_analysis(view, channel):
        if channel not in analytics.UNITS:
            raise InvalidFilter("unsupported channel")
        try:
            if view == "profile":
                return jsonify(analytics.profile(selected(), channel))
            if view == "hourly":
                return jsonify(analytics.buckets(selected(), channel, "hour"))
            if view == "daily":
                return jsonify(analytics.buckets(selected(), channel))
            if view == "diurnal":
                return jsonify(analytics.diurnal(selected(), channel))
            if view == "jumps":
                return jsonify(analytics.jumps(selected(), channel))
            if view == "contrast":
                return jsonify(analytics.contrast(selected(), channel))
            if view == "outliers":
                return jsonify(analytics.robust_outliers(selected(), channel))
            if view == "histogram":
                return jsonify(analytics.histogram(selected({"bins"}), channel, integer_option("bins", 10)))
            if view == "flatlines":
                return jsonify(analytics.flatlines(selected({"minimum"}), channel, integer_option("minimum", 6)))
            if view == "comparison":
                return jsonify(analytics.comparison(selected({"width"}), channel, integer_option("width", 6)))
            if view == "rolling":
                frame = selected({"width"})
                means = analytics.rolling(frame, channel, integer_option("width", 6))
                return jsonify([{"timestamp": stamp, "mean": value} for stamp, value in zip(frame["timestamp"], means)])
            if view == "exceedance":
                raw = request.args.get("threshold")
                if not raw or len(raw) > 32:
                    raise InvalidFilter("provide a numeric threshold")
                return jsonify(analytics.exceedance(selected({"threshold"}), channel, float(raw)))
        except (ValueError, OverflowError) as exc:
            raise InvalidFilter(str(exc)) from exc
        raise InvalidFilter("unsupported analysis")

    @app.get("/api/analytics/density")
    def density_analysis():
        frame = selected()
        return jsonify(analytics.density(frame))

    @app.get("/api/analytics/gaps")
    def gaps_analysis():
        frame = selected()
        return jsonify(analytics.gaps(frame))

    @app.get("/api/analytics/episodes")
    def episodes_analysis():
        frame = selected()
        return jsonify(analytics.episodes(frame))

    @app.get("/api/analytics/agreement")
    def agreement_analysis():
        frame = selected()
        return jsonify(analytics.agreement(frame))

    @app.get("/api/analytics/correlations")
    def correlations_analysis():
        frame = selected()
        return jsonify(analytics.correlations(frame))

    @app.get("/api/analytics/strongest")
    def strongest_analysis():
        frame = selected()
        return jsonify(analytics.strongest(frame))

    @app.get("/api/analytics")
    def analytics_catalog():
        return jsonify({
            "channels": analytics.UNITS,
            "filters": ["start", "end", "condition", "label", "limit"],
            "views": ["density", "gaps", "episodes", "agreement", "correlations", "strongest"],
            "by_channel": {
                "profile": [], "daily": [], "hourly": [], "diurnal": [], "jumps": [],
                "contrast": [], "outliers": [], "flatlines": ["minimum"], "histogram": ["bins"],
                "rolling": ["width"], "comparison": ["width"], "exceedance": ["threshold"]
            },
        })

    @app.get("/api/daily")
    def daily():
        frame = selected()
        days = []
        for day, group in frame.groupby(frame["timestamp"].str[:10]):
            count = int(group["anomaly_label"].eq("Anomaly").sum())
            days.append({"date": day, "samples": len(group), "anomalies": count,
                         "anomaly_percent": round(100 * count / len(group), 2),
                         "peak_pm25": float(group["pm25"].max())})
        return jsonify(days)

    @app.get("/api/anomaly")
    def get_anomaly_data():
        if request.args.get("label", "Anomaly") != "Anomaly":
            raise InvalidFilter("anomaly endpoint requires Anomaly")
        return jsonify(records(selected()))

    @app.get("/api/visualization")
    def get_visualization_data():
        dataframe = selected()
        selected_columns = [
            "timestamp",
            "temperature",
            "humidity",
            "pm25",
            "co2",
            "light",
            "noise",
            "status",
            "air_quality",
            "environment_condition",
            "anomaly_label",
        ]
        return jsonify(records(dataframe[selected_columns]))

    return app


app = create_app()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    app.run(
        host=os.getenv("FLASK_HOST", "127.0.0.1"),
        port=int(os.getenv("FLASK_PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1",
    )
