"""In-memory replay of the c8x64 check-completion ambiguity.

Run python -I -B test_return_scope.py [ROOT].  ROOT contains r38, r60 and r61.
The only reads are published code and frozen host inputs. No device path.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve() if __name__ == '__main__' and len(sys.argv) == 2 else HERE.parent
sys.path.insert(0, str(ROOT / 'r38-timing'))
import screen_cost as cost
from test_residency import simulated_record

t = cost.trial


def fixture(root, profile=t.BALANCED, penalty_ns=125_000):
    """Return a fresh, complete synthetic receipt including its saved assessment."""
    plan = t.checks(Path(root).resolve())
    steps, _ = t.trial_plan(profile)
    rows = []
    for phase, index, side, pair, rot, pos, kib in steps:
        # Exact binary32 milliseconds. The 14 KiB body is slightly slower
        # everywhere. The existing test sampler adds 3 ms of checking per row.
        ns = 125_000 if phase == 'layout' else 30_000_000 + penalty_ns * (kib == 14)
        rows.append(dict(phase=phase, index=index, side=side, pair=pair, rotation=rot,
                         position=pos, tag=t.NAME, shared_bytes=kib*1024, count=1,
                         words=t.WORDS, errors=0, boundaries=True, wall_ns=ns,
                         inner_ns=ns-1000, event_ns=ns, raw_event_ms=ns/1_000_000))
    doc = simulated_record(plan, rows)
    doc.update(t.header(plan, profile))
    doc['assessment'] = t.verify(plan, doc, simulation=True)
    return doc


def limits(doc, j):
    """Exact inclusive bounds on one checked_ns, holding everything else fixed.

    The previous guard must finish strictly before checked_ns. The next row
    may start at checked_ns. The final forced guard must start strictly later.
    """
    stamp, k = doc['checkpoints'][14 + 2*j]
    exit_ns = stamp if k == -1 else doc['samples'][k]['sample_ns']
    rows = doc['rows']
    hi = (rows[j+1]['include_start'] if j+1 < len(rows)
          else doc['checkpoints'][-2][0]-1)
    return exit_ns+1, hi


def compress(doc, indices=None, *, tail_ns=1):
    """Return a copy with only selected simulated completion timestamps changed."""
    if doc['simulation'] is not True:
        raise ValueError('synthetic data only')
    out = deepcopy(doc)
    if indices is None:
        indices = [i for i, r in enumerate(doc['rows'][:-1])
                   if r['phase'] == 'score' and r['shared_bytes'] == 14*1024]
    for i in indices:
        out['rows'][i]['checked_ns'] = limits(doc, i)[0] - 1 + tail_ns
    return out


class CheckCompletion(unittest.TestCase):
    def test_scope(self):
        for profile, count, scored in [(t.ORIGINAL, 646, 512), (t.BALANCED, 1286, 1024)]:
            with self.subTest(profile=profile):
                d = fixture(ROOT, profile)
                self.assertEqual(len(d['rows']), count)
                self.assertEqual(len(d['checkpoints']), 2*count+15)
                saved = d['assessment']
                self.assertEqual(saved['status'], 'SCREEN_ONLY')
                self.assertFalse(saved['qualification'])
                self.assertTrue(saved['simulation'])
                self.assertRaisesRegex(ValueError, 'simulation marker', cost.analyze, ROOT, d)
                ref = cost.analyze(ROOT, d, simulation=True)
                self.assertEqual(len(ref['groups']), 8)
                self.assertFalse(any(g['ordering_changed'] for g in ref['groups']))
                for tail in (1, 1_500_000):
                    bad = compress(d, tail_ns=tail)
                    # Replay both the unchanged saved assessment and the
                    # separate per-arm accounting on a serialized copy.
                    replay = json.loads(json.dumps(bad, allow_nan=False))
                    got = cost.analyze(ROOT, replay, simulation=True)
                    self.assertEqual(replay['assessment'], saved)
                    self.assertEqual(got['span_ns'], ref['span_ns'])
                    self.assertTrue(all(g['ordering_changed'] for g in got['groups']))
                    moved = (scored//2 - int(d['rows'][-1]['shared_bytes'] == 14*1024))
                    delta = moved * (3_000_000 - tail)
                    diff = {k: got['all_rows'][k]-v for k, v in ref['all_rows'].items()}
                    self.assertEqual({k:v for k,v in diff.items() if v},
                                     dict(checked_ns=-delta, exit_ns=-delta, interslot_ns=delta))
                    for original, changed in zip(ref['groups'], got['groups']):
                        a, b = original['sums']
                        x, y = changed['sums']
                        self.assertGreater(a['checked_ns'], b['checked_ns'])
                        self.assertLess(x['checked_ns'], y['checked_ns'])
                        self.assertEqual(a['body_ns'], x['body_ns'])
                        self.assertEqual(b['body_ns'], y['body_ns'])

    def test_exact_endpoints(self):
        d = fixture(ROOT)
        plan = t.checks(ROOT)
        rows = d['rows']
        # The last row also has a movable endpoint. The energy bracket
        # remains fixed while checked_ns stays between the same two guards.
        selected = [next(i for i, r in enumerate(rows[:-1]) if r['phase'] == 'score'
                         and (d['checkpoints'][14+2*i][1] >= 0) == sampled)
                    for sampled in (False, True)] + [len(rows)-1]
        for i in selected:
            lo, hi = limits(d, i)
            self.assertLess(lo, rows[i]['checked_ns'])
            self.assertLess(rows[i]['checked_ns'], hi)
            for test in (lo-1, lo, hi, hi+1):
                with self.subTest(index=i, endpoint=test):
                    alt = deepcopy(d)
                    alt['rows'][i]['checked_ns'] = test
                    if lo <= test <= hi:
                        self.assertEqual(t.verify(plan, alt, simulation=True), d['assessment'])
                    else:
                        self.assertRaises(ValueError, t.verify, plan, alt, simulation=True)
        # The full box of allowed endpoints is separable. All minima and
        # all maxima can coexist, including skipped guards and the last row.
        for edge in (0, 1):
            alt = deepcopy(d)
            for j, r in enumerate(alt['rows']):
                r['checked_ns'] = limits(d, j)[edge]
            self.assertEqual(t.verify(plan, alt, simulation=True), d['assessment'])


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('root', type=Path, nargs='?', default=ROOT)
    args = cli.parse_args()
    ROOT = args.root.resolve()
    unittest.main(argv=sys.argv[:1])
