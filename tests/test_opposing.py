import unittest

import pandas as pd

from ai_model import opposing


class OpposingTests(unittest.TestCase):
    def test_grid(self):
        grid = set(opposing.cases())
        self.assertEqual(len(grid), 102)
        for case in grid:
            self.assertIn(tuple((c, -p) for c, p in case), grid)
            if len(case) == 2:
                self.assertEqual(sum(p for _, p in case), 0)

    def test_opposing_bounds(self):
        control = pd.DataFrame(dict(co2=[550.0], light=[450.0]))
        case = (("co2", 50), ("light", -50))
        changed = opposing.apply_case(control, case)
        self.assertEqual(changed.iloc[0].tolist(), [1025, 250])
        self.assertEqual(control.iloc[0].tolist(), [550, 450])

    def test_control_reuse(self):
        rows = list(opposing.trials(42, rows=100, trees=5))
        self.assertEqual(len({row["case"] for row in rows}), 102)
        self.assertEqual(len({(r["samples"], r["baseline"]) for r in rows}), 1)
        for row in rows:
            self.assertEqual(row["flagged"], row["baseline"] + row["new_flags"] - row["cleared"])
