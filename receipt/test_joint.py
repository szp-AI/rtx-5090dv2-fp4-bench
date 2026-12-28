"""End-to-end tests of two local projections. Synthetic data only."""
import argparse
from copy import deepcopy
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import clock_tail as c
from test_clock_tail import EPOCH, LEFT, fixture, one, project, session
from test_snapshot import exact_end, later_process, mixed, L, R

FOLDER = c.rt.DEFAULT


class Joint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review = c.rt.upstream(FOLDER)

    def run_node(self, doc, series, steps, result=None, reject=None):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            rel, absolute, clock, expected = (root/name for name in ("r.gz", "s", "c", "p"))
            rel.write_bytes(gzip.compress(json.dumps(doc).encode()))
            absolute.write_text(json.dumps(series), encoding="utf8")
            clock.write_text(json.dumps(steps), encoding="utf8")
            args = ["node", HERE/"fixed_check.cjs", rel, str(EPOCH), absolute, clock, str(LEFT)]
            if result is not None:
                expected.write_text(json.dumps(result), encoding="utf8")
                args.append(expected)
            p = subprocess.run(args, capture_output=True, text=True, timeout=20)
            if reject:
                self.assertNotEqual(p.returncode, 0)
                self.assertEqual(p.stdout, "")
                self.assertIn(reject, p.stderr)
                return
            self.assertEqual(p.returncode, 0, p.stderr)
            out = json.loads(p.stdout)
            self.assertEqual(len(out["hourly"]), 24)
            self.assertIsNone(out["qualified"])
            self.assertIsNone(out["pool_verified"])
            return out

    def check(self, doc, other=None):
        s, m = project(other or doc)
        result = c.compare(doc, EPOCH, s, m, LEFT, c.DAY, self.review)
        out = self.run_node(doc, s, m, result)
        self.assertEqual(out["hourly"], result["hourly"])
        return result

    def refuse(self, doc, series, steps, why):
        with self.assertRaises(ValueError):
            c.compare(doc, EPOCH, series, steps, LEFT, c.DAY, self.review)
        self.run_node(doc, series, steps, reject=why)

    def test_hours_and_mutations(self):
        d = one([L-1, L, L+3600, L+3601, L+3601, R, R+1])
        d["parts"][0]["reports"][1][1] = None
        result = self.check(d)
        rows = result["hourly"]
        self.assertEqual([r["accepted"] for r in rows], [1, 2]+[0]*21+[1])
        self.assertEqual(rows[0]["unpaired_s"], 60)
        self.assertEqual(result["accepted"], result["supported"])
        s, m = project(d)
        # Preserve the daily totals. Their equality does not imply equal hours.
        rows[0], rows[1] = rows[1], rows[0]
        self.run_node(d, s, m, result, "hourly disagreement")
        del result["hourly"]
        self.run_node(d, s, m, result, "hourly disagreement")

    def test_restart_with_unresolved_tail(self):
        d = fixture()
        d["parts"][0]["outcomes"].append([43202, "ok", 15, None])
        x = self.check(d)
        self.assertEqual((x["accepted"], x["supported"], x["unconfirmed_before_restart"]),
                         (3837, 3836, 1))
        self.assertEqual(x["gap_s"], 5)
        self.assertEqual(x["unpaired_s"], 55)
        self.assertEqual(x["hourly"][11]["gap_s"], 5)
        self.check(mixed())

    def test_snapshot_timing(self):
        d = exact_end()
        a = deepcopy(d)
        a["parts"].append(later_process())
        self.assertIsNone(self.check(d, a)["clock_sensitivity"])
        d = one([L, R])
        a = deepcopy(d)
        a["parts"][0]["outcomes"].append([R+120, "ok", 1, None])
        self.assertEqual(self.check(a, d)["accepted"], 1)
        a["parts"].append(later_process())
        d["parts"].append(later_process())
        d["parts"][0]["reports"].pop()
        self.refuse(a, *project(d), "closed session changed")

    def test_gap_at_day_end(self):
        # A later process demonstrates capture beyond R, but provides no
        # support for the previous process's final unreported receipt.
        d = one([])
        d["parts"] = [session(0, R-25, L, R-60, [R-70, R-26]), later_process()]
        x = self.check(d)
        self.assertEqual((x["accepted"], x["supported"], x["unconfirmed_before_restart"]),
                         (2, 1, 1))
        self.assertEqual((x["gap_s"], x["unpaired_s"]), (25, 35))
        self.assertIsNone(x["clock_sensitivity"])

    def test_touching_sessions(self):
        d = one([])
        d["parts"] = [session(0, L+60, L, L+60, [L+60]),
                      session(L+60, R, L+120, R, [L+60, L+60])]
        x = self.check(d)
        self.assertEqual((x["accepted"], x["shared_seconds"]), (3, 1))

    def test_argument_and_counter_precision(self):
        d = one([L+1, R])
        s, m = project(d)
        d["binding"] = {"epoch": EPOCH+1}
        self.refuse(d, s, m, "epoch disagreement")
        d["binding"]["epoch"] = EPOCH
        d["unit"] += 1
        self.refuse(d, s, m, "work unit")
        d["unit"] -= 1
        s[0]["reports"][-1][2] = 2.0
        self.refuse(d, s, m, "cumulative fields")

    def test_incomplete_day(self):
        d = one([])
        d["parts"] = [session(0, R-1, L, R-60, [L+1])]
        self.refuse(d, *project(d), "incomplete fixed day")

    def test_optional_detail_and_meter(self):
        d = mixed()
        s, m = project(d)
        s[0]["reasons"] = ["closed", "other"]
        s[0]["latency_ms"] = [ms for _, k, ms, _ in d["parts"][0]["outcomes"]
                              if k not in ("closed", "error")]
        x = c.compare(d, EPOCH, s, m, LEFT, c.DAY, self.review)
        self.run_node(d, s, m, x)
        for key, reason in (("latency_ms", "event latency"), ("reasons", "error kind"),
                            ("reports", "display presence")):
            altered = deepcopy(s)
            if key == "latency_ms":
                altered[0][key][1] += 1
            elif key == "reasons":
                altered[0][key].reverse()
            else:
                altered[0][key][1][1] = None
            self.refuse(d, altered, m, reason)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--validation-dir", type=Path, default=FOLDER)
    opts, rest = cli.parse_known_args()
    FOLDER = opts.validation_dir
    unittest.main(argv=sys.argv[:1]+rest)
