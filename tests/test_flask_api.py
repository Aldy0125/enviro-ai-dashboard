import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app import app as default_app, create_app


class FlaskDashboardApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.raw_path = self.root / "raw.csv"
        self.clean_path = self.root / "clean.csv"
        self.anomaly_path = self.root / "anomaly.csv"

        raw = pd.DataFrame([
            {
                "timestamp": "2026-01-01 00:00:00",
                "temperature": 28.0,
                "humidity": 70.0,
                "pm25": 30.0,
                "co2": 500.0,
                "light": 400.0,
                "noise": 50.0,
                "status": "Good",
            },
            {
                "timestamp": "2026-01-01 00:10:00",
                "temperature": 40.0,
                "humidity": 90.0,
                "pm25": 120.0,
                "co2": 1200.0,
                "light": 350.0,
                "noise": 85.0,
                "status": "Poor",
            },
        ])
        clean = raw.assign(
            date=["2026-01-01", "2026-01-01"],
            hour=[0, 0],
            air_quality=["Good", "Poor"],
            environment_condition=["Normal", "Unsafe"],
        )
        anomaly = clean.assign(anomaly_label=["Normal", "Anomaly"])
        raw.to_csv(self.raw_path, index=False)
        clean.to_csv(self.clean_path, index=False)
        anomaly.to_csv(self.anomaly_path, index=False)

        self.app = create_app({
            "TESTING": True,
            "RAW_DATA_PATH": str(self.raw_path),
            "CLEAN_DATA_PATH": str(self.clean_path),
            "ANOMALY_DATA_PATH": str(self.anomaly_path),
            "CORS_ORIGINS": ["http://127.0.0.1:5500"],
        })
        self.client = self.app.test_client()

    def tearDown(self):
        self.temp.cleanup()

    def test_default_app_reads_committed_repository_datasets(self):
        client = default_app.test_client()
        summary = client.get("/api/summary")
        raw = client.get("/api/data/raw")
        clean = client.get("/api/data/clean")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(raw.status_code, 200)
        self.assertEqual(clean.status_code, 200)
        self.assertEqual(summary.get_json()["source"], "synthetic")
        self.assertEqual(summary.get_json()["total_data"], 1000)
        self.assertEqual(len(raw.get_json()), 1000)
        self.assertEqual(len(clean.get_json()), 1000)

    def test_health_endpoint_lists_dashboard_routes(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("/api/summary", response.get_json()["available_endpoints"])

    def test_raw_and_clean_data_endpoints_return_records(self):
        raw = self.client.get("/api/data/raw")
        clean = self.client.get("/api/data/clean")
        self.assertEqual(raw.status_code, 200)
        self.assertEqual(clean.status_code, 200)
        self.assertEqual(len(raw.get_json()), 2)
        self.assertIn("air_quality", clean.get_json()[0])

    def test_summary_returns_expected_aggregates(self):
        response = self.client.get("/api/summary")
        self.assertEqual(response.status_code, 200)
        summary = response.get_json()
        self.assertEqual(summary["total_data"], 2)
        self.assertEqual(summary["total_normal"], 1)
        self.assertEqual(summary["total_anomaly"], 1)
        self.assertEqual(summary["average_temperature"], 34.0)
        self.assertEqual(summary["average_pm25"], 75.0)
        self.assertEqual(summary["max_co2"], 1200.0)

    def test_anomaly_endpoint_returns_only_anomalies(self):
        response = self.client.get("/api/anomaly")
        self.assertEqual(response.status_code, 200)
        records = response.get_json()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["anomaly_label"], "Anomaly")

    def test_visualization_endpoint_returns_dashboard_columns(self):
        response = self.client.get("/api/visualization")
        self.assertEqual(response.status_code, 200)
        record = response.get_json()[0]
        self.assertEqual(
            set(record),
            {
                "timestamp", "temperature", "humidity", "pm25", "co2", "light",
                "noise", "status", "air_quality", "environment_condition", "anomaly_label",
            },
        )

    def test_missing_dataset_returns_json_503_instead_of_traceback(self):
        self.app.config["RAW_DATA_PATH"] = str(self.root / "missing.csv")
        response = self.client.get("/api/data/raw")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"], "dataset_unavailable")

    def test_empty_dataset_returns_json_503(self):
        self.raw_path.write_text("", encoding="utf-8")
        response = self.client.get("/api/data/raw")
        self.assertEqual(response.status_code, 503)

    def test_schema_mismatch_returns_json_503(self):
        pd.DataFrame([{"timestamp": "2026-01-01"}]).to_csv(self.raw_path, index=False)
        response = self.client.get("/api/data/raw")
        self.assertEqual(response.status_code, 503)

    def test_non_numeric_summary_data_returns_json_503(self):
        dataframe = pd.read_csv(self.anomaly_path)
        dataframe["temperature"] = dataframe["temperature"].astype(object)
        dataframe.loc[0, "temperature"] = "not-a-number"
        dataframe.to_csv(self.anomaly_path, index=False)
        response = self.client.get("/api/summary")
        self.assertEqual(response.status_code, 503)

    def test_cors_allows_configured_local_frontend_origin(self):
        response = self.client.get(
            "/api/summary",
            headers={"Origin": "http://127.0.0.1:5500"},
        )
        self.assertEqual(response.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:5500")

    def test_cors_does_not_reflect_unconfigured_origin(self):
        response = self.client.get(
            "/api/summary",
            headers={"Origin": "https://untrusted.example"},
        )
        self.assertIsNone(response.headers.get("Access-Control-Allow-Origin"))

    def test_out_of_range_sensor_readings_return_json_503(self):
        for path, endpoints in (
            (self.raw_path, ("/api/data/raw",)),
            (self.clean_path, ("/api/data/clean",)),
            (self.anomaly_path, ("/api/summary", "/api/visualization",
                                 "/api/analytics/profile/humidity")),
        ):
            original = pd.read_csv(path)
            for channel, invalid in (
                ("temperature", -273.16), ("humidity", -0.01),
                ("humidity", 100.01), ("pm25", -0.01),
                ("co2", -0.01), ("light", -0.01),
            ):
                frame = original.copy()
                frame.loc[0, channel] = invalid
                frame.to_csv(path, index=False)
                for endpoint in endpoints:
                    with self.subTest(endpoint=endpoint, channel=channel, invalid=invalid):
                        response = self.client.get(endpoint)
                        self.assertEqual(response.status_code, 503)
                        self.assertEqual(response.get_json()["error"], "dataset_unavailable")
            original.to_csv(path, index=False)

    def test_physical_sensor_boundaries_are_accepted(self):
        for path, endpoint in (
            (self.raw_path, "/api/data/raw"),
            (self.clean_path, "/api/data/clean"),
            (self.anomaly_path, "/api/visualization"),
        ):
            frame = pd.read_csv(path)
            frame.loc[0, ["temperature", "humidity", "pm25", "co2", "light"]] = [
                -273.15, 0, 0, 0, 0,
            ]
            frame.loc[1, "humidity"] = 100
            frame.to_csv(path, index=False)
            with self.subTest(endpoint=endpoint):
                response = self.client.get(endpoint)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json()[0]["temperature"], -273.15)
                self.assertEqual(response.get_json()[1]["humidity"], 100)

    def test_invalid_light(self):
        frame = pd.read_csv(self.anomaly_path)
        frame.loc[0, "light"] = float("inf")
        frame.to_csv(self.anomaly_path, index=False)
        self.assertEqual(self.client.get("/api/visualization").status_code, 503)

    def test_bad_label(self):
        frame = pd.read_csv(self.anomaly_path)
        frame.loc[0, "anomaly_label"] = "Maybe"
        frame.to_csv(self.anomaly_path, index=False)
        self.assertEqual(self.client.get("/api/summary").status_code, 503)

    def test_invalid_dataset_categories_return_json_503(self):
        for path, columns, endpoints in (
            (self.raw_path, ("status",), ("/api/data/raw",)),
            (self.clean_path, ("status", "air_quality", "environment_condition"),
             ("/api/data/clean",)),
            (self.anomaly_path, ("status", "air_quality", "environment_condition"),
             ("/api/visualization", "/api/summary?condition=Normal",
              "/api/analytics/agreement")),
        ):
            original = pd.read_csv(path)
            for column in columns:
                for invalid in ("Unknown", None):
                    frame = original.copy()
                    frame.loc[0, column] = invalid
                    frame.to_csv(path, index=False)
                    for endpoint in endpoints:
                        with self.subTest(path=path.name, column=column, invalid=invalid,
                                          endpoint=endpoint):
                            response = self.client.get(endpoint)
                            self.assertEqual(response.status_code, 503, endpoint)
                            self.assertEqual(response.get_json()["error"], "dataset_unavailable")
            original.to_csv(path, index=False)

    def test_valid_dataset_categories_include_intermediate_levels(self):
        frame = pd.read_csv(self.anomaly_path)
        frame.loc[0, ["status", "air_quality", "environment_condition"]] = [
            "Moderate", "Moderate", "Warning",
        ]
        frame.to_csv(self.anomaly_path, index=False)
        response = self.client.get("/api/analytics/agreement")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["Warning"]["Normal"], 1)
        self.assertEqual(sum(sum(row.values()) for row in response.get_json().values()), 2)

    def test_bad_timestamp(self):
        frame = pd.read_csv(self.anomaly_path)
        frame.loc[0, "timestamp"] = "2026-02-30 00:00:00"
        frame.to_csv(self.anomaly_path, index=False)
        self.assertEqual(self.client.get("/api/visualization").status_code, 503)

    def test_parseable_timestamps_are_normalized_in_dataset_responses(self):
        expected = ["2026-01-01 00:00:00", "2026-01-01 00:10:00"]
        for path, endpoint in (
            (self.raw_path, "/api/data/raw"),
            (self.clean_path, "/api/data/clean"),
            (self.anomaly_path, "/api/visualization"),
        ):
            with self.subTest(endpoint=endpoint):
                frame = pd.read_csv(path)
                frame["timestamp"] = ["2026-1-1 0:00:00", "2026-01-01 00:10:00"]
                frame.to_csv(path, index=False)
                response = self.client.get(endpoint)
                self.assertEqual(response.status_code, 200)
                self.assertEqual([row["timestamp"] for row in response.get_json()], expected)
                # Normalization is in memory; the source capture is preserved.
                self.assertEqual(pd.read_csv(path).iloc[0]["timestamp"], "2026-1-1 0:00:00")

    def test_nonpadded_timestamps_do_not_split_calendar_buckets(self):
        frame = pd.read_csv(self.anomaly_path)
        frame.loc[0, "timestamp"] = "2026-1-1 0:00:00"
        frame.to_csv(self.anomaly_path, index=False)
        query = "?start=2026-01-01&end=2026-01-01"
        summary = self.client.get("/api/summary" + query)
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.get_json()["total_data"], 2)
        daily = self.client.get("/api/daily").get_json()
        self.assertEqual(daily, [
            {"date": "2026-01-01", "samples": 2, "anomalies": 1,
             "anomaly_percent": 50, "peak_pm25": 120},
        ])
        hourly = self.client.get("/api/analytics/hourly/temperature").get_json()
        self.assertEqual(hourly, [
            {"period": "2026-01-01 00", "samples": 2, "low": 28,
             "high": 40, "mean": 34},
        ])

    def test_limit(self):
        rows = self.client.get("/api/visualization?limit=1").get_json()
        self.assertEqual([r["temperature"] for r in rows], [40])
        for invalid in ("0", "1.5", "10001", "-1", ""):
            self.assertEqual(self.client.get("/api/visualization?limit=" + invalid).status_code, 400)

    def test_label(self):
        rows = self.client.get("/api/visualization?label=Normal&limit=1").get_json()
        self.assertEqual([r["temperature"] for r in rows], [28])
        self.assertEqual(self.client.get("/api/visualization?label=bad").status_code, 400)

    def test_condition(self):
        rows = self.client.get("/api/visualization?label=Normal&condition=Unsafe").get_json()
        self.assertEqual(rows, [])
        self.assertEqual(self.client.get("/api/visualization?condition=Warning").get_json(), [])

    def test_dates(self):
        url = "/api/visualization?"
        self.assertEqual(len(self.client.get(url + "start=2026-01-01&end=2026-01-01").get_json()), 2)
        self.assertEqual(self.client.get(url + "start=2026-01-02").get_json(), [])
        for query in ("start=bad", "end=2026-02-30", "start=2026-01-02&end=2026-01-01"):
            self.assertEqual(self.client.get(url + query).status_code, 400)

    def test_unknown(self):
        for query in ("foo=1", "limit=1&limit=2"):
            res = self.client.get("/api/visualization?" + query)
            self.assertEqual(res.get_json()["error"], "invalid_filter")

    def test_recent_anomalies(self):
        frame = pd.read_csv(self.anomaly_path)
        frame["anomaly_label"] = ["Anomaly", "Normal"]
        frame.to_csv(self.anomaly_path, index=False)
        rows = self.client.get("/api/anomaly?limit=1").get_json()
        self.assertEqual(rows[0]["temperature"], 28)
        self.assertEqual(self.client.get("/api/anomaly?label=Normal").status_code, 400)

    def test_empty_summary(self):
        empty = self.client.get("/api/summary?start=2027-01-01").get_json()
        self.assertEqual(empty["total_data"], 0)
        self.assertIsNone(empty["average_pm25"])
        self.assertEqual(self.client.get("/api/summary?limit=1").get_json()["average_temperature"], 40)

    def test_daily(self):
        self.assertEqual(self.client.get("/api/daily").get_json(), [
            {"date": "2026-01-01", "samples": 2, "anomalies": 1, "anomaly_percent": 50, "peak_pm25": 120}
        ])
        self.assertEqual(self.client.get("/api/daily?start=2027-01-01").get_json(), [])

    def test_bundle_paths(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {"ENVIRO_DATA_DIR": str(self.root)}):
            app = create_app()
            self.assertEqual(Path(app.config["RAW_DATA_PATH"]), self.root / "raw_data.csv")
            self.assertEqual(app.test_client().get("/api/summary").status_code, 503)

    def test_bundle_end_to_end(self):
        from unittest.mock import patch
        from dataset.telemetry import prepare, save

        folder = self.root / "import"
        save(folder, *prepare(ROOT / "tests/fixtures/campus.jsonl"))
        with patch.dict("os.environ", {"ENVIRO_DATA_DIR": str(folder)}):
            client = create_app().test_client()
        self.assertEqual(client.get("/api/summary").get_json()["source"], "imported")
        self.assertEqual(client.get("/api/summary").get_json()["total_data"], 7)
        self.assertEqual(client.get("/api/daily").get_json()[0]["samples"], 7)
        self.assertEqual(len(client.get("/api/visualization?condition=Unsafe").get_json()), 2)

    def test_profile(self):
        response = self.client.get("/api/analytics/profile/temperature?label=Anomaly")
        self.assertEqual(response.get_json()["mean"], 40)
        self.assertEqual(self.client.get("/api/analytics/profile/status").status_code, 400)

    def test_hours(self):
        result = self.client.get("/api/analytics/hourly/co2").get_json()
        self.assertEqual(result[0]["samples"], 2)
        self.assertEqual(result[0]["mean"], 850)

    def test_analysis_daily(self):
        path = "/api/analytics/daily/temperature"
        result = self.client.get(path).get_json()
        self.assertEqual((result[0]["high"], result[0]["low"]), (40, 28))

    def test_analysis_diurnal(self):
        path = "/api/analytics/diurnal/temperature"
        result = self.client.get(path).get_json()
        self.assertEqual(result, [{"hour":0, "median":34, "samples":2}])

    def test_analysis_jumps(self):
        path = "/api/analytics/jumps/temperature"
        result = self.client.get(path).get_json()
        self.assertEqual(result[0]["change"], 12)
        self.assertEqual(self.client.get(path+"?label=Normal").get_json(), [])

    def test_analysis_contrast(self):
        path = "/api/analytics/contrast/temperature"
        result = self.client.get(path).get_json()
        self.assertEqual(result["difference"], 12)
        self.assertIsNone(self.client.get(path+"?label=Normal").get_json()["difference"])

    def test_analysis_outliers(self):
        path = "/api/analytics/outliers/temperature"
        result = self.client.get(path).get_json()
        self.assertEqual(result, [])
        self.assertIsInstance(default_app.test_client().get(path).get_json(), list)

    def test_analysis_histogram(self):
        path = "/api/analytics/histogram/temperature"
        result = self.client.get(path).get_json()
        self.assertEqual(sum(row["count"] for row in result), 2)
        for query in ("bins=0", "bins=2&bins=3", "bins=41", "bins=2.5"):
            self.assertEqual(self.client.get(path+"?"+query).status_code, 400)

    def test_analysis_flatlines(self):
        path = "/api/analytics/flatlines/temperature"
        result = self.client.get(path).get_json()
        self.assertEqual(result, [])
        self.assertEqual(self.client.get(path+"?minimum=1").status_code, 400)

    def test_analysis_comparison(self):
        path = "/api/analytics/comparison/temperature?width=1"
        result = self.client.get(path).get_json()
        self.assertEqual(result["delta"], 12)
        self.assertEqual(self.client.get(path.replace("=1","=2")).status_code, 400)

    def test_analysis_rolling(self):
        path = "/api/analytics/rolling/temperature?width=2"
        result = self.client.get(path).get_json()
        self.assertEqual([r["mean"] for r in result], [None, 34])

    def test_analysis_exceedance(self):
        path = "/api/analytics/exceedance/temperature?threshold=28"
        result = self.client.get(path).get_json()
        self.assertEqual(result["above"], 1)
        for query in ("", "?threshold=inf", "?threshold=nan"):
            self.assertEqual(self.client.get(path.split("?")[0]+query).status_code, 400)

    def test_analysis_density(self):
        path = "/api/analytics/density"
        result = self.client.get(path).get_json()
        self.assertEqual(result["density_pct"], 100)
        self.assertIsNone(self.client.get(path+"?start=2030-01-01").get_json()["density_pct"])

    def test_analysis_gaps(self):
        path = "/api/analytics/gaps"
        result = self.client.get(path).get_json()
        self.assertEqual(result, [])
        frame = pd.read_csv(self.anomaly_path)
        frame.loc[1, "timestamp"] = "2026-01-01 01:00:00"
        frame.to_csv(self.anomaly_path, index=False)
        self.assertEqual(self.client.get(path).get_json()[0]["skipped_slots"], 5)

    def test_analysis_episodes(self):
        path = "/api/analytics/episodes"
        result = self.client.get(path).get_json()
        self.assertEqual(result[0]["span_minutes"], 0)
        self.assertEqual(result[0]["peak_pm25"], 120)

    def test_analysis_agreement(self):
        path = "/api/analytics/agreement"
        result = self.client.get(path).get_json()
        self.assertEqual(result["Unsafe"]["Anomaly"], 1)
        self.assertEqual(result["Warning"]["Normal"], 0)

    def test_analysis_correlations(self):
        path = "/api/analytics/correlations"
        result = self.client.get(path).get_json()
        self.assertIsNone(result["temperature"]["co2"])
        self.assertEqual(len(result), 6)

    def test_analysis_strongest(self):
        path = "/api/analytics/strongest"
        result = self.client.get(path).get_json()
        self.assertEqual(result, [])
        self.assertEqual(len(default_app.test_client().get(path).get_json()), 15)

    def test_catalog(self):
        catalog = self.client.get("/api/analytics").get_json()
        self.assertIn("humidity", catalog["channels"])
        self.assertEqual(catalog["by_channel"]["exceedance"], ["threshold"])
        self.assertIn("/api/analytics", self.client.get("/").get_json()["available_endpoints"])

    def test_all_views(self):
        catalog = self.client.get("/api/analytics").get_json()
        client = default_app.test_client()
        for view in catalog["views"]:
            with self.subTest(view=view):
                self.assertEqual(client.get(f"/api/analytics/{view}?limit=20").status_code, 200)
        for view in catalog["by_channel"]:
            with self.subTest(view=view):
                url = f"/api/analytics/{view}/pm25?limit=20"
                if view == "exceedance":
                    url += "&threshold=35"
                self.assertEqual(client.get(url).status_code, 200)

    def test_options(self):
        for suffix in ["profile/temperature?bins=4", "rolling/noise?width=1",
                       "unknown/co2", "histogram/light?width=3", "density?minimum=30"]:
            with self.subTest(suffix=suffix):
                response = self.client.get("/api/analytics/" + suffix)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.get_json()["error"], "invalid_filter")


if __name__ == "__main__":
    unittest.main()
