import os
import random
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from stand_spread import baseline_spreads, blocked_sections, plan, single_copy_blocks


ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "examples" / "reprise.visits"


class StandSpreadCLI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sample.visits"

    def cli(self, expected, path=DEMO, slots=3, *options):
        result = subprocess.run([sys.executable, "-X", "utf8", ROOT / "stand_spread.py",
                                 path, "--slots", str(slots), *options], cwd=self.path.parent,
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

    def test_supplied_baseline_keeps_its_actual_rest(self):
        normal = self.cli(0)
        compared = self.cli(0, DEMO, 3, "--baseline-swaps", "2")
        self.assertEqual(compared, normal +
                         "Supplied baseline | swaps after visits: 2.\n"
                         "  Fits: 1 swap, 5 paper sheets.\n")

    def test_baseline_can_fail_while_recommended_plan_fits(self):
        compared = self.cli(0, DEMO, 3, "--baseline-swaps")
        self.assertTrue(compared.startswith(self.cli(0)))
        self.assertIn("swaps after visits: none", compared)
        self.assertIn("Visits 1-6 need 4 visible pages", compared)
        self.assertIn("  Fits: 0 swaps, 4 paper sheets.",
                      self.cli(0, DEMO, 4, "--baseline-swaps"))
        impossible = self.cli(1, DEMO, 1, "--baseline-swaps", "2")
        self.assertIn("BLOCKED |", impossible)
        self.assertIn("Supplied baseline | swaps after visits: 2.", impossible)
        self.assertIn("Visits 3-6 need 3 visible pages", impossible)
        for options in (("2", "2"), ("3",), ("6",), ("0",),
                        ("1", "--baseline-swaps", "2")):
            self.cli(2, DEMO, 3, "--baseline-swaps", *options)

    def test_baseline_matches_manual_partition_for_every_subset(self):
        visits = (3, 1, 4, 2, 1, 2)
        blocks = [(3,), (1,), (4, 2), (1, 2)]
        rests = (1, 2, 4)
        for mask in range(8):
            selected = [n for i, n in enumerate(rests) if mask & (1 << i)]
            actual = baseline_spreads(blocks, list(reversed(selected)))
            intervals = list(zip([0, *selected], [*selected, len(visits)]))
            expected = [(a, b, sorted(set(visits[a:b]))) for a, b in intervals]
            self.assertEqual([(s.start, s.end, sorted(s.pages)) for s in actual], expected)

    def test_paper_limit_can_require_an_extra_swap(self):
        path = self.write("1 | 2 | 4 | 3 | 2 | 1")
        original = self.cli(0, path, 3)
        self.assertIn("2 spreads, 1 swap, 6 paper sheets", original)
        self.assertEqual(self.cli(0, path, 3, "--max-sheets", "6"), original)
        self.assertEqual(self.cli(0, path, 3, "--max-sheets", "600"), original)
        within = self.cli(0, path, 3, "--max-sheets", "5", "--baseline-swaps", "3")
        self.assertIn("3 spreads, 2 swaps, 5 paper sheets", within)
        self.assertIn("Paper to prepare: p1 x2, p2 x1, p3 x1, p4 x1", within)
        self.assertIn("exceeds the 5-sheet limit", within)
        for limit in ("4", "0"):
            blocked = self.cli(1, path, 3, "--max-sheets", limit)
            self.assertIn(f"no plan fits the {limit}-sheet limit", blocked)
            self.assertNotIn("Paper to prepare", blocked)
        self.cli(2, path, 3, "--max-sheets", "-1")
        self.cli(2, path, 3, "--max-sheets", "4", "--max-sheets", "6")

    def test_one_copy_rejects_a_repeat_that_passes_the_total_sheet_limit(self):
        path = self.write("1 |[First rest] 2 |[Second rest] 1")
        self.assertIn("Paper to prepare: p1 x2, p2 x1",
                      self.cli(0, path, 1, "--max-sheets", "3"))
        out = self.cli(1, path, 1, "--one-copy-per-page", "--max-sheets", "3")
        self.assertIn("BLOCKED | one copy per page", out)
        self.assertIn("Visits 1-3 can't be split; need 2 visible pages (p1, p2).", out)
        self.assertIn("Repeated pages crossing a marked rest in this section: p1.", out)
        self.assertNotIn("Paper to prepare", out)

    def test_one_copy_keeps_legal_named_rest_and_explains_baseline_copies(self):
        path = ROOT / "examples" / "reprise-cues.visits"
        out = self.cli(0, path, 3, "--one-copy-per-page", "--baseline-swaps", "2")
        self.assertIn("at this cue: Rehearsal B, long rest", out)
        self.assertIn("p1 x1, p2 x1, p3 x1, p4 x1", out)
        self.assertIn("Supplied baseline | swaps after visits: 2.", out)
        self.assertIn("Needs extra copies: p1 x2.", out)
        self.assertNotIn("  Fits:", out)
        valid_baseline = self.cli(0, path, 3, "--one-copy-per-page", "--baseline-swaps", "1")
        self.assertIn("  Fits: 1 swap, 4 paper sheets.", valid_baseline)
        out = self.cli(1, path, 3, "--one-copy-per-page", "--max-sheets", "3")
        self.assertIn("no plan fits the 3-sheet limit with one copy per page", out)

    def test_one_copy_restrictions_merge_overlapping_repeat_ranges(self):
        path = ROOT / "examples" / "one-copy.visits"
        out = self.cli(1, path, 2, "--one-copy-per-page")
        self.assertIn("Visits 2-6 can't be split; need 3 visible pages (p1, p2, p3).", out)
        self.assertIn("Repeated pages crossing a marked rest in this section: p1, p2.", out)
        out = self.cli(0, path, 3, "--one-copy-per-page")
        self.assertIn("at this cue: Start", out)
        self.assertIn("at this cue: End", out)
        self.assertIn("Paper to prepare: p1 x1, p2 x1, p3 x1, p4 x1, p9 x1", out)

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

    def test_named_demo_uses_only_selected_rest_with_same_layout(self):
        original = self.cli(0)
        annotated = self.cli(0, ROOT / "examples" / "reprise-cues.visits")
        self.assertNotIn("Bar 24", annotated)
        self.assertNotIn("After the echo", annotated)
        self.assertEqual(annotated.replace("at this cue: Rehearsal B, long rest",
                                           "at your marked rest:"), original)

    def test_named_cue_follows_visit_not_page_number(self):
        path = self.write("1 | [First time] 1 |[Second time] 2")
        out = self.cli(0, path, slots=1)
        self.assertIn("After visit 2 (page 1), at this cue: Second time", out)
        self.assertNotIn("First time", out)

    def test_malformed_cues_cannot_authorize_another_swap(self):
        for text in ("[Before first page] 1", "1 |[] 2", "1 |[  ] 2",
                     "1 |[Bar 19 2", "1 |[outer [inner]] 2",
                     "1 |[two|cues] 2", "1 |[tab\tcue] 2",
                     "1 |[caf\u00e9] 2", "1 |[unfinished]", "1 |[" + "x" * 73 + "] 2"):
            with self.subTest(text=text):
                self.cli(2, self.write(text))

    def test_help_ready_and_blocked_pipe_through_ascii_stdout(self):
        cases = [
            (["--help"], 0, b"page positions (1-4)"),
            ([DEMO, "--slots", "3"], 0, b"Read: p1 -> p4 -> p2 -> p1 -> p2"),
            ([DEMO, "--slots", "1"], 1, b"Visits 3-4 can't be split"),
            ([ROOT / "examples" / "one-copy.visits", "--slots", "2", "--one-copy-per-page"], 1,
             b"Repeated pages crossing a marked rest in this section: p1, p2."),
            ([ROOT / "examples" / "reprise-cues.visits", "--slots", "3"], 0,
             b"at this cue: Rehearsal B, long rest"),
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
            for budget in range(len(visits) + 1):
                fitting = [item for item in candidates if item[1] <= budget]
                constrained = plan(blocks, slots, budget)
                if not fitting:
                    self.assertIsNone(constrained)
                else:
                    self.assertEqual((len(constrained), sum(len(s.pages) for s in constrained),
                                      tuple(-s.end for s in constrained)), min(fitting))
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


    def test_one_copy_matches_raw_partitions_of_220_routines(self):
        rng = random.Random(738015)
        for trial in range(220):
            blocks = [tuple(rng.randint(1, 8) for _ in range(rng.randint(1, 3)))
                      for _ in range(rng.randint(1, 8))]
            visits = sum(blocks, ())
            slots = rng.randint(1, 4)
            permitted = [sum(map(len, blocks[:i])) for i in range(1, len(blocks))]
            valid = []
            for mask in range(1 << len(permitted)):
                cuts = [0, *(cut for i, cut in enumerate(permitted) if mask & (1 << i)), len(visits)]
                spread_pages = [set(visits[a:b]) for a, b in zip(cuts, cuts[1:])]
                sheets = sum(map(len, spread_pages))
                if sheets == len(set(visits)) and all(len(p) <= slots for p in spread_pages):
                    valid.append((len(spread_pages), sheets, tuple(-c for c in cuts[1:])))
            for budget in (None, 0, rng.randint(1, 8)):
                with self.subTest(trial=trial, slots=slots, budget=budget):
                    ranked = [score for score in valid if budget is None or score[1] <= budget]
                    coalesced, _ = single_copy_blocks(blocks)
                    result = plan(coalesced, slots, budget)
                    if not ranked:
                        self.assertIsNone(result)
                    else:
                        self.assertEqual((len(result), sum(len(s.pages) for s in result),
                                          tuple(-s.end for s in result)), min(ranked))
