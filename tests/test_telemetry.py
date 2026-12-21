from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dataset import telemetry as ingest

FIXTURE = Path(__file__).parent / "fixtures/campus.jsonl"


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.rows = [json.loads(line) for line in FIXTURE.read_text().splitlines()]
        self.first = self.rows[0].copy()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "bundle"

    def test_delivery_contract(self):
        self.assertEqual(len(self.rows), 9)
        self.assertEqual(sorted({r["sequence"] for r in self.rows}), [1, 2, 3, 4, 5, 6, 8])
        self.assertEqual({r["device"] for r in self.rows}, {"lab-east"})

    def test_schema(self):
        for text in ('{}', '{"version":1,"version":1}', json.dumps({**self.first, "version": True}),
                     json.dumps({**self.first, "other": 1})):
            with self.assertRaises(ValueError):
                ingest.parse(text)

    def test_identity(self):
        for field, value in [("device", "collector"), ("device", "foo/#"), ("sequence", 0), ("sequence", True)]:
            with self.assertRaises(ValueError):
                ingest.parse(json.dumps({**self.first, field: value}))

    def test_time(self):
        self.assertEqual(ingest.parse(json.dumps(self.first))["timestamp"], "2026-01-01 00:10:00")
        for invalid in ("2026-01-01", "2026-02-30T00:00:00Z", "2026-01-01T00:00:00+07:00"):
            with self.assertRaises(ValueError):
                ingest.parse(json.dumps({**self.first, "timestamp": invalid}))

    def test_channels(self):
        for field, value in [("pm25", -1), ("light", True), ("humidity", 101), ("co2", float("nan"))]:
            with self.assertRaises(ValueError):
                ingest.parse(json.dumps({**self.first, field: value}))

    def test_lines(self):
        self.assertEqual(len(list(ingest.load(FIXTURE))), 9)
        for payload in (b"\xff", b" " * 5000, b"bad"):
            self.folder.write_bytes(FIXTURE.read_bytes() + payload)
            with self.assertRaisesRegex(ValueError, "line 10"):
                list(ingest.load(self.folder))

    def test_device(self):
        other = {**self.first, "device": "lab-west"}
        with self.assertRaisesRegex(ValueError, "select one"):
            ingest.select([self.first, other])
        self.assertEqual(ingest.select([self.first, other], "lab-west"), [other])
        with self.assertRaisesRegex(ValueError, "no matching"):
            ingest.select([], "absent")

    def test_order(self):
        self.assertEqual([r["sequence"] for r in ingest.ordered(self.rows)], [1, 2, 3, 4, 5, 6, 8])
        with self.assertRaisesRegex(ValueError, "conflicting"):
            ingest.ordered([self.first, {**self.first, "light": 333}])

    def test_clock(self):
        rows = ingest.ordered(ingest.load(FIXTURE))
        ingest.check_clock(rows)
        rows[-1]["timestamp"] = rows[0]["timestamp"]
        with self.assertRaisesRegex(ValueError, "clock"):
            ingest.check_clock(rows)

    def test_delivery(self):
        data, stats = ingest.delivery(ingest.load(FIXTURE), expected=8)
        self.assertEqual((stats["duplicates"], stats["missing"], stats["loss_pct"]), (2, 1, 12.5))
        self.assertEqual(len(data), 7)
        with self.assertRaises(ValueError):
            ingest.delivery(ingest.load(FIXTURE), expected=7)

    def test_raw(self):
        raw = ingest.raw_frame(ingest.delivery(ingest.load(FIXTURE))[0])
        self.assertEqual(raw.shape, (7, 8))
        self.assertEqual(raw["status"].eq("Poor").sum(), 2)
        self.assertNotIn("sequence", raw.columns)

    def test_train(self):
        frames, stats = ingest.prepare(FIXTURE)
        self.assertEqual(len(frames[-1]), stats["unique"])
        self.assertIn("decision_margin", frames[-1].columns)
        self.assertNotIn("anomaly_label", frames[1].columns)

    def test_bundle(self):
        frames, stats = ingest.prepare(FIXTURE)
        ingest.save(self.folder, frames, stats)
        self.assertEqual(json.loads((self.folder / "delivery.json").read_text()), stats)
        with self.assertRaises(FileExistsError):
            ingest.save(self.folder, frames, stats)

    def test_bad_bundle(self):
        frames, stats = ingest.prepare(FIXTURE)
        frames[-1].loc[0, "temperature"] = 80
        with self.assertRaisesRegex(ValueError, "invalid bundle"):
            ingest.save(self.folder, frames, stats)
        self.assertFalse(self.folder.exists())

    def test_cli(self):
        with redirect_stdout(StringIO()) as output:
            status = ingest.main([str(FIXTURE), "--output", str(self.folder)])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(output.getvalue())["unique"], 7)

    def test_inspect(self):
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(ingest.main([str(FIXTURE), "--inspect", "--expected", "10"]), 0)
        self.assertEqual(json.loads(output.getvalue())["missing"], 3)
        self.assertFalse(self.folder.exists())

    def test_loss_gate(self):
        with redirect_stderr(StringIO()) as err:
            code = ingest.main([str(FIXTURE), "--output", str(self.folder), "--max-loss", "10"])
        self.assertEqual(code, 2)
        self.assertIn("exceeds budget", err.getvalue())
        self.assertFalse(self.folder.exists())
