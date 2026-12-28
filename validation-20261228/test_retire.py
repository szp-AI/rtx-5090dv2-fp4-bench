"""CPU-only FIFO timing regressions. Add --node for identical JavaScript cases."""
from pathlib import Path
import json
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stream_meter as meter
import stream_protocol as protocol
import stream_review as review

STEP = 20_909_000
NS = 1_000_000_000
MS = 1_000_000
GUARD = 100_000
LONG = 86_096
NODE = "--node" in sys.argv
NODE_REPLAY = """
const fs = require('node:fs');
const {retirement} = require('./stream_exact.cjs');
if (typeof retirement !== 'function') throw Error('missing retirement export');
const {rows, doc, valid} = JSON.parse(fs.readFileSync(0, 'utf8'));
let passed = true;
try {
    if (doc === null) retirement(rows);
    else retirement(rows, doc);
} catch (error) {
    if (error.code !== 'ERR_ASSERTION' && error.name !== 'Error') throw error;
    passed = false;
}
if (passed !== valid) throw Error('unexpected FIFO timing decision');
"""


def timeline(n=16, *, host=False, premature=False):
    """Three outstanding transfers, then drain three without more submissions."""
    rows = []
    for j in range(n):
        t = j*STEP
        if premature:
            got, compared, signed = t+18*MS, t+19*MS, t+20*MS
        else:
            if j < n-3:
                got = (j+3)*STEP + 400_000
            else:
                got = (n-1)*STEP + (3, 4, 18)[j-(n-3)]*MS
            compared, signed = got+100_000, got+200_000
        events = [0, 0, 0] if host else [MS, 12*MS, 2*MS]
        rows.append([t+MS, t+2*MS, t+2_100_000, t+2_200_000,
                     got, compared, signed, *events])
    return rows


def monitor(n):
    """Synthetic checkpoint schedule, including both control sequences."""
    origin = 13*NS
    elapsed = STEP*n
    checks, samples = [], []

    def sample(t, force=False):
        if not force and t-samples[-1]["start_ns"] < 205_000_000:
            checks.append([t, -1])
            return
        j = len(samples)
        checks.append([t, j])
        power = 40 if j < 12 else 350
        energy = (samples[-1]["delta_mJ"] + (t-samples[-1]["start_ns"])*power//MS) if j else 0
        samples.append(dict(W=power, limit=400, enforced=400, C=50,
                            util=3 if j < 12 else 90, clock=2790, flags=0,
                            external=0, compute=0, new_mixed=0, retry_bad=0,
                            start_ns=t, e0_ns=t+10, e1_ns=t+40,
                            sample_ns=t+GUARD, delta_mJ=energy))

    for j in range(12):
        sample((j+1)*NS, True)
    sample(origin-950*MS, True)
    for j in range(5):
        sample(origin-900*MS+j*40*MS)
    sample(origin-MS, True)
    for j in range(n):
        sample(origin+j*STEP)
    sample(origin+elapsed-200_000, True)
    for j in range(5):
        sample(origin+elapsed+(j+1)*MS)
    sample(origin+elapsed+10*MS, True)
    sample(origin+elapsed+20*MS, True)
    return dict(mode="duration" if n == LONG else "pilot", synthetic=True,
                samples=samples, checkpoints=checks, rechecks=[], seen=True,
                final_check=True, after_release=True, origin_ns=origin,
                elapsed_ns=elapsed, after_join_ns=elapsed-300_000,
                end_ns=origin+elapsed+100*MS)


class Retirement(unittest.TestCase):
    def decision(self, valid, rows, doc=None):
        # Even the rejected examples satisfy the original timestamp and event
        # bounds. Only the FIFO and guard obligations distinguish them.
        mode = "host" if doc is None else doc["mode"]
        protocol.rows_ok(rows, mode, len(rows)*STEP)
        if doc is not None:
            self.assertLessEqual(meter.stream(doc, rows)["max_gap_ns"], NS)
            review.power(doc, len(rows))
            review.serial(rows)
        args = (rows,) if doc is None else (rows, doc)
        if valid:
            review.retirement(*args)
        else:
            self.assertRaises(ValueError, review.retirement, *args)
        if NODE:
            data = json.dumps(dict(rows=rows, doc=doc, valid=valid), separators=(",", ":"))
            subprocess.run(["node", "-e", NODE_REPLAY], cwd=HERE, input=data.encode("ascii"),
                           check=True, timeout=90)

    def test_same_rate_different_collection_order(self):
        # A synthetic time series only. No device result or receipt is generated.
        doc = monitor(LONG)
        good = timeline(LONG)
        score = protocol.summary(good, "duration", doc["elapsed_ns"])
        self.assertTrue(score["rate_threshold"])
        self.assertAlmostEqual(score["full_rate"], 3352.3299187297334)
        self.decision(True, good, doc)
        del good

        bad = timeline(LONG, premature=True)
        self.assertEqual(sum(row[4] < bad[min(j+2, LONG-1)][3]
                             for j, row in enumerate(bad)), LONG-1)
        self.assertEqual((bad[0][4], bad[2][3]), (18_000_000, 44_018_000))
        self.assertLess(bad[-20][4], protocol.DURATION)
        self.assertGreaterEqual(bad[-4][4], protocol.DURATION)
        self.assertTrue(protocol.threshold(len(bad), doc["elapsed_ns"]))
        self.decision(False, bad, doc)

    def test_host_queue_depth(self):
        rows = timeline(host=True)
        self.decision(True, rows)
        rows[0][4] = rows[2][3]
        self.decision(True, rows)
        rows[0][4] -= 1
        self.decision(False, rows)

    def test_sampled_and_skipped_checkpoint(self):
        doc = monitor(16)
        for k, delay in ((3, 0), (10, GUARD)):
            with self.subTest(submission=k):
                rows = timeline()
                stamp, idx = doc["checkpoints"][19+k]
                self.assertEqual(idx >= 0, delay > 0)
                end = stamp+delay-doc["origin_ns"]
                rows[k-3][4] = end
                self.decision(True, rows, doc)
                rows[k-3][4] -= 1
                # Without the monitor this is a valid sequence. With it, the
                # collection predates the preceding call to guard() returning.
                self.decision(True, [r[:7]+[0, 0, 0] for r in rows])
                self.decision(False, rows, doc)

    def test_drain_and_serial_compare(self):
        for host in (True, False):
            with self.subTest(host=host):
                doc = None if host else monitor(16)
                rows = timeline(host=host)
                rows[-3][4] = rows[-1][3]
                self.decision(True, rows, doc)
                rows[-3][4] -= 1
                self.decision(False, rows, doc)
                # Both receive times are after the final reference, yet the
                # next receive cannot occur while compare() is still running.
                rows = timeline(host=host)
                rows[-2][4] = rows[-3][5]
                self.decision(True, rows, doc)
                rows[-2][4] -= 1
                self.decision(False, rows, doc)


if __name__ == "__main__":
    unittest.main(argv=[arg for arg in sys.argv if arg != "--node"])
