"""Synthetic controls. No GPU, pool, or miner calls."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
import crossed as c
import fp4_trial as f
import k780_trial as k
import test_trials as sim


class Crossed(unittest.TestCase):
    def make(self, kind, **params):
        return [list(c.synthetic(kind, j, **params)) for j in range(len(set(c.INPUTS[kind])))]

    def test_false_signal(self):
        examples = c.demo()['results']
        self.assertTrue(examples['fp4']['passes'][0]['legacy_nomination'])
        self.assertEqual(examples['fp4']['passes'][0]['positive_rotations'], 8)
        self.assertAlmostEqual(examples['fp4']['passes'][0]['wall_percent'], 100*3/125.5)
        self.assertAlmostEqual(examples['k780']['passes'][0]['wall_percent'], 100*.5/100.25)
        for kind, q in examples.items():
            self.assertEqual(q['matched_cells'], {'fp4': 512, 'k780': 128}[kind])
            self.assertIsNone(q['mining_rate'])
            self.assertIs(q['qualification'], False)
            for t in q['clocks'].values():
                self.assertEqual(t['percent'], 0)
                self.assertEqual(t['direction_percent'], [0, 0])
                self.assertFalse(any(t['input_percent']))

    def test_joint_and_speed(self):
        for kind in c.INPUTS:
            for gain in (0, 3000000, -3000000):
                runs = self.make(kind, gain=gain, joint=True)
                summary = c.tally(kind, 'probe', runs)
                for tm in summary['clocks'].values():
                    for value in [tm['percent'], *tm['direction_percent'], *tm['input_percent']]:
                        self.assertEqual((value > 0)-(value < 0), (gain > 0)-(gain < 0))

    def test_faults(self):
        for kind in c.INPUTS:
            for bad in (True, -1, len(set(c.INPUTS[kind]))):
                self.assertRaises(ValueError, c.inputs, kind, bad)
            a = self.make(kind)
            for bad in (a[:-1], a[::-1], [a[0]]*len(a)):
                self.assertRaises(ValueError, c.tally, kind, 'probe', bad)
            for key, value in [('history', 'zz'), ('bit', True), ('count', 3), ('wall_ns', 0)]:
                a = self.make(kind)
                a[-1][39][key] = value
                self.assertRaises(ValueError, c.tally, kind, 'probe', a)

    def test_fp4_raw(self):
        normal = f.checks
        for i in range(8):
            with patch.object(f, 'checks', lambda phase, pick: normal(phase, pick, i)):
                doc = sim.simulate('r61', 'c8x64')
            if i:
                doc['shift'] = i
            self.assertEqual(f.result(doc, 'r61', 'c8x64', i)['launches'], 644)
            self.assertRaises(ValueError, f.result, doc, 'r61', 'c8x64', (i+1)%8)
            doc['rows'][50]['errors'] = 1
            self.assertRaises(ValueError, f.result, doc, 'r61', 'c8x64', i)
        self.assertRaises(ValueError, list, normal('screen', None, 1))

    def test_k780_raw(self):
        normal = k.sections
        for i in (0, 1):
            with patch.object(k, 'sections', lambda other: normal(other, i)):
                doc, plan = sim.k780()
            if i:
                doc['shift'] = i
            self.assertEqual(k.checked(doc, plan, i)['timed_launches'], 1456)
            self.assertRaises(ValueError, k.checked, doc, plan, 1-i)
            doc['checks'][29]['guards'] = False
            self.assertRaises(ValueError, k.checked, doc, plan, i)


if __name__ == '__main__':
    unittest.main()
