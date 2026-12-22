import json
import unittest

import pandas as pd

from backend import analytics as a


class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            "timestamp": ["2026-01-01 23:40:00", "2026-01-01 23:50:00",
                          "2026-01-02 00:00:00", "2026-01-02 00:20:00"],
            "temperature": [20, 22, 24, 30], "humidity": [80, 78, 76, 70],
            "pm25": [10, 20, 80, 80], "co2": [450, 500, 550, 600],
            "light": [30, 30, 30, 30], "noise": [45, 50, 40, 50],
            "anomaly_label": ["Normal", "Anomaly", "Anomaly", "Anomaly"],
            "environment_condition": ["Normal", "Warning", "Unsafe", "Warning"],
        }, index=[3, 5, 6, 9])

    def test_values(self):
        self.assertEqual(a.values(self.frame, "temperature").iloc[0], 20)
        with self.assertRaises(ValueError):
            a.values(self.frame, "timestamp")

    def test_times(self):
        self.assertEqual(a.times(self.frame).dt.hour.tolist(), [23, 23, 0, 0])

    def test_percentiles(self):
        self.assertEqual(a.percentiles(a.values(self.frame, "temperature"))["p50"], 23)

    def test_dispersion(self):
        self.assertEqual(a.dispersion(a.values(self.frame, "light")), {'span': 0, 'std': 0, 'iqr': 0})

    def test_extremes(self):
        self.assertEqual(a.extremes(self.frame,"pm25")["max"]["timestamp"], '2026-01-02 00:00:00')

    def test_slope(self):
        self.assertEqual(a.slope(self.frame,"temperature"), 15.085714)

    def test_change(self):
        self.assertEqual(a.change(pd.Series([0, 4])), {'delta': 4, 'percent': None})

    def test_profile(self):
        self.assertEqual(a.profile(self.frame,"temperature")["mean"], 24)

    def test_gaps(self):
        self.assertEqual(a.gaps(self.frame)[0]["skipped_slots"], 1)

    def test_density(self):
        self.assertEqual(a.density(self.frame)["density_pct"], 80)

    def test_segments(self):
        self.assertEqual(a.segments(self.frame)[0].shape[0], 3)

    def test_rolling(self):
        self.assertEqual(a.rolling(self.frame,"temperature",2), [None, 21, 23, None])

    def test_jumps(self):
        self.assertEqual(a.jumps(self.frame,"humidity",1)[0]["change"], -2)

    def test_flatlines(self):
        self.assertEqual(a.flatlines(self.frame,"light",2)[0]["samples"], 3)

    def test_episodes(self):
        self.assertEqual(a.episodes(self.frame)[0]["span_minutes"], 10)

    def test_agreement(self):
        self.assertEqual(a.agreement(self.frame)["Warning"]["Anomaly"], 2)

    def test_contrast(self):
        self.assertEqual(a.contrast(self.frame,"co2")["difference"], 100)

    def test_correlations(self):
        self.assertEqual(a.correlations(self.frame)["temperature"]["humidity"], -1)

    def test_strongest(self):
        self.assertEqual(a.strongest(self.frame)[0]["r"], -1)

    def test_buckets(self):
        self.assertEqual(a.buckets(self.frame,"temperature")[1]["mean"], 27)

    def test_diurnal(self):
        self.assertEqual(a.diurnal(self.frame,"co2")[0]["median"], 575)

    def test_comparison(self):
        self.assertEqual(a.comparison(self.frame,"temperature",2)["delta"], 6)

    def test_histogram(self):
        self.assertEqual(a.histogram(self.frame,"temperature",2)[0]["count"], 3)

    def test_exceedance(self):
        self.assertEqual(a.exceedance(self.frame,"temperature",22)["above_pct"], 50)

    def test_robust_outliers(self):
        self.assertEqual(a.robust_outliers(self.frame,"light"), [])

    def test_empty(self):
        empty = self.frame.iloc[:0]
        for channel in a.UNITS:
            json.dumps(a.profile(empty, channel), allow_nan=False)
            self.assertEqual(a.rolling(empty, channel), [])
            self.assertEqual(a.buckets(empty, channel), [])
        self.assertEqual(a.episodes(empty), [])
        self.assertEqual(a.strongest(empty), [])

    def test_irregular(self):
        with self.assertRaises(ValueError):
            a.times(self.frame.iloc[::-1])
        self.frame.loc[9,"timestamp"] = "2026-01-02 00:09:00"
        self.assertIsNone(a.density(self.frame)["density_pct"])

    def test_mad(self):
        self.frame["temperature"] = [20, 21, 22, 100]
        self.assertEqual(a.robust_outliers(self.frame,"temperature")[0]["value"], 100)
        self.assertEqual(a.robust_outliers(self.frame.iloc[:2],"temperature"), [])

    def test_runs(self):
        self.assertEqual(len(a.episodes(self.frame)), 2)
        self.assertEqual(a.exceedance(self.frame, "pm25", 80)["above"], 0)
        self.assertEqual(a.exceedance(self.frame, "pm25", 79)["above"], 2)

    def test_flatline_boundaries(self):
        self.assertEqual(a.flatlines(self.frame.iloc[:0], "light"), [])
        result = a.flatlines(self.frame, "light", 3)
        self.assertEqual(result, [{"first":"2026-01-01 23:40:00", "last":"2026-01-02 00:00:00",
                                   "samples":3, "value":30.0}])
        json.dumps(result, allow_nan=False)

    def test_rolling_after_gap(self):
        frame = self.frame.copy()
        frame["timestamp"] = ["2026-01-01 00:00:00", "2026-01-01 01:00:00",
                              "2026-01-01 01:10:00", "2026-01-01 01:20:00"]
        self.assertEqual(a.rolling(frame, "temperature", 3), [None, None, None, 25.3333])
        self.assertEqual(a.rolling(frame, "temperature", 12), [None] * 4)

    def test_browser_parity(self):
        import shutil
        import subprocess
        from pathlib import Path

        if not shutil.which("node"):
            self.skipTest("Node is required for frontend parity")
        script = """
            const r = require('./frontend/readings.js');
            const rows = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
            const series = r.moving(rows, 'temperature', 2);
            console.log(JSON.stringify({
                p95: r.quantile(rows, 'temperature', 0.95),
                days: r.daily(rows, 'temperature').map(d => d.mean),
                moving: series.map(d => d.temperature),
                events: r.episodes(rows).map(e => e.count)
            }));
        """
        result = subprocess.run(["node", "-e", script], input=self.frame.to_json(orient="records"),
                                cwd=Path(__file__).resolve().parents[1], text=True,
                                capture_output=True, check=True, timeout=15)
        actual = json.loads(result.stdout)
        self.assertAlmostEqual(actual["p95"], a.profile(self.frame, "temperature")["p95"])
        self.assertEqual(actual["days"], [d["mean"] for d in a.buckets(self.frame,"temperature")])
        self.assertEqual(actual["moving"], [v for v in a.rolling(self.frame,"temperature",2) if v is not None])
        self.assertEqual(actual["events"], [event["samples"] for event in a.episodes(self.frame)])
