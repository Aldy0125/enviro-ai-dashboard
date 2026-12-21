import unittest

import numpy as np
import pandas as pd

from ai_model import evaluate
from dataset.generate_dataset import generate_dataset, generate_labeled_dataset


class EvaluationTests(unittest.TestCase):
    def test_truth(self):
        frame, truth = generate_labeled_dataset(100, 10)
        self.assertEqual(truth.sum(), 5)
        self.assertEqual(truth.dtype, np.dtype(bool))
        self.assertNotIn("injected", frame)
        pd.testing.assert_frame_equal(frame, generate_dataset(100, 10))

    def test_simulation_inputs(self):
        from datetime import datetime, timezone
        for seed in (-1, True, 2**32):
            with self.assertRaises(ValueError):
                generate_dataset(20, seed)
        with self.assertRaises(ValueError):
            generate_dataset(20, start_time=datetime.now(timezone.utc))

    def test_split(self):
        train, test, truth = evaluate.split(201, 7)
        self.assertEqual((len(train), len(test), len(truth)), (150, 51, 51))
        self.assertLess(train.timestamp.max(), test.timestamp.min())

    def test_confusion(self):
        counts = evaluate.confusion([True, True, False, False], [True, False, True, False])
        self.assertEqual(counts, {"tp": 1, "tn": 1, "fp": 1, "fn": 1})
        with self.assertRaises(ValueError):
            evaluate.confusion([True], [False, True])

    def test_rates(self):
        result = evaluate.metrics([True, False], [False, False])
        self.assertIsNone(result["precision"])
        self.assertEqual(result["recall"], 0)
        self.assertIsNone(evaluate.metrics([False], [False])["f1"])

    def test_false_alarm_rate(self):
        result = evaluate.metrics([False, False, True], [False, True, True])
        self.assertEqual(result["false_alarm_rate"], 0.5)
        self.assertEqual(result["flagged_rate"], 0.666667)
        self.assertEqual(result["specificity"], 0.5)

    def test_ranking(self):
        self.assertEqual(evaluate.ranking([True, False], [-0.1, 0.3])["roc_auc"], 1)
        self.assertEqual(evaluate.ranking([True, False], [0.5, 0.1])["roc_auc"], 0)
        self.assertIsNone(evaluate.ranking([False], [0.1])["average_precision"])

    def test_delay(self):
        result = evaluate.episodes([True, True, False, True], [False, True, True, False])
        self.assertEqual(result["event_recall"], 0.5)
        self.assertEqual(result["mean_delay_samples"], 1)

    def test_mistakes(self):
        rows = generate_dataset(3)
        errors = evaluate.mistakes(rows, [False, True, True], [-0.05, 0.2, -0.1])
        self.assertEqual([r["kind"] for r in errors], ["miss", "false_alarm"])
        self.assertEqual(len(evaluate.mistakes(rows, [False]*3, [-1]*3, 1)), 1)

    def test_experiment(self):
        result = evaluate.experiment(200, seed=10, trees=5)
        self.assertEqual(result["test_rows"], 50)
        self.assertLess(result["train_end"], result["test_start"])
        self.assertEqual(sum(result["metrics"][k] for k in ("tp", "tn", "fp", "fn")), 50)

    def test_baseline(self):
        result = evaluate.experiment(200, seed=12, trees=4)
        _, test, truth = evaluate.split(200, 12)
        expected = evaluate.metrics(truth, test["status"].eq("Poor").to_numpy())
        self.assertEqual(result["poor_status_baseline"], expected)

    def test_aggregate(self):
        run = evaluate.experiment(80, trees=2)
        run["metrics"]["precision"] = None
        self.assertEqual(evaluate.aggregate([run])["precision"], {"valid_runs": 0, "mean": None, "std": None})

    def test_repeat(self):
        a = evaluate.benchmark([1, 2], num_rows=100, trees=3)
        self.assertEqual(a, evaluate.benchmark([1, 2], num_rows=100, trees=3))
        with self.assertRaises(ValueError):
            evaluate.benchmark([1, 1])

    def test_display(self):
        text = evaluate.display(evaluate.benchmark([1], num_rows=100, trees=4))
        self.assertIn("1 | 75 | 25", text)
        self.assertIn("false_alarm_rate", text)

    def test_cli(self):
        from contextlib import redirect_stdout
        from io import StringIO
        import json

        with redirect_stdout(StringIO()) as out:
            self.assertEqual(evaluate.main(["--rows", "100", "--trees", "5", "--json"]), 0)
        self.assertEqual(json.loads(out.getvalue())["source"], "synthetic")

    def test_strength(self):
        full, truth = generate_labeled_dataset(200, 42)
        mild, labels = generate_labeled_dataset(200, 42, strength=0.2)
        np.testing.assert_array_equal(labels, truth)
        pd.testing.assert_frame_equal(full[~labels], mild[~labels])
        self.assertTrue((full.loc[truth, "pm25"] > mild.loc[truth, "pm25"]).all())

    def test_scale(self):
        result = evaluate.experiment(150, seed=3, trees=6, strength=0.25)
        self.assertEqual(result["strength"], 0.25)
        for strength in (0, -1, 2, float("nan")):
            with self.assertRaises(ValueError):
                evaluate.split(100, 1, strength=strength)

    def test_paired(self):
        result = evaluate.paired([7, 9], 0.25, num_rows=200, trees=4)
        for a, b in zip(result["full"]["runs"], result["scaled"]["runs"]):
            self.assertEqual(a["seed"], b["seed"])
            self.assertEqual(a["metrics"]["prevalence"], b["metrics"]["prevalence"])
        self.assertEqual(result["scaled_minus_full"]["false_alarm_rate"]["pairs"], 2)

    def test_compare_cli(self):
        from contextlib import redirect_stdout
        from io import StringIO

        with redirect_stdout(StringIO()) as out:
            self.assertEqual(evaluate.main(["--paired", "--strength", "0.2", "--trees", "4"]), 0)
        self.assertIn("Scaled minus full", out.getvalue())

    def test_no_future_training(self):
        from unittest.mock import patch

        with patch.object(evaluate, "train_anomaly_model", wraps=evaluate.train_anomaly_model) as fit:
            result = evaluate.experiment(200, trees=5)
        frame = fit.call_args.args[0]
        self.assertEqual(len(frame), 150)
        self.assertEqual(frame.timestamp.max().isoformat(), result["train_end"])
        self.assertNotIn("injected", frame)
        self.assertNotIn("status", evaluate.FEATURE_COLUMNS)

    def test_edge_cases(self):
        for fraction in (0, 1, float("nan")):
            with self.assertRaises(ValueError):
                evaluate.split(200, 42, fraction)
        for margins in ([float("nan")], [float("inf")], []):
            with self.assertRaises(ValueError):
                evaluate.ranking([True], margins)
        self.assertIsNone(evaluate.episodes([False], [True])["event_recall"])
        self.assertIsNone(evaluate.metrics([True], [False])["false_alarm_rate"])
