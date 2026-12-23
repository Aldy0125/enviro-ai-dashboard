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

    def test_reference_files(self):
        import csv
        import math
        from pathlib import Path

        root = Path(opposing.__file__).parent / "benchmarks"
        expected = {}
        for case in opposing.cases():
            name = " ".join(f"{channel}{pct:+d}" for channel, pct in case)
            prefix = "pair" if len(case) == 2 else "single"
            expected[name] = f"{prefix}_{abs(case[0][1])}"
        seen = set()
        controls = {}
        for stem in set(expected.values()):
            with (root / f"{stem}.csv").open(encoding="utf-8", newline="") as stream:
                for row in csv.DictReader(stream):
                    name, seed = row["case"], int(row["seed"])
                    self.assertEqual(expected[name], stem)
                    self.assertNotIn((name, seed), seen)
                    seen.add((name, seed))
                    n, old, new, up, down = (int(row[k]) for k in
                        ("samples", "baseline", "flagged", "new_flags", "cleared"))
                    self.assertEqual(controls.setdefault(seed, (n, old)), (n, old))
                    self.assertTrue(0 <= old <= n <= 250 and n > 0)
                    self.assertTrue(0 <= up <= n - old and 0 <= down <= old)
                    self.assertEqual(old + up - down, new)
                    self.assertTrue(math.isfinite(float(row["mean_margin_change"])))
        self.assertEqual(seen, {(name, s) for name in expected for s in opposing.SEEDS})
