"""Synthetic data only. Run with Python -I -B and an optional --validation-dir."""
import argparse
import bisect
import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import receipt_tail as rt

FOLDER = rt.DEFAULT


def session(first, last, start, stop, ticks, extra=()):
    rows = [[t, 2850, bisect.bisect_right(ticks, t), 0, 52, 49, 400, 14001, 2790, 990]
            for t in range(start, stop + 1, 60)]
    outcomes = [[t, "ok", 333, 100] for t in ticks] + list(extra)
    return dict(first=first, last=last, version="2.23.0", jobs=[first],
                reports=rows, outcomes=sorted(outcomes, key=lambda r: r[0]))


def fixture(n=3836):
    a = session(0, 43205, 60, 43200, [80 + j * 22 for j in range(1918)])
    b = session(43210, 86520, 43260, 86520,
                [43220 + j * 22 for j in range(n - 1918)])
    return dict(schema="peakminer-numeric-1", unit=2**53, parts=[a, b])


class TailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review = rt.upstream(FOLDER)

    def score(self, doc):
        return rt.audit(doc, 60, self.review)

    def test_excess_duplicate_crosses_line(self):
        d = fixture()
        a = d["parts"][0]
        a["outcomes"] += [[43201, "ok", 12, None]]
        x = self.score(d)
        self.assertTrue(x["raw_local_threshold"])
        self.assertEqual(x["counter_supported"], 3836)
        self.assertFalse(x["threshold_after_tail_exclusion"])
        self.assertEqual(x["status"], "threshold_depends_on_unconfirmed_tail")
        self.assertEqual(x["unconfirmed_before_restart"], 1)
        self.assertEqual(x["session_gap_s"], 5)
        self.assertAlmostEqual(x["raw_th"], 400.00721690325446)
        self.assertAlmostEqual(x["counter_supported_th"], 399.9029669118801)
        a["outcomes"].append(a["outcomes"][-1].copy())
        y = self.score(d)
        self.assertEqual((y["raw_receipts"], y["counter_supported"]), (3838, 3836))
        d = fixture(3835)
        tail = d["parts"][0]["outcomes"]
        tail.append([43202, "ok", 18, 9])
        self.assertFalse(self.score(d)["raw_local_threshold"])
        tail.append(tail[-1].copy())
        y = self.score(d)
        self.assertEqual((y["raw_receipts"], y["counter_supported"]), (3837, 3835))
        self.assertEqual(y["status"], "threshold_depends_on_unconfirmed_tail")

    def test_boundary_cases(self):
        for n in (3836, 3837):
            r = self.score(fixture(n))
            self.assertEqual(r["counter_supported"], n)
            self.assertEqual(r["threshold_after_tail_exclusion"], n >= 3837)
            self.assertIsNone(r["qualified"])
            self.assertIsNone(r["pool_verified"])
        d = fixture(3837)
        d["parts"][0]["outcomes"].append([43205, "ok", 250, 100])
        self.assertEqual(self.score(d)["status"], "threshold_survives_tail_exclusion")

    def test_equal_timestamps_and_report_order(self):
        d = fixture()
        a = d["parts"][0]
        a["outcomes"].extend([[43200, "ok", 18, 3]] * 3)
        a["reports"][-1][2] += 1
        x = self.score(d)
        self.assertEqual((x["counter_supported"], x["unconfirmed_in_final_report_second"]),
                         (3837, 2))
        a["reports"][-1][2] += 2
        self.assertEqual(self.score(d)["counter_supported"], 3839)

    def test_cross_session_tie_is_unresolved(self):
        d = fixture()
        a, b = d["parts"]
        a["last"] = b["first"]
        a["outcomes"].append([43210, "ok", 55, 23])
        b["outcomes"].insert(0, [43210, "ok", 55, 23])
        for row in b["reports"]:
            row[2] += 1
        self.assertEqual(self.score(d)["status"], "unresolved_session_boundary")

    def test_window_clipping_and_later_report(self):
        a = session(0, 43205, 60, 43200, [1, 60, 61, 43205])
        b = session(43210, 86520, 43260, 86520, [86460, 86461],
                    [[86401, "stale", 120, None], [86402, "invalid", None, None]])
        b["reports"][-2][2:4] = [0, 1]
        b["reports"][-1][3] = 1
        x = self.score(dict(schema="peakminer-numeric-1", unit=2**53, parts=[a, b]))
        self.assertEqual((x["raw_receipts"], x["counter_supported"], x["unconfirmed"]), (3, 2, 1))
        self.assertEqual((x["stale"], x["invalid"]), (1, 1))

    def test_bad_counter_bad_unit_missing_exposure(self):
        for v in (True, 0.0, 7, -1):
            d = fixture()
            d["parts"][0]["reports"][0][2] = v
            with self.assertRaises(ValueError):
                self.score(d)
        d = fixture()
        d["unit"] = float(2**53)
        with self.assertRaises(ValueError):
            self.score(d)
        with self.assertRaises(ValueError):
            rt.audit(fixture(), 121, self.review)

    def test_real_parser_and_gzip_reader(self):
        import gzip
        import json
        capture = rt.upstream(FOLDER, "prl_capture")
        data = """2026-01-01 00:00:00 INFO new job LOCAL_2097152
2026-01-01 00:01:00 ───
 0 RTX 5090 D v2 281.2 TH/s 0 / 0 53°C 57% 400W 702.0 GH/W 14001MHz 2800MHz 999mV
─── peakminer:v2.23.0
2026-01-01 00:01:01 accepted   GPU 0  lat 588ms  diff 9.01 PH  effort 1.1k%
"""
        first = capture.stamp(data)
        part = capture.load(SimpleNamespace(read_bytes=lambda: data.encode()), first, first + 65)
        d = fixture()
        d["parts"][0] = part
        payload = gzip.compress(json.dumps(d).encode())
        from unittest.mock import patch
        with patch.object(Path, "read_bytes", return_value=payload):
            replay = self.review.read("synthetic.json.gz")
        self.assertEqual(self.score(replay)["unconfirmed_before_restart"], 1)

    def test_random_ordinal_oracle(self):
        rng = random.Random(251228)
        for _ in range(64):
            ticks = sorted(rng.choices([1, 60, 61, 43199, 43200, 43203], k=40))
            a = session(0, 43205, 60, 43200, ticks)
            n = rng.randint(0, ticks.count(43200))
            a["reports"][-1][2] -= n
            b = session(43210, 86520, 43260, 86520, [86460, 86461])
            x = self.score(dict(schema="peakminer-numeric-1", unit=2**53, parts=[a, b]))
            expect = sum(60 < t <= 86460 for t in ticks[:a["reports"][-1][2]]) + 1
            self.assertEqual(x["counter_supported"], expect)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--validation-dir", type=Path, default=FOLDER)
    opts, rest = cli.parse_known_args()
    FOLDER = opts.validation_dir
    unittest.main(argv=sys.argv[:1] + rest)
