import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dataset.generate_dataset import generate_dataset
from dataset.preprocess_data import (
    air_quality_category,
    environment_condition,
    preprocess_dataframe,
)


class DatasetGenerationTests(unittest.TestCase):
    def test_generation_is_deterministic_for_same_seed(self):
        first = generate_dataset(num_rows=120, seed=7)
        second = generate_dataset(num_rows=120, seed=7)
        pd.testing.assert_frame_equal(first, second)

    def test_default_generation_matches_committed_raw_dataset(self):
        generated = generate_dataset()
        existing = pd.read_csv(ROOT / "dataset" / "raw_data.csv", parse_dates=["timestamp"])
        pd.testing.assert_frame_equal(generated, existing, check_dtype=False)

    def test_generation_rejects_non_positive_row_count(self):
        for value in (0, -1, 1.5, True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                generate_dataset(num_rows=value)

    def test_generation_uses_expected_schema_and_bounds(self):
        dataframe = generate_dataset(num_rows=200, seed=123)
        self.assertEqual(len(dataframe), 200)
        self.assertEqual(
            list(dataframe.columns),
            ["timestamp", "temperature", "humidity", "pm25", "co2", "light", "noise", "status"],
        )
        self.assertTrue(dataframe["temperature"].between(20, 45).all())
        self.assertTrue(dataframe["humidity"].between(35, 100).all())
        self.assertTrue(set(dataframe["status"]).issubset({"Good", "Moderate", "Poor"}))


class DatasetPreprocessingTests(unittest.TestCase):
    def test_preprocessing_reproduces_committed_clean_dataset(self):
        raw = pd.read_csv(ROOT / "dataset" / "raw_data.csv")
        processed = preprocess_dataframe(raw)
        expected = pd.read_csv(ROOT / "dataset" / "clean_data.csv")
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "clean.csv"
            processed.to_csv(output, index=False)
            actual = pd.read_csv(output)
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False)

    def test_missing_numeric_value_is_filled_with_column_mean(self):
        raw = pd.DataFrame([
            {
                "timestamp": "2026-01-01 00:00:00",
                "temperature": 20.0, "humidity": 50.0, "pm25": 20.0,
                "co2": 400.0, "light": 300.0, "noise": 40.0, "status": "Good",
            },
            {
                "timestamp": "2026-01-01 00:10:00",
                "temperature": None, "humidity": 70.0, "pm25": 40.0,
                "co2": 600.0, "light": 500.0, "noise": 60.0, "status": "Good",
            },
        ])
        processed = preprocess_dataframe(raw)
        self.assertEqual(processed.loc[1, "temperature"], 20.0)
        self.assertFalse(processed[list(("temperature", "humidity", "pm25", "co2", "light", "noise"))].isna().any().any())

    def test_duplicate_records_are_removed(self):
        raw = pd.DataFrame([
            {
                "timestamp": "2026-01-01 00:00:00",
                "temperature": 28, "humidity": 70, "pm25": 30,
                "co2": 500, "light": 400, "noise": 50, "status": "Good",
            },
        ])
        processed = preprocess_dataframe(pd.concat([raw, raw], ignore_index=True))
        self.assertEqual(len(processed), 1)

    def test_missing_columns_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Missing required columns"):
            preprocess_dataframe(pd.DataFrame({"timestamp": ["2026-01-01"]}))

    def test_missing_timestamp_is_rejected(self):
        raw = pd.read_csv(ROOT / "dataset" / "raw_data.csv").head(2)
        raw.loc[0, "timestamp"] = None
        with self.assertRaisesRegex(ValueError, "timestamp contains"):
            preprocess_dataframe(raw)

    def test_all_missing_numeric_column_is_rejected(self):
        raw = pd.read_csv(ROOT / "dataset" / "raw_data.csv").head(2)
        raw["temperature"] = None
        with self.assertRaisesRegex(ValueError, "no usable numeric values"):
            preprocess_dataframe(raw)

    def test_category_boundaries(self):
        self.assertEqual(air_quality_category(35), "Good")
        self.assertEqual(air_quality_category(35.01), "Moderate")
        self.assertEqual(air_quality_category(75), "Moderate")
        self.assertEqual(air_quality_category(75.01), "Poor")

        normal = pd.Series({"pm25": 20, "co2": 500, "temperature": 25, "noise": 50})
        warning = pd.Series({"pm25": 60, "co2": 500, "temperature": 25, "noise": 50})
        unsafe = pd.Series({"pm25": 120, "co2": 1200, "temperature": 40, "noise": 85})
        self.assertEqual(environment_condition(normal), "Normal")
        self.assertEqual(environment_condition(warning), "Warning")
        self.assertEqual(environment_condition(unsafe), "Unsafe")

    def test_derived_categories_match_rounded_measurements(self):
        base = {
            "timestamp": "2026-01-01 00:00:00", "temperature": 25,
            "humidity": 60, "pm25": 20, "co2": 500, "light": 300,
            "noise": 50, "status": "Good",
        }
        cases = [
            ("pm25", 35.004, "Good", "Normal"),
            ("pm25", 35.006, "Moderate", "Normal"),
            ("pm25", 50.004, "Moderate", "Normal"),
            ("pm25", 75.004, "Moderate", "Warning"),
            ("pm25", 100.004, "Poor", "Warning"),
            ("pm25", 100.006, "Poor", "Unsafe"),
            ("co2", 800.004, "Good", "Normal"),
            ("co2", 1000.004, "Good", "Warning"),
            ("temperature", 33.004, "Good", "Normal"),
            ("temperature", 38.004, "Good", "Warning"),
            ("noise", 65.004, "Good", "Normal"),
            ("noise", 80.004, "Good", "Warning"),
        ]
        for field, value, air_quality, condition in cases:
            with self.subTest(field=field, value=value):
                raw = pd.DataFrame([{**base, field: value}])
                row = preprocess_dataframe(raw).iloc[0]
                self.assertEqual(row["air_quality"], air_quality)
                self.assertEqual(row["environment_condition"], condition)
                self.assertEqual(row["status"], "Good")

    def test_imputed_values_are_classified_at_saved_precision(self):
        raw = generate_dataset(num_rows=2)
        raw["pm25"] = [35.004, None]
        processed = preprocess_dataframe(raw)
        self.assertEqual(processed["pm25"].tolist(), [35.0, 35.0])
        self.assertEqual(processed["air_quality"].tolist(), ["Good", "Good"])

    def test_infinite_readings(self):
        raw = generate_dataset(num_rows=10)
        raw.loc[0, "co2"] = float("inf")
        with self.assertRaisesRegex(ValueError, "infinite"):
            preprocess_dataframe(raw)

    def test_sensor_status(self):
        raw = generate_dataset(num_rows=5)
        raw.loc[0, "status"] = None
        with self.assertRaisesRegex(ValueError, "sensor status"):
            preprocess_dataframe(raw)


if __name__ == "__main__":
    unittest.main()
