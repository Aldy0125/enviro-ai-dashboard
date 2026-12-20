import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_model import train_anomaly_model as training
from dataset.generate_dataset import generate_dataset


class AnomalyModelTests(unittest.TestCase):
    def setUp(self):
        self.dataframe = generate_dataset(num_rows=120, seed=19)

    def test_training_returns_predictions_and_labels(self):
        result, model = training.train_anomaly_model(
            self.dataframe,
            contamination=0.05,
            random_state=42,
            n_estimators=30,
        )
        self.assertEqual(len(result), len(self.dataframe))
        self.assertEqual(set(result["anomaly_score"].unique()), {-1, 1})
        self.assertEqual(set(result["anomaly_label"].unique()), {"Normal", "Anomaly"})
        self.assertTrue(hasattr(model, "estimators_"))

    def test_training_is_reproducible_for_fixed_seed(self):
        first, _ = training.train_anomaly_model(self.dataframe, n_estimators=25, random_state=13)
        second, _ = training.train_anomaly_model(self.dataframe, n_estimators=25, random_state=13)
        self.assertListEqual(first["anomaly_score"].tolist(), second["anomaly_score"].tolist())

    def test_invalid_contamination_is_rejected(self):
        for value in (0, -0.1, 0.6):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "contamination"):
                training.train_anomaly_model(self.dataframe, contamination=value)

    def test_missing_feature_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Missing model features"):
            training.train_anomaly_model(self.dataframe.drop(columns=["pm25"]))

    def test_non_numeric_or_infinite_feature_is_rejected(self):
        invalid = self.dataframe.copy()
        invalid["temperature"] = invalid["temperature"].astype(object)
        invalid.loc[0, "temperature"] = "unknown"
        with self.assertRaisesRegex(ValueError, "finite numeric values"):
            training.train_anomaly_model(invalid)

        invalid = self.dataframe.copy()
        invalid.loc[0, "temperature"] = float("inf")
        with self.assertRaisesRegex(ValueError, "finite numeric values"):
            training.train_anomaly_model(invalid)

    def test_training_requires_at_least_two_rows(self):
        with self.assertRaisesRegex(ValueError, "at least two records"):
            training.train_anomaly_model(self.dataframe.head(1))

    def test_main_writes_model_and_result_independent_of_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clean_path = root / "input" / "clean_data.csv"
            output_path = root / "output" / "anomaly_result.csv"
            model_path = root / "output" / "model.pkl"
            clean_path.parent.mkdir()
            self.dataframe.to_csv(clean_path, index=False)

            with (
                patch.object(training, "CLEAN_DATA_PATH", clean_path),
                patch.object(training, "OUTPUT_DATA_PATH", output_path),
                patch.object(training, "MODEL_PATH", model_path),
                patch("sys.argv", ["train_anomaly_model", "--estimators", "10"]),
            ):
                self.assertEqual(training.main(), 0)

            self.assertTrue(output_path.is_file())
            self.assertTrue(model_path.is_file())
            self.assertEqual(len(pd.read_csv(output_path)), len(self.dataframe))
            self.assertTrue(hasattr(joblib.load(model_path), "estimators_"))

    def test_invalid_training_parameters(self):
        for params in ({"random_state": -1}, {"random_state": 2**32}, {"contamination": "auto"}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                training.train_anomaly_model(pd.DataFrame(), **params)

    def test_decision_margin_direction(self):
        frame = pd.read_csv(ROOT / "dataset" / "clean_data.csv").head(100)
        frame_copy = frame.copy()
        result, _ = training.train_anomaly_model(frame, n_estimators=10)
        self.assertTrue((result.decision_margin.lt(0) == result.anomaly_label.eq("Anomaly")).all())
        pd.testing.assert_frame_equal(frame, frame_copy)


if __name__ == "__main__":
    unittest.main()
