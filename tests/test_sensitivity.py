import unittest

from ai_model import sensitivity as study


class SensitivityTests(unittest.TestCase):
    def test_grid(self):
        cases = list(study.scenarios())
        self.assertEqual(len(set(cases)), 144)
        self.assertEqual(len(cases), 144)
        self.assertEqual(set(study.RANGES), set(study.FEATURE_COLUMNS))
