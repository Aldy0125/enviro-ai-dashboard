import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.validate_datasets import validate_dataframes, validate_files


class DatasetIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = pd.read_csv(ROOT / "dataset" / "raw_data.csv")
        cls.clean = pd.read_csv(ROOT / "dataset" / "clean_data.csv")
        cls.anomaly = pd.read_csv(ROOT / "ai_model" / "anomaly_result.csv")

    def copies(self):
        return self.raw.copy(), self.clean.copy(), self.anomaly.copy()

    def test_committed_dataset_pipeline_is_consistent(self):
        self.assertEqual(validate_files(), [])

    def test_rejects_missing_required_columns(self):
        raw, clean, anomaly = self.copies()
        raw = raw.drop(columns=["temperature"])
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("raw: missing columns" in error for error in errors))

    def test_rejects_clean_rows_greater_than_raw(self):
        raw, clean, anomaly = self.copies()
        clean = pd.concat([clean, clean.iloc[[0]]], ignore_index=True)
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("row count cannot exceed raw" in error for error in errors))

    def test_rejects_anomaly_row_count_mismatch(self):
        raw, clean, anomaly = self.copies()
        anomaly = anomaly.iloc[:-1].copy()
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("row count must match clean" in error for error in errors))

    def test_rejects_missing_timestamp(self):
        raw, clean, anomaly = self.copies()
        clean.loc[0, "timestamp"] = None
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("timestamp contains" in error for error in errors))

    def test_rejects_inconsistent_derived_date(self):
        raw, clean, anomaly = self.copies()
        clean.loc[0, "date"] = "1999-01-01"
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("date values must match" in error for error in errors))

    def test_rejects_unsupported_environment_category(self):
        raw, clean, anomaly = self.copies()
        clean.loc[0, "environment_condition"] = "Critical"
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("unsupported category" in error for error in errors))

    def test_rejects_missing_categorical_values(self):
        raw, clean, anomaly = self.copies()
        clean.loc[0, "air_quality"] = None
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("air_quality contains an unsupported category" in error for error in errors))

    def test_rejects_anomaly_label_score_mismatch(self):
        raw, clean, anomaly = self.copies()
        anomaly.loc[0, "anomaly_label"] = (
            "Anomaly" if anomaly.loc[0, "anomaly_score"] == 1 else "Normal"
        )
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("inconsistent" in error for error in errors))

    def test_rejects_non_finite_sensor_values(self):
        raw, clean, anomaly = self.copies()
        raw.loc[0, "pm25"] = float("inf")
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertTrue(any("pm25 must contain finite numeric values" in error for error in errors))

    def test_malformed_hours(self):
        raw, clean, anomaly = self.copies()
        for value in [0.25, float("inf"), float("-inf"), -1, 24]:
            clean["hour"] = clean["hour"].astype(float)
            clean.loc[0, "hour"] = value
            self.assertTrue(any("hour values" in e for e in validate_dataframes(raw, clean, anomaly)))

    def test_ordering(self):
        raw, clean, anomaly = self.copies()
        clean.loc[1, "timestamp"] = clean.loc[0, "timestamp"]
        anomaly = anomaly.iloc[::-1]
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertIn("clean: duplicate sample timestamp", errors)
        self.assertIn("anomaly: timestamps must be chronological", errors)

    def test_dropped_rows(self):
        raw, clean, anomaly = self.copies()
        self.assertEqual(validate_dataframes(pd.concat([raw.iloc[:1], raw]), clean, anomaly), [])
        errors = validate_dataframes(raw, clean.iloc[1:], anomaly.iloc[1:])
        self.assertIn("clean: only duplicate raw records may be removed", errors)

    def test_feature_drift(self):
        raw, clean, anomaly = self.copies()
        anomaly.loc[2, "co2"] += 1
        anomaly.loc[0, "air_quality"] = "Poor"
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertIn("anomaly: co2 differs from clean input", errors)
        self.assertIn("anomaly: air_quality differs from clean input", errors)

    def test_raw_lineage(self):
        raw, clean, anomaly = self.copies()
        clean.loc[4, "temperature"] += 0.01
        clean.loc[0, "status"] = "Poor"
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertIn("clean: temperature differs from rounded raw records", errors)
        self.assertIn("clean: status changed during preprocessing", errors)

    def test_physical_ranges(self):
        raw, clean, anomaly = self.copies()
        raw.loc[0, "humidity"] = 101
        clean.loc[0, "pm25"] = -1
        errors = validate_dataframes(raw, clean, anomaly)
        self.assertIn("raw: humidity outside 0-100 percent", errors)
        self.assertIn("clean: negative pm25", errors)

    def test_margin(self):
        raw, clean, anomaly = self.copies()
        anomaly["decision_margin"] = anomaly["anomaly_score"] * 0.01
        self.assertEqual(validate_dataframes(raw, clean, anomaly), [])
        anomaly.loc[0, "decision_margin"] *= -1
        self.assertIn("anomaly: invalid or inconsistent decision margin", validate_dataframes(raw, clean, anomaly))


if __name__ == "__main__":
    unittest.main()
