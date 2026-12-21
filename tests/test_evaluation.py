import unittest

import numpy as np
import pandas as pd

from dataset.generate_dataset import generate_dataset, generate_labeled_dataset


class EvaluationTests(unittest.TestCase):
    def test_truth(self):
        frame, truth = generate_labeled_dataset(100, 10)
        self.assertEqual(truth.sum(), 5)
        self.assertEqual(truth.dtype, np.dtype(bool))
        self.assertNotIn("injected", frame)
        pd.testing.assert_frame_equal(frame, generate_dataset(100, 10))
