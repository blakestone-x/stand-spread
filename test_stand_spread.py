import os
import random
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from stand_spread import blocked_sections, plan


ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "examples" / "reprise.visits"


class StandSpreadCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.visits"

    def cli(self, expected, path=DEMO, slots=3):
        result = subprocess.run([sys.executable, "-X", "utf8", ROOT / "stand_spread.py",
                                 path, "--slots", str(slots)], cwd=self.path.parent,
                                capture_output=True, text=True, encoding="utf-8", timeout=10)
        self.assertEqual(result.returncode, expected, result)
        if expected == 2:
            self.assertEqual(result.stdout, "")
            self.assertIn("stand-spread:", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
        else:
            self.assertEqual(result.stderr, "")
        return result.stdout

    def write(self, text):
        self.path.write_text(text, encoding="utf-8")
        return self.path

    def test_demo_avoids_extra_page_copy(self):
        out = self.cli(0)
        self.assertEqual(out, "READY | 2 spreads, 1 swap, 4 paper sheets\n"
                              "Paper to prepare: p1 x1, p2 x1, p3 x1, p4 x1\n"
                              "Before starting:\n"
                              "  Spread 1, left to right: p3\n"
                              "  Read: p3\n"
                              "After visit 1 (page 3), at your marked rest:\n"
                              "  Spread 2, left to right: p1 | p4 | p2\n"
                              "  Read: p1 -> p4 -> p2 -> p1 -> p2\n")
        self.assertEqual(self.cli(0), out)

    def test_fewer_swaps_precede_sheet_count(self):
        self.assertIn("1 spread, 0 swaps, 4 paper sheets", self.cli(0, slots=4))

    def test_equal_cost_delays_the_first_swap(self):
        out = self.cli(0, self.write("1 | 2 | 3"), slots=2)
        self.assertIn("Spread 1, left to right: p1 | p2", out)
        self.assertIn("After visit 2 (page 2)", out)

    def test_each_repeat_reads_same_physical_page_until_next_spread(self):
        out = self.cli(0, self.write("1 1 1 | 2 2 | 1 1"), slots=1)
        self.assertIn("3 spreads, 2 swaps, 3 paper sheets", out)
        self.assertIn("Paper to prepare: p1 x2, p2 x1", out)
        self.assertIn("Read: p1 -> p1 -> p1", out)

    def test_impossible_blocks_give_range_and_exact_minimum_width(self):
        out = self.cli(1, self.write("1 | 2 3 3 4 | 5 | 6 7"), slots=1)
        self.assertNotIn("Paper to prepare", out)
        self.assertIn("Visits 2-5 can't be split; need 3 visible pages (p2, p3, p4).", out)
        self.assertIn("Visits 7-8 can't be split; need 2 visible pages (p6, p7).", out)
        self.assertIn("At least 3 positions", out)

    def test_help_ready_and_blocked_pipe_through_ascii_stdout(self):
        cases = [
            (["--help"], 0, b"page positions (1-4)"),
            ([DEMO, "--slots", "3"], 0, b"Read: p1 -> p4 -> p2 -> p1 -> p2"),
            ([DEMO, "--slots", "1"], 1, b"Visits 3-4 can't be split"),
        ]
        for args, code, expected in cases:
            with self.subTest(args=args):
                result = subprocess.run(
                    [sys.executable, ROOT / "stand_spread.py", *args],
                    cwd=self.path.parent,
                    env={**os.environ, "PYTHONIOENCODING": "ascii:strict"},
                    capture_output=True, timeout=10,
                )
                self.assertEqual(result.returncode, code, result)
                self.assertEqual(result.stderr, b"")
                self.assertIn(expected, result.stdout)
                result.stdout.decode("ascii")

    def test_invalid_input_is_not_an_impossible_plan(self):
        for text in ("", "| 1", "1 |", "1 || 3", "1 02", "1 two", "1,2",
                     "100000", "1 " * 201):
            with self.subTest(text=text[:30]):
                self.cli(2, self.write(text))
        self.cli(2, slots=0)
        self.cli(2, slots=5)
        self.cli(2, self.path.with_name("missing"))


class IndependentOracle(unittest.TestCase):
    def test_150_tiny_routines_against_all_subsets_of_allowed_swaps(self):
        rng = random.Random(158)
        for _ in range(150):
            slots = rng.randint(1, 4)
            blocks = [tuple(rng.randint(1, 5) for _ in range(rng.randint(1, 4)))
                      for _ in range(rng.randint(1, 7))]
            visits = sum(blocks, ())
            permitted = [sum(map(len, blocks[:i])) for i in range(1, len(blocks))]
            candidates = []
            for mask in range(1 << len(permitted)):
                cuts = [0, *(cut for i, cut in enumerate(permitted) if mask & (1 << i)), len(visits)]
                chunks = [visits[start:end] for start, end in zip(cuts, cuts[1:])]
                widths = [len(set(chunk)) for chunk in chunks]
                if all(width <= slots for width in widths):
                    candidates.append((len(widths), sum(widths), tuple(-c for c in cuts[1:])))
            result = plan(blocks, slots)
            if not candidates:
                self.assertIsNone(result)
                self.assertTrue(blocked_sections(blocks, slots))
                continue
            self.assertFalse(blocked_sections(blocks, slots))
            self.assertEqual((len(result), sum(len(s.pages) for s in result),
                              tuple(-s.end for s in result)), min(candidates))
            for spread in result:
                self.assertEqual(spread.pages, tuple(dict.fromkeys(visits[spread.start:spread.end])))
