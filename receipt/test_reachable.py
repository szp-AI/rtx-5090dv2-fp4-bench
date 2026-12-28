"""Synthetic UTC jumps and an independent discrete clock replay."""
import argparse
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clock_tail as c
from test_clock_tail import EPOCH, LEFT, one, project

FOLDER = c.rt.DEFAULT
H = c.HZ


class Day(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review = c.rt.upstream(FOLDER)

    def check_jump(self, start, extra=()):
        # Relative to the first report, the extra receipt is at 101 s.
        doc = one(sorted([80 + 22*i for i in range(3836)] + [161]))
        doc["parts"][0]["outcomes"].extend(extra)
        doc["parts"][0]["outcomes"].sort(key=lambda row: row[0])
        series, steps = project(doc)
        for revisit in (False, True):
            with self.subTest(revisit=revisit):
                # Both traces have zero net adjustment. Only the immediate
                # reversal visits the three seconds lost at the first jump.
                back = start + 3 if revisit else 200
                steps["steps"] = [[start*H, (start+3)*H], [back*H, (back-3)*H]]
                result = c.compare(doc, EPOCH, series, steps, LEFT, c.DAY, self.review)
                self.assertEqual((result["accepted"], result["supported"],
                                  result["nominal_minimum"]), (3837, 3837, 3837))
                self.assertIsNone(result["qualified"])
                self.assertIsNone(result["pool_verified"])
                sensitivity = result["clock_sensitivity"]
                if revisit:
                    self.assertIsNotNone(sensitivity)
                    self.assertEqual(sensitivity["elapsed_receipt_range"], [3837, 3837])
                    self.assertEqual(sensitivity["same_labels_minimum"], 3837)
                else:
                    self.assertIsNone(sensitivity)

    def test_skipped_receipt(self):
        self.check_jump(100)

    def test_skipped_report_only(self):
        # The report at 180 s has relative label 120. No event is in this gap.
        self.check_jump(119)

    def test_skipped_stale_only(self):
        self.check_jump(110, [[171, "stale", 15, None]])


def replay(jumps):
    """Run a four-second trace tick by tick on a half-second grid."""
    visited = set()
    t = 0
    for before, after in jumps:
        while t < before:
            visited.add(t // 2)
            t += 1
        t = after
    while t < 10:  # Include the last report's whole second.
        visited.add(t // 2)
        t += 1
    return visited


class Reachability(unittest.TestCase):
    def test_two_jumps(self):
        # All single and ordered double jumps on 0, 0.5, ..., 4 s.
        # Membership for every subset also exercises simultaneous labels.
        jumps = [(a, b) for a, b in product(range(9), repeat=2) if a != b]
        paths = [()] + [(j,) for j in jumps]
        paths.extend((j, k) for j in jumps for k in jumps if k[0] >= j[1])
        subsets = [[s for s in range(5) if mask & (1 << s)] for mask in range(32)]
        for path in paths:
            seen = replay(path)
            trace = dict(span_ticks=4*H, ticks_per_second=H,
                         steps=[[a*H//2, b*H//2] for a, b in path])
            for labels in subsets:
                self.assertIs(c.reachable_seconds(trace, labels), seen.issuperset(labels),
                              (path, labels, seen))

    def test_single_tick_and_clipping(self):
        # One 100 ns tick suffices. A jump at a second's first tick
        # removes that second if the clock never returns to it.
        cases = [
            ([[H, 3*H]], {0, 3, 4}),
            ([[H+1, 3*H-1]], {0, 1, 2, 3, 4}),
            ([[H, 3*H], [3*H, 3*H-1]], {0, 2, 3, 4}),
            ([[-H, 2*H], [3*H, H]], {1, 2, 3, 4}),
            ([[2*H, 5*H]], {0, 1}),
            ([[2*H, 5*H-1]], {0, 1, 4}),
        ]
        for steps, seen in cases:
            trace = dict(span_ticks=4*H, ticks_per_second=H, steps=steps)
            for s in range(5):
                with self.subTest(steps=steps, label=s):
                    self.assertIs(c.reachable_seconds(trace, [s, s]), s in seen)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--validation-dir", type=Path, default=FOLDER)
    opts, rest = cli.parse_known_args()
    FOLDER = opts.validation_dir
    unittest.main(argv=sys.argv[:1]+rest)
