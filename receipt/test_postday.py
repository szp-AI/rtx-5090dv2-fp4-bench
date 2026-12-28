"""Synthetic fixed-day replays with a newly started process after the window.

Run with python -I -B test_postday.py. Node receives only in-memory fixtures.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest

HERE = Path(__file__).resolve().parent
RECEIPT = HELPERS = HERE
VALIDATION = None
L, R = 60, 86460
HITS = [80+22*j for j in range(3837)]

# Exercise the actual Node CLI, including its compressed input and JSON
# token checks. Only the synthetic arguments are intercepted.
NODE = """
const fs = require('node:fs'), z = require('node:zlib');
const [d, s, m] = JSON.parse(fs.readFileSync(0, 'utf8'));
const [path, epoch, anchor] = process.argv.slice(1);
const data = {rel:z.gzipSync(d), abs:Buffer.from(s), clock:Buffer.from(m)};
const read = fs.readFileSync;
fs.readFileSync = (p,...args) => Object.hasOwn(data,p) ? data[p] : read(p,...args);
process.argv = ['node',path,'rel',epoch,'abs','clock',anchor];
require(path);
"""


class Postday(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path[:0] = [str(RECEIPT), str(HELPERS)]
        import clock_tail as c
        import test_clock_tail as f
        if Path(c.__file__).resolve() != RECEIPT/"clock_tail.py" or f.c is not c:
            raise AssertionError("receipt source")
        cls.c, cls.f = c, f
        cls.review = c.rt.upstream(VALIDATION or c.rt.DEFAULT)
        capture = c.rt.upstream(VALIDATION or c.rt.DEFAULT, "prl_capture")
        # Real parser, synthetic lines. The first report has not appeared.
        raw = (b"2026-01-02 00:01:01 INFO new job LOCAL_2097152\n"
               b"2026-01-02 00:01:03 INFO running\n")
        start = capture.stamp("2026-01-01 00:00:00")
        cls.blank = capture.load(SimpleNamespace(read_bytes=lambda: raw), start, start+R+4)

    def day(self, stop=R, last=None, tail=False):
        ticks = HITS + ([R] if tail else [])
        extra = [[95, "invalid", 15, None], [R-1, "stale", 12, None],
                 [R, "closed", None, None]]
        p = self.f.session(0, stop if last is None else last, L, stop, ticks, extra)
        for row in p["reports"]:
            row[3] = int(row[0] >= 95)
            if tail and row[0] == R:
                row[2] -= 1  # Receipt at R after the report in that second.
        return dict(schema="peakminer-numeric-1", unit=self.c.UNIT, parts=[p])

    def append(self, doc, first):
        d = deepcopy(doc)
        d["parts"].append(dict(self.blank, first=first, last=first+2, jobs=[first]))
        return d

    def arguments(self, a, b):
        f, c = self.f, self.c
        series = [dict(a=p["first"]+f.EPOCH, z=p["last"]+f.EPOCH,
                       reports=[[r[0]+f.EPOCH,*r[1:]] for r in p["reports"]],
                       events=[[t+f.EPOCH,c.NAMES[k]] for t,k,*_ in p["outcomes"]])
                  for p in b["parts"]]
        # No job, status or successor timestamp may extend this span.
        ticks = [row[0] for p in series for row in p["reports"]]
        span = ticks[-1]-ticks[0] if ticks else 0
        clock = dict(ticks_per_second=c.HZ, span_ticks=span*c.HZ, steps=[])
        return a, f.EPOCH, series, clock, f.LEFT, c.DAY, self.review

    def node(self, args):
        doc, epoch, series, clock, anchor = args[:5]
        payload = json.dumps([json.dumps(obj) for obj in (doc, series, clock)])
        return subprocess.run(["node", "-e", NODE, RECEIPT/"fixed_check.cjs",
                               str(epoch), str(anchor)], input=payload, text=True,
                              capture_output=True, timeout=20)

    def valid(self, a, b, *, tail=0, restart=0, padded=False):
        args = self.arguments(a, b)
        before = deepcopy(args[:6])
        result = self.c.compare(*args)
        node = self.node(args)
        self.assertEqual(node.returncode, 0, node.stderr)
        other = json.loads(node.stdout)
        for key in ("hourly", "accepted", "supported", "unresolved", "invalid", "stale",
                    "errors", "gap_s", "unpaired_s", "unconfirmed_before_restart",
                    "unconfirmed_in_final_report_second", "qualified", "pool_verified"):
            self.assertEqual(result[key], other[key], key)
        self.assertEqual((result["accepted"], result["supported"], result["unresolved"]),
                         (3837+tail, 3837, tail))
        self.assertEqual((result["unconfirmed_before_restart"],
                          result["unconfirmed_in_final_report_second"]), (restart, tail))
        self.assertEqual((result["invalid"], result["stale"], result["errors"]), (1, 1, 1))
        self.assertEqual((result["gap_s"], result["unpaired_s"], result["sessions"]), (0, 0, 1))
        self.assertIsNone(result["qualified"])
        self.assertIsNone(result["pool_verified"])
        if padded:
            self.assertEqual(result["clock_status"], "conditional")
            self.assertEqual(result["clock_sensitivity"]["elapsed_receipt_range"], [3837,3837])
        else:
            self.assertIsNone(result["clock_sensitivity"])
        self.assertEqual(before, args[:6])
        return result

    def reject(self, a, b):
        args = self.arguments(a, b)
        node = self.node(args)
        with self.subTest(path="node"):
            self.assertNotEqual(node.returncode, 0)
            self.assertEqual(node.stdout, "")
        with self.subTest(path="python"):
            self.assertRaises(ValueError, self.c.compare, *args)

    def test_parser_and_just_started_successor(self):
        self.assertEqual(self.blank, dict(first=R+1, last=R+3, jobs=[R+1],
                                          reports=[], outcomes=[], version=None))
        old = self.day(tail=True)
        newer = self.append(old, R+1)
        self.review.validate(newer)
        for a, b, count in ((old,old,0), (old,newer,1), (newer,old,1), (newer,newer,1)):
            with self.subTest(lengths=(len(a["parts"]),len(b["parts"]))):
                self.valid(a, b, tail=1, restart=count)
        local = self.c.rt.audit(newer, L, self.review)
        self.assertEqual((local["raw_receipts"], local["counter_supported"],
                          local["unconfirmed_before_restart"]), (3838,3837,1))

    def test_multiple_empty_successors_and_real_padding(self):
        d = self.day(R+120)
        more = self.append(self.append(d, R+121), R+124)
        for a, b in ((more,d), (d,more), (more,more)):
            self.valid(a, b, padded=True)

    def test_missing_day_endpoint(self):
        d = self.append(self.day(R-60, R), R+1)
        self.reject(d, d)
        self.assertRaises(ValueError, self.c.rt.audit, d, L, self.review)
        empty = deepcopy(d)
        empty["parts"] = [dict(self.blank, first=0, jobs=[0])]
        self.reject(empty, empty)

    def test_trailing_jobs_never_supply_coverage(self):
        old = self.day()
        for d in (self.append(old, R), self.append(self.append(old, R), R+3)):
            self.reject(d, d)
        added = self.append(old, R+1)
        args = self.arguments(added, added)
        args[3]["span_ticks"] += 3*self.c.HZ
        self.assertRaises(ValueError, self.c.compare, *args)
        node = self.node(args)
        self.assertNotEqual(node.returncode, 0)
        self.assertEqual(node.stdout, "")

    def test_bad_empty_suffix(self):
        old = self.day()
        for name, first, patch in (
                ("at_R", R, {}), ("overlap", R-1, {}), ("bad_order", R+1, dict(last=R)),
                ("event", R+1, dict(outcomes=[[R+1,"stale",11,None]])),
                ("accepted", R+1, dict(outcomes=[[R+1,"ok",11,None]]))):
            with self.subTest(name=name):
                bad = self.append(old, first)
                bad["parts"][-1].update(patch)
                self.reject(old, bad)
                self.reject(bad, old)
                self.assertRaises(ValueError, self.c.rt.audit, bad, L, self.review)
        # Job and version metadata exist only in the relative projection.
        for patch in (dict(jobs=[]), dict(jobs=[R+4]), dict(version="2.23.0")):
            bad = self.append(old, R+1)
            bad["parts"][-1].update(patch)
            self.reject(bad, old)

    def test_one_sided_close_with_later_report(self):
        short = self.day(tail=True)
        complete = self.day(R+60, tail=True)
        complete["parts"].append(self.f.session(R+61, R+181, R+121, R+181, []))
        for a, b in ((short, complete), (complete, short)):
            self.valid(a, b, tail=1, restart=0)
        local = self.c.rt.audit(complete, L, self.review)
        self.assertEqual((local["counter_supported"],local["unconfirmed_before_restart"]),
                         (3838,0))

    def test_open_snapshot_cannot_outlive_closed_process(self):
        for name, stop, late in (("end", R+10, self.day(R, R+11)),
                                 ("report", R+60, self.day(R+60))):
            closed = self.day(R, stop)
            closed["parts"].append(self.f.session(stop+1,stop+121,stop+61,stop+121,[]))
            for doc in (closed, late):
                self.review.Log(doc)
            with self.subTest(name=name):
                self.reject(closed, late)
                self.reject(late, closed)

    def test_one_sided_prefix_at_last_observed_second(self):
        # A report or event can appear later in the *same* second after R.
        # The same change strictly before the open snapshot's stop is invalid.
        for kind in ("event", "report"):
            t = R+60
            full = self.day(t if kind == "report" else R, t+2)
            if kind == "event":
                full["parts"][0]["outcomes"].append([t,"stale",10,None])
            closed = self.append(full, t+3)
            before = self.day(R, t)
            after = self.day(R, t+1)
            with self.subTest(kind=kind):
                self.valid(closed, before)
                self.valid(before, closed)
                self.reject(closed, after)
                self.reject(after, closed)

    def test_postday_conflicting_outcomes_and_direct_boundary(self):
        old = self.day(R, R+2)
        other = deepcopy(old)
        old["parts"][0]["outcomes"].append([R+2,"stale",18,None])
        other["parts"][0]["outcomes"].append([R+2,"invalid",18,None])
        closed = self.append(old, R+3)
        self.reject(closed, other)
        self.reject(other, closed)
        # Equal-second appends at R itself still affect the main ledger.
        same = self.append(self.day(tail=True), R+1)
        self.reject(self.day(), same)
        self.reject(same, self.day())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument("--receipt-dir", type=Path, default=HERE)
    cli.add_argument("--helpers-dir", type=Path)
    cli.add_argument("--validation-dir", type=Path)
    opts, more = cli.parse_known_args()
    RECEIPT = opts.receipt_dir.resolve()
    HELPERS = (opts.helpers_dir or RECEIPT).resolve()
    VALIDATION = opts.validation_dir
    unittest.main(argv=sys.argv[:1]+more)
