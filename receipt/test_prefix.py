"""Synthetic common-prefix tests. Run with python -I -B test_prefix.py.

The projection preserves the order of event lines, but an equal-second
report's insertion point is unknown. A missing joint cut signals ambiguity.
It does not reorder the source or determine a corrected receipt count.
"""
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
RECEIPT = HERE
VALIDATION = None


def event(t, kind):
    return [t, kind, None if kind in ('closed', 'error') else 30, None]


def totals(events):
    return [sum(row[1] == kind for row in events) for kind in ('ok', 'invalid')]


def restart(f, kinds, cut):
    d = f.fixture(3836)
    p = d['parts'][0]
    tied = [event(43200,k) for k in kinds]
    p['reports'][-1][2:4] = totals(p['outcomes'] + tied[:cut])
    p['outcomes'].extend(tied)
    return d


def boundary(f, t, kinds, cut):
    left = f.LEFT-f.EPOCH
    right = left+f.c.DAY
    d = f.one([])
    tied = [event(t,k) for k in kinds]
    p = f.session(0, right, left, right, [], tied)
    for row in p['reports']:
        row[2:4] = totals(tied if row[0] > t else tied[:cut] if row[0] == t else [])
    d['parts'] = [p]
    return d


class JointCut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(RECEIPT))
        import test_clock_tail as f
        cls.f = f
        cls.c = f.c
        cls.review = cls.c.rt.upstream(VALIDATION or cls.c.rt.DEFAULT)
        cls.left = f.LEFT-f.EPOCH
        cls.right = cls.left+cls.c.DAY

    def node(self, d, s, m, expected):
        with TemporaryDirectory(dir=HERE) as temp:
            rel, absolute, clock, result = [Path(temp)/name for name in ('r.gz','s','c','p')]
            rel.write_bytes(gzip.compress(json.dumps(d).encode()))
            absolute.write_text(json.dumps(s),encoding='utf8')
            clock.write_text(json.dumps(m),encoding='utf8')
            args = ['node', RECEIPT/'fixed_check.cjs', rel, str(self.f.EPOCH), absolute,
                    clock, str(self.f.LEFT)]
            if expected is not None:
                result.write_text(json.dumps(expected),encoding='utf8')
                args.append(result)
            return subprocess.run(args,capture_output=True,text=True,timeout=20)

    def verify(self, d, fault=None):
        s, m = self.f.project(d)
        original = deepcopy((d,s,m))
        raw = sum(self.left < t <= self.right and k == 'ok' for p in d['parts']
                  for t,k,*_ in p['outcomes'])
        def full():
            return self.c.compare(d,self.f.EPOCH,s,m,self.f.LEFT,self.c.DAY,self.review)
        def relative():
            return self.c.rt.audit(d,self.left,self.review)
        if fault:
            # Run each path even when the previous implementation accepts the input.
            node = self.node(d,s,m,None)
            with self.subTest(path='node'):
                self.assertNotEqual(node.returncode,0)
                self.assertEqual(node.stdout,'')
                if fault == 'ambiguous':
                    self.assertIn('ambiguous',node.stderr.lower())
                    self.assertNotIn('3837',node.stderr)
            for name, evaluate in [('python',full),('relative',relative)]:
                with self.subTest(path=name):
                    with self.assertRaises(ValueError) as exc:
                        evaluate()
                    if fault == 'ambiguous':
                        self.assertIn('ambiguous',str(exc.exception).lower())
                        self.assertNotIn('3837',str(exc.exception))
            self.assertEqual(original,(d,s,m))
            return raw
        day = full()
        local = relative()
        node = self.node(d,s,m,day)
        self.assertEqual(node.returncode,0,node.stderr)
        self.assertEqual(json.loads(node.stdout)['hourly'],day['hourly'])
        self.assertEqual(raw,day['accepted'])
        self.assertEqual(raw,local['raw_receipts'])
        self.assertEqual(day['supported'],local['counter_supported'])
        self.assertIsNone(day['qualified'])
        self.assertIsNone(day['pool_verified'])
        self.assertEqual(original,(d,s,m))
        return day

    def test_incompatible_restart_at_threshold(self):
        d = restart(self.f,['invalid','ok'],0)
        p = d['parts'][0]
        p['reports'][-1][2] += 1
        # Exhaust all insertion points in the recorded equal-second order.
        self.assertNotIn(p['reports'][-1][2:4],
                         [totals(p['outcomes'][:i]) for i in range(len(p['outcomes'])-2,
                                                                    len(p['outcomes'])+1)])
        self.assertEqual(self.verify(d,'ambiguous'),3837)
        control = restart(self.f,['ok','invalid'],1)
        self.assertEqual(control['parts'][0]['reports'],p['reports'])
        self.assertEqual(self.verify(control)['supported'],3837)

    def test_alternating_and_untracked_kinds(self):
        kinds = ['stale','invalid','ok','closed','invalid','error','ok','stale']
        for cut in range(len(kinds)+1):
            with self.subTest(cut=cut):
                d = self.verify(restart(self.f,kinds,cut))
                self.assertEqual((d['accepted'],d['invalid'],d['stale'],d['errors']),(3838,2,2,2))
                self.assertEqual(d['supported'],3836+kinds[:cut].count('ok'))

    def test_first_and_final_report(self):
        for t in [self.left,self.right]:
            for earlier,later in [('ok','invalid'),('invalid','ok')]:
                with self.subTest(t=t,earlier=earlier):
                    d = boundary(self.f,t,[earlier,later],1)
                    good = self.verify(d)
                    self.assertEqual(good['accepted'],int(t==self.right))
                    row = d['parts'][0]['reports'][0 if t==self.left else -1]
                    row[2:4] = row[2:4][::-1]
                    self.verify(d,'ambiguous')

    def test_neighbor_seconds_and_bad_counts(self):
        t = self.left+60
        d = self.f.one([])
        p = d['parts'][0]
        p['outcomes'] = [event(t-1,'invalid'), event(t,'stale'), event(t,'ok'),
                         event(t+1,'invalid'), event(t+1,'ok')]
        for row in p['reports']:
            row[2:4] = totals([v for v in p['outcomes'] if v[0] <= row[0]])
        for accepted in (0,1):
            p['reports'][1][2] = accepted
            self.assertEqual(self.verify(d)['supported'],2)
        for counts in ([1,0],[1,2],[2,1]):
            with self.subTest(counts=counts):
                p['reports'][1][2:4] = counts
                self.verify(d,'counter')

    def test_separate_last_second_outside_day(self):
        # The two projections need not see every line appended during the
        # final report second after R. Each must still admit its own cut.
        t = self.right+120
        old = self.f.one([self.left+1,self.right,t])
        newer = deepcopy(old)
        events = newer['parts'][0]['outcomes']
        events.append(event(t,'invalid'))
        bad = deepcopy(newer)
        flipped = bad['parts'][0]['outcomes']
        flipped[-2:] = flipped[-2:][::-1]
        self.assertEqual(newer['parts'][0]['reports'],bad['parts'][0]['reports'])
        for other, ambiguous in [(newer,False),(bad,True)]:
            for first,second in [(old,other),(other,old)]:
                with self.subTest(ambiguous=ambiguous,relative_is_old=first is old):
                    s,m = self.f.project(second)
                    original = deepcopy((first,s,m))
                    def score():
                        return self.c.compare(first,self.f.EPOCH,s,m,self.f.LEFT,
                                              self.c.DAY,self.review)
                    if ambiguous:
                        node = self.node(first,s,m,None)
                        self.assertNotEqual(node.returncode,0)
                        self.assertEqual(node.stdout,'')
                        self.assertIn('ambiguous',node.stderr.lower())
                        with self.assertRaisesRegex(ValueError,'ambiguous'):
                            score()
                    else:
                        day = score()
                        self.assertEqual((day['accepted'],day['supported']),(2,2))
                        node = self.node(first,s,m,day)
                        self.assertEqual(node.returncode,0,node.stderr)
                    self.assertEqual(original,(first,s,m))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(add_help=False)
    cli.add_argument('--receipt-dir',type=Path,default=HERE)
    cli.add_argument('--validation-dir',type=Path)
    args, rest = cli.parse_known_args()
    RECEIPT, VALIDATION = args.receipt_dir.resolve(), args.validation_dir
    unittest.main(argv=[sys.argv[0],*rest])
