import unittest

from ai_model import sensitivity as study


class SensitivityTests(unittest.TestCase):
    def test_grid(self):
        cases = list(study.scenarios())
        self.assertEqual(len(set(cases)), 144)
        self.assertEqual(len(cases), 144)
        self.assertEqual(set(study.RANGES), set(study.FEATURE_COLUMNS))

    def test_partial_shift(self):
        import pandas as pd
        base = pd.DataFrame(dict(light=[100.0], co2=[450.0]))
        low = study.shifted(base, ("light",), -50)
        self.assertEqual(low.light.tolist(), [75])
        self.assertEqual(low.co2.tolist(), [450])
        self.assertEqual(base.light.tolist(), [100])
        self.assertEqual(study.shifted(base, ("co2",), 100).co2.tolist(), [1500])
        with self.assertRaises(ValueError):
            study.shifted(base, ("light",), 101)

    def test_holdout(self):
        model, base = study.prepare(rows=100, trees=3)
        self.assertGreaterEqual(base.index.min(), 75)
        self.assertLessEqual(len(base), 25)
        self.assertEqual(list(base), list(study.FEATURE_COLUMNS))
        self.assertEqual(model.n_estimators, 3)

    def test_transition_accounting(self):
        result = study.paired([0, -1, 1, -1], [-1, 0, 1, -1])
        self.assertEqual(result, dict(samples=4, baseline=2, flagged=2, new_flags=1,
                                      cleared=1, mean_margin_change=0))
        with self.assertRaises(ValueError):
            study.paired([1], [])
        with self.assertRaises(ValueError):
            study.paired([1], [float("nan")])

    def test_batched_results(self):
        rows = list(study.evaluate(rows=80, trees=4))
        self.assertEqual(len(rows), 144)
        for row in rows:
            self.assertEqual(row["flagged"], row["baseline"] + row["new_flags"] - row["cleared"])
            self.assertLessEqual(row["flagged"], row["samples"])
