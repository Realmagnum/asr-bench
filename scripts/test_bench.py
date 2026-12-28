import json
import re
import tempfile
import unittest
from array import array
from pathlib import Path

import bench
import peak
import report
import slices


class TestBench(unittest.TestCase):
    def test_clustered_slices(self):
        meta = report.data("fleurs-groups")
        self.assertEqual(len(meta), 356)
        self.assertEqual(len({g for g, _ in meta}), 150)
        self.assertEqual(sum(flag for _, flag in meta), 40)
        actual = slices.analyse(meta, report.data("fleurs-counts"))
        self.assertEqual(actual, report.data("fleurs-slices"))

    def test_peak(self):
        zero = array("f", [0, 0]).tobytes()
        self.assertEqual(peak.normalize(zero), (zero, 0))
        result, maximum = peak.normalize(array("f", [-0.5, 0.25]).tobytes())
        self.assertEqual(maximum, 0.5)
        a, b = array("f", result)
        self.assertAlmostEqual(a, -(10 ** (-3 / 20)))
        self.assertAlmostEqual(b, -a / 2)
        self.assertTrue(peak.empty("..."))
        self.assertFalse(peak.empty("Ёж 2"))

    def test_documentation_tree(self):
        root = Path.cwd()
        seen = set()
        pending = [root / "README.md"]
        while pending:
            page = pending.pop()
            if page in seen:
                continue
            seen.add(page)
            for link in re.findall(r"\]\(([^)]+)\)", page.read_text()):
                if link.startswith("https://"):
                    continue
                name, _, anchor = link.partition("#")
                target = (page.parent / name).resolve() if name else page
                self.assertTrue(
                    target.is_relative_to(root) and target.is_file(), (page, link)
                )
                if anchor:
                    self.assertIn(f'id="{anchor}"', target.read_text(), (page, link))
                if target.suffix == ".md":
                    pending.append(target)
        for folder in ("docs", "scripts", "results"):
            for page in (root / folder).rglob("*.md"):
                self.assertIn(page, seen, f"Orphaned guide: {page}")

    def test_research_notes(self):
        data = report.data("intermediate")
        for result in data["judge30"].values():
            self.assertEqual(sum(result.values()), 30)
        for name, row in data["terms96"].items():
            self.assertEqual(
                row["words"], report.data("dictation")["all"][name]["words"]
            )
        rows = report.data("fleurs-counts")
        for a, b, wins in [
            ("stock_v4", "stock_v3", [80, 232, 44]),
            ("dev", "stock_v4", [31, 301, 24]),
            ("dev", "dev10k", [30, 311, 15]),
        ]:
            self.assertEqual(bench.paired(rows[a], rows[b])["betterTieWorse"], wins)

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
            {"a": "demo Demonstrate демо"},
            [{"canonical": "Demo", "patterns": ["демо"]}],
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
