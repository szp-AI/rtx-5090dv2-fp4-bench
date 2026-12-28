"""Synthetic cross-snapshot regressions for the preselected (L, R] day."""
import argparse
from bisect import bisect_right
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clock_tail as c
from test_clock_tail import EPOCH, LEFT, one, project, session

FOLDER = c.rt.DEFAULT
L = LEFT - EPOCH
R = L + c.DAY
HITS = [80 + 22*j for j in range(3837)]


def exact_end():
    doc = one([])
    doc["parts"] = [session(0, R, L, R, HITS)]
    return doc


def later_process():
    return session(R+130, R+250, R+190, R+250, [R+191])


def mixed():
    extra = [[L, "invalid", 12, None], [L+2, "invalid", 12, None],
             [L+3, "stale", 10, None], [L+4, "closed", None, None],
             [L+5, "error", None, None], [R, "stale", 10, None],
             [R+1, "invalid", 12, None]]
    doc = one([])
    part = session(0, R+120, L, R+120, HITS, extra)
    invalid = [t for t, kind, *_ in extra if kind == "invalid"]
    for report in part["reports"]:
        report[3] = bisect_right(invalid, report[0])
    doc["parts"] = [part]
    return doc


class Snapshots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review = c.rt.upstream(FOLDER)

    def inputs(self, a, b):
        # Both projections must be valid independently. A negative test must
        # fail during reconciliation, not during construction or validation.
        self.review.Log(a)
        self.review.Log(b)
        series, steps = project(b)
        return a, EPOCH, series, steps, LEFT, c.DAY, self.review

    def reject_both(self, a, b):
        for first, second in ((a, b), (b, a)):
            args = self.inputs(first, second)
            with self.subTest(reversed=first is b):
                self.assertRaises(ValueError, c.compare, *args)

    def unchanged(self, a, b):
        result = c.compare(*self.inputs(a, b))
        self.assertEqual((result["scope"], result["seconds"]), ("fixed_day", c.DAY))
        self.assertEqual((result["accepted"], result["supported"], result["unresolved"]),
                         (3837, 3837, 0))
        self.assertIsNone(result["qualified"])
        self.assertIsNone(result["pool_verified"])
        return result

    def test_restart_beyond_right_preserves_day_without_clock_padding(self):
        before = exact_end()
        after = deepcopy(before)
        after["parts"].append(session(R+10, R+130, R+70, R+130, []))
        for a, b in ((before, before), (after, after), (before, after), (after, before)):
            with self.subTest(parts=(len(a["parts"]), len(b["parts"]))):
                result = self.unchanged(a, b)
                self.assertIsNone(result["clock_sensitivity"])

    def test_unconfirmed_extra_in_last_report_second_after_window(self):
        old = one(HITS)
        newer = deepcopy(old)
        newer["parts"][0]["outcomes"].append([R+120, "ok", 128, 100])
        for a, b in ((old, newer), (newer, old)):
            self.unchanged(a, b)
        # A changed common cumulative counter cannot be excused as a later line.
        newer["parts"][0]["reports"][-1][2] += 1
        self.reject_both(old, newer)

    def test_successor_at_padding_second_cannot_supply_coverage(self):
        for delay in (1, 2, 10):
            with self.subTest(delay=delay):
                doc = exact_end()
                start = R+delay
                doc["parts"].append(session(start, start+120, start+60, start+120, []))
                result = self.unchanged(doc, doc)
                self.assertIsNone(result["clock_sensitivity"])
                self.assertEqual(result["clock_status"], "no_padding")

    def test_inclusive_right_same_second_requires_matching_events(self):
        old = exact_end()
        newer = deepcopy(old)
        newer["parts"][0]["outcomes"].append([R, "ok", 128, 100])
        self.reject_both(old, newer)
        result = c.compare(*self.inputs(newer, newer))
        self.assertEqual((result["accepted"], result["supported"], result["unresolved"]),
                         (3838, 3837, 1))

    def test_closed_process_stays_closed_when_successor_is_outside_window(self):
        complete = one(HITS)
        complete["parts"].append(later_process())
        self.unchanged(complete, complete)
        for mutation in ("missing_report", "changed_end"):
            modified = deepcopy(complete)
            part = modified["parts"][0]
            if mutation == "missing_report":
                part["reports"].pop()
            else:
                part["last"] += 1
            with self.subTest(mutation=mutation):
                self.reject_both(complete, modified)

    def test_unrelated_later_process_does_not_change_totals(self):
        a = one(HITS)
        a["parts"].append(later_process())
        b = deepcopy(a)
        b["parts"][-1] = session(R+140, R+260, R+200, R+260, [R+141, R+142])
        for first, second in ((a, b), (b, a)):
            result = self.unchanged(first, second)
            self.assertEqual((result["sessions"], result["shared_seconds"]), (1, 0))
            self.assertEqual(result["clock_sensitivity"]["elapsed_receipt_range"],
                             [3837, 3837])

    def test_invalid_stale_and_error_categories(self):
        doc = mixed()
        result = self.unchanged(doc, doc)
        self.assertEqual((result["invalid"], result["stale"], result["errors"]), (1, 2, 2))
        # Both connection closure and generic errors project to ERROR.
        same = deepcopy(doc)
        same["parts"][0]["outcomes"][3][1] = "error"
        self.assertEqual(self.unchanged(doc, same)["errors"], 2)
        changed = deepcopy(doc)
        changed["parts"][0]["outcomes"][2][1] = "error"
        self.reject_both(doc, changed)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--validation-dir", type=Path, default=FOLDER)
    args, rest = cli.parse_known_args()
    FOLDER = args.validation_dir
    unittest.main(argv=sys.argv[:1]+rest)
