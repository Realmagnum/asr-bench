import json
import tempfile
import unittest
from pathlib import Path

import bench
import report


class TestBench(unittest.TestCase):
    def test_scoring(self):
        rows = bench.score({"a": "Ёж, шёл.", "b": "тест"}, {"b": "", "a": "Еж, шел!"})
        s = bench.summarize(rows)
        self.assertAlmostEqual(s["WER"], 100 / 3)
        self.assertEqual((s["empty"], s["exact"], s["punctF1"]), (1, 1, 50))
        self.assertEqual(bench.counts("a", "a b")[3], 1)
        self.assertEqual(bench.counts("a", "b")[1], 1)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            bench.score({"x": "a"}, {"y": "b"})
        with self.assertRaises(ValueError):
            bench.summarize([bench.counts("", "a")])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "data"
            f.write_text((json.dumps({"id": "1", "text": "x"}) + "\n") * 2)
            with self.assertRaises(ValueError):
                bench.load(f)

    def test_terms(self):
        r = bench.private(
            {"a": "demo Demonstrate демо"}, [{"canonical": "Demo", "patterns": ["демо"]}]
        )
        self.assertEqual((r["canon"], r["patterns"]), (1, 1))

    def test_history(self):
        expected = {
            "stock_v3": 4.86,
            "stock_v4": 3.77,
            "dev": 3.60,
            "dev10k": 3.86,
            "TinyASR": 6.00,
        }
        for m, rows in report.data("fleurs-counts").items():
            s = bench.summarize(rows)
            self.assertEqual(
                (s["items"], s["words"], round(s["WER"], 2)), (356, 6501, expected[m])
            )
        self.assertEqual(report.render(), Path("RESULTS.md").read_text())
        self.assertEqual(len(report.data("speed")["runs"]), 8)
        for r in report.data("dictation")["all"].values():
            self.assertEqual(r["n"], 1804)


if __name__ == "__main__":
    unittest.main()
