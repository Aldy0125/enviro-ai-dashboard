from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import sensor_report as r


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = r.load().head(30)

    def setUp(self):
        self.frame = self.data.copy()
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "test.csv"

    def test_csv(self):
        self.frame.drop(columns="temperature").to_csv(self.path, index=False)
        with self.assertRaises(ValueError):
            r.load(self.path)

    def test_bad_labels(self):
        self.frame.loc[0, "anomaly_label"] = "Unknown"
        with self.assertRaisesRegex(ValueError, "label"):
            r.validate(self.frame)

    def test_bad_humidity(self):
        self.frame.loc[0, "humidity"] = 120
        with self.assertRaisesRegex(ValueError, "humidity"):
            r.validate(self.frame)

    def test_select(self):
        self.assertEqual(len(r.select(r.load(), "2026-01-02","2026-01-02")), 144)

    def test_build(self):
        self.assertEqual(len(r.build(self.frame)["profiles"]), 6)

    def test_continuity(self):
        self.frame["temperature"] = 23
        result = r.build(self.frame.drop(index=10), ["temperature"])
        self.assertEqual(len(result["flatlines"]["temperature"]), 2)
        self.assertEqual(result["gaps"][0]["skipped_slots"], 1)

    def test_events(self):
        report = r.build(self.frame)
        self.assertEqual(sum(event["samples"] for event in report["episodes"]), report["flagged"])

    def test_correlations(self):
        result = r.build(self.frame, ["temperature", "humidity"])
        self.assertEqual(len(result["relationships"]), 1)
        self.assertEqual(r.build(self.frame, ["noise"])["relationships"], [])

    def test_days(self):
        daily = r.build(self.frame, ["noise"])["days"]["noise"]
        self.assertEqual(daily[0]["samples"], 30)

    def test_single_label(self):
        self.frame["anomaly_label"] = "Normal"
        result = r.build(self.frame)
        self.assertIsNone(result["contrast"]["humidity"]["difference"])

    def test_markdown(self):
        text = r.markdown(r.build(self.frame, ["pm25"]))
        self.assertIn("µg/m³", text)
        self.assertNotIn("| humidity |", text)

    def test_clean(self):
        self.frame["anomaly_label"] = "Normal"
        self.assertIn("No flagged samples", r.markdown(r.build(self.frame)))

    def test_daily_csv(self):
        self.assertEqual(len(r.daily_csv(r.build(self.frame)).splitlines()), 7)

    def test_quality(self):
        self.frame["light"] = 50
        out = r.quality_csv(r.build(self.frame.drop(index=7)))
        self.assertIn("irregular,", out)
        self.assertIn("constant,light", out)

    def cli(self, *args):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = r.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_select_cli(self):
        code, text, _ = self.cli("--start", "2026-01-07", "--channels", "co2", "--format", "json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text)["profiles"][0]["unit"], "ppm")

    def test_write(self):
        args = ("--output", str(self.path), "--format", "daily")
        self.assertEqual(self.cli(*args)[0], 0)
        self.assertEqual(self.cli(*args)[0], 2)
        self.assertTrue(self.path.read_text().startswith("day,channel"))

    def test_density(self):
        self.frame.drop(index=2).to_csv(self.path, index=False)
        code, output, err = self.cli("--input", str(self.path), "--min-density", "99")
        self.assertEqual(code, 1)
        self.assertIn("coverage", err)
        self.assertIn("29 samples", output)

    def test_agreement(self):
        frame = r.select(r.load(), "2026-01-02", "2026-01-03")
        agreement = r.build(frame)["agreement"]
        self.assertEqual(sum(sum(row.values()) for row in agreement.values()), 288)

    def test_bad_requests(self):
        for args in [("--channels", "light", "light"), ("--start", "2029-01-01"),
                     ("--start", "2026-01-03", "--end", "2026-01-01"), ("--min-density", "nan")]:
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args)[0], 2)

    def test_one(self):
        report = r.build(self.frame.iloc[:1])
        self.assertEqual(report["relationships"], [])
        self.assertIsNone(report["profiles"][0]["per_hour"])
        json.dumps(report, allow_nan=False)

    def test_end_to_end(self):
        from dataset.telemetry import prepare, save

        fixture = Path(__file__).parent / "fixtures/campus.jsonl"
        save(self.path, *prepare(fixture))
        report = r.build(r.load(self.path / "anomaly_result.csv"))
        self.assertEqual(report["coverage"]["density_pct"], 87.5)
        self.assertEqual(report["gaps"][0]["skipped_slots"], 1)
