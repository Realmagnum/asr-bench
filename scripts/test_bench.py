import json
import re
import tempfile
import unittest
from array import array
from pathlib import Path

import bench
import hints
import peak
import report
import ru_it
import slices


class TestBench(unittest.TestCase):
    def test_ru_it_public(self):
        series = report.data("ru-it-public")
        rows = series.pop("rows")
        self.assertEqual(len(rows), 356)
        self.assertEqual(ru_it.public(rows), series)

    def test_ru_it_pairs(self):
        rows = [
            {"sec": 26, "text": ""},
            {"sec": 30, "text": "Demo"},
            {"sec": 31, "text": "демо"},
        ]
        terms = [{"canonical": "Demo", "patterns": ["демо"]}]
        result = ru_it.compare(
            rows, ["a", "b", "c"], {"a": "Demo Demo", "b": "", "c": "Demo"}, terms
        )
        self.assertEqual(result["short"]["changes"]["recovered"], 1)
        self.assertEqual(result["long"]["stock"]["patterns"], 1)
        self.assertEqual(result["all"]["changes"]["lost"], 1)
        self.assertEqual(result["all"]["RU_IT"]["distinct"], 1)
        self.assertEqual(result["all"]["RU_IT"]["canon"], 3)
        duplicate = ru_it.compare(
            rows, ["a", "b", "c"], {"a": "Demo", "b": "", "c": ""}, terms * 2
        )["all"]
        self.assertEqual(duplicate["RU_IT"]["canon"], 2)
        self.assertEqual(duplicate["RU_IT"]["distinct"], 1)
        self.assertEqual(duplicate["changes"]["ruItDedup"], 1)
        self.assertEqual(
            ru_it.dedup({"a": "Demo"}, terms * 2), {"n": 1, "canon": 2, "dedup": 1}
        )
        with self.assertRaises(ValueError):
            ru_it.compare(rows, ["a", "b", "c"], {}, terms)

    def test_ru_it_archive(self):
        series = report.data("ru-it-dictation")
        historical = report.data("dictation")
        baseline = report.data("ru-it-baselines")
        for name, row in baseline.items():
            self.assertEqual(row["canon"], historical["all"][name]["canon"])
            self.assertEqual(row["n"], 1804)
        self.assertEqual(
            series["all"]["changes"]["stockDedup"], baseline["TinyASR"]["dedup"]
        )
        for label, group in series.items():
            for key, value in group["stock"].items():
                self.assertEqual(historical[label]["TinyASR"][key], value)
            changes = group["changes"]
            self.assertEqual(group["stock"]["n"], group["RU_IT"]["n"])
            self.assertEqual(
                group["stock"]["empty"] - changes["recovered"] + changes["lost"],
                group["RU_IT"]["empty"],
            )
        pilot = report.data("ru-it-rescue")
        self.assertEqual(pilot["empty"]["n"], series["all"]["RU_IT"]["empty"])
        self.assertEqual(pilot["control"]["n"], pilot["empty"]["n"])
        self.assertEqual(
            report.data("ru-it-noise"), {"n": 12, "ru-it": 0, "patched": 0}
        )
        self.assertLessEqual(pilot["empty"]["empty"], series["all"]["RU_IT"]["empty"])
        speed = report.data("ru-it-speed")
        self.assertEqual(speed["mixed"]["sec"], report.data("speed")["sec"])
        for sample in speed.values():
            for name in ["stock", "RU_IT"]:
                self.assertEqual(len(sample[name]), 2)
                for run in sample[name]:
                    self.assertLessEqual(run["p50"], run["p95"])
                    self.assertGreater(run["wall"], run["load"])
        empty = report.data("ru-it-empty")
        self.assertEqual(empty["verifiedEmpty"], 13)
        self.assertEqual(
            empty["onVerifiedEmpty"],
            {"stock": 0, "ru_it": 0, "hint": 0, "dev": 9, "v4": 10},
        )
        self.assertEqual(
            (
                empty["server"]["recovered"],
                empty["peak"]["recovered"],
                empty["peakThenNovad"]["recovered"],
            ),
            (0, 2, 6),
        )
        self.assertEqual(
            (empty["full"]["noiseText"], empty["always"]["noiseText"]), (1, 0)
        )
        for name in ("peak", "novad", "peakThenNovad"):
            self.assertEqual(empty[name]["falseText"], empty[name]["recovered"])
        hints = report.data("ru-it-hints")
        for label in ["all", "ru_lost_cons2", "ru_lt_dev_or_pat"]:
            row = hints[label]
            self.assertEqual(row["before"]["canon"], 479)
            self.assertGreater(row["after"]["canon"], row["before"]["canon"])
            self.assertEqual(row["after"]["empty"], 13)
            self.assertEqual(
                (row["public"]["before"]["items"], row["public"]["after"]["items"]),
                (356, 356),
            )
            self.assertLess(row["public"]["after"]["WER"], 5.86)
        for sample in hints["speed"].values():
            for run in sample["none"] + sample["hints"]:
                self.assertLessEqual(run["p50"], run["p95"])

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

    def test_ru_it_v2(self):
        data = report.data("ru-it-v2")
        all_rows = data["baseline"]["all"]
        self.assertEqual(
            (
                all_rows["stock"]["canon"],
                all_rows["RU_IT"]["canon"],
                all_rows["changes"]["stockDedup"],
                all_rows["changes"]["ruItDedup"],
            ),
            (377, 546, 360, 527),
        )
        self.assertEqual(
            (data["hints"]["before"]["canon"], data["hints"]["after"]["canon"]),
            (546, 929),
        )
        self.assertEqual(data["empties"]["v2NonemptyOnVerified"], 0)
        self.assertEqual(data["fleurs"]["summary"]["items"], 356)
        self.assertEqual(data["review"]["n"], 26)
        self.assertEqual(len(report.data("ru-it-v2-public")["rows"]), 356)
        speed = report.data("ru-it-v2-speed")
        for sample in speed.values():
            for name in ("stock", "v1", "v2", "server"):
                self.assertEqual(len(sample[name]), 2)
                for run in sample[name]:
                    self.assertGreater(run["wall"], run["load"])

    def test_context_cache_results(self):
        cache = report.data("context-cache")
        self.assertEqual(cache["fleursCompare"], {"files": 356, "different": 0})
        self.assertEqual(
            cache["isolation"],
            {
                "fileChecks": 6,
                "fileDifferent": 0,
                "streamChecks": 4,
                "streamDifferent": 0,
            },
        )
        self.assertEqual(cache["repeats"], 10)
        for name in (
            "none",
            "synthetic222",
            "synthetic2000",
            "synthetic10000",
            "local",
        ):
            case = cache["cases"][name]
            self.assertEqual(case["identical"], 1)
            self.assertGreater(case["baselineFirst"], 0)
            if name != "none":
                self.assertLessEqual(case["cachedWarmMedian"], case["baselineFirst"])
        self.assertGreater(
            cache["cases"]["synthetic10000"]["baselineWarmMedian"],
            cache["cases"]["synthetic10000"]["cachedWarmMedian"],
        )

    def test_hints(self):
        dictionary = [
            {"canonical": "Demo", "patterns": ["демо"]},
            {"canonical": "Other", "patterns": []},
        ]
        before = {"a": "демо", "b": "Demo"}
        after = {"a": "Demo", "b": "Other"}
        result = hints.contrast(before, after, dictionary, ["Demo"])
        self.assertEqual((result["before"]["canon"], result["before"]["dedup"]), (1, 1))
        self.assertEqual(
            (result["after"]["canon"], result["after"]["patterns"]), (2, 0)
        )
        self.assertEqual(
            (result["target"]["before"], result["target"]["after"]), (1, 1)
        )
        self.assertEqual(
            (result["changedRecords"], result["moreTerms"], result["lessTerms"]),
            (2, 1, 0),
        )
        self.assertEqual((result["moreRecords"], result["lessRecords"]), (1, 0))
        duplicate = [{"canonical": "Demo", "patterns": ["демо"]}] * 2
        source = {"a": "Demo"}
        stats, _ = hints.describe(source, duplicate)
        self.assertEqual((stats["canon"], stats["dedup"], stats["distinct"]), (2, 1, 1))
        with self.assertRaises(ValueError):
            hints.contrast(before, {"a": "Demo"}, dictionary)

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
