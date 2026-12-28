"""CPU-only regression. Run python -I -B test_energy.py [ROOT] with the public R38 files."""
import argparse
from copy import deepcopy
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import energy


class EnergyTests(unittest.TestCase):
    root = energy.ROOT

    @classmethod
    def setUpClass(cls):
        cls.ds = energy.load(cls.root)
        cls.result = energy.report(cls.root)

    def test_published_windows(self):
        self.assertIsNone(self.result['qualified'])
        self.assertEqual([s['energy_mJ'] for s in self.result['individual']],
                         [8349925, 8149277, 8179244, 8412266])
        for tag, mj, ns, event, watts, mhz, tops in (
            ('q0', 16762191, 42164444500, 42135319313, 399.090732056, 2888.79545455, 2287.452405273),
            ('Or4x1s0O1', 16328521, 42122597500, 42094173976, 388.761893672, 2894.31818182, 2289.724891455),
        ):
            r = self.result['pooled'][tag]
            self.assertEqual((r['timed_launches'], r['excluded_warm_launches']), (1376, 96))
            self.assertEqual((r['energy_mJ'], r['wall_ns'], r['event_ns']), (mj, ns, event))
            self.assertEqual((r['sample_count'], r['reason_4_count']), (44, 42))
            self.assertAlmostEqual(r['nominal_meter_W'], watts)
            self.assertAlmostEqual(r['sample_mean_MHz'], mhz)
            self.assertAlmostEqual(r['wall_TOPS'], tops)

    def test_endpoint_corners(self):
        for d in self.ds:
            m = d['meter']
            for lag in (0, 5):
                # Intersect and union all four endpoint scenarios independently.
                certain, possible = set(range(12, 184)), set()
                for x, y in product((-1, 1), repeat=2):
                    a = m['a'] + x*m['call_ns'][0] - lag*1_000_000
                    b = m['b'] + y*m['call_ns'][1] - lag*1_000_000
                    for i, (s, e, _) in enumerate(d['blocks']):
                        overlap = min(b, e)-max(a, s)
                        if overlap > 0:
                            possible.add(i)
                        if overlap < e-s:
                            certain.discard(i)
                self.assertEqual((len(certain), len(possible)), (170 if not lag else 171, 172))
                work = energy.bounds(d, lag)['work']
                self.assertEqual((work['min_launches'], work['max_launches']),
                                 (4*len(certain), 4*len(possible)))

    def test_zero_lag_intervals(self):
        zero = self.result['lag_scan'][0]
        for side, (low, high) in zip(zero['sides'] + [zero['pooled']], (
            (1.254791545327, 3.537840578014), (1.626144489487, 3.900607617164),
            (1.441158574921, 3.719898688995),
        ), strict=True):
            lo, hi = side['Or4_savings_percent']
            self.assertAlmostEqual(lo, low, places=10)
            self.assertAlmostEqual(hi, high, places=10)
        rates = zero['pooled']['J_per_equivalent_launch']
        for tag, joules in (('q0', 16762.191), ('Or4x1s0O1', 16328.521)):
            self.assertAlmostEqual(rates[tag][0], joules/1376)
            self.assertAlmostEqual(rates[tag][1], joules/1360)

    def test_warmup_and_unknown(self):
        scans = self.result['lag_scan']
        self.assertEqual([s['lag_ms'] for s in scans], [0, 25, 50, 100, 200, 500, 1000])
        for s in scans[1:]:
            self.assertIsNone(s['pooled'])
            self.assertEqual(s['sides'], [None, None])
            for w in s['windows']:
                self.assertEqual(w['reason'], 'warmup_possible')
                self.assertIsNone(w['work'])
        mixed = [energy.bounds(d, 6) for d in self.ds]
        self.assertEqual(sum(w['work'] is None for w in mixed), 3)
        self.assertIsNone(energy.compare(mixed))

    def test_record_edges(self):
        d = deepcopy(self.ds[0])
        m = d['meter']
        self.assertEqual(energy.bounds(d, 2000)['reason'], 'outside_record')
        with self.assertRaises(ValueError):
            energy.bounds(d, -1)
        m['a'] = d['blocks'][11][1]+m['call_ns'][0]
        m['b'] = d['end_ns']-m['call_ns'][1]
        self.assertIsNone(energy.bounds(d, 0)['reason'])
        m['a'] -= 1
        self.assertEqual(energy.bounds(d, 0)['reason'], 'warmup_possible')
        m['a'] += 1
        m['b'] += 1
        self.assertEqual(energy.bounds(d, 0)['reason'], 'outside_record')
        m['b'] = d['blocks'][12][1]-1
        self.assertEqual(energy.bounds(d, 0)['reason'], 'no_guaranteed_work')

    def test_invalid_data(self):
        for key, mutation in (
            ('batch count', lambda d: d.update(warm_batches=11)),
            ('overlap', lambda d: d['blocks'][12].__setitem__(0, d['blocks'][11][1]-1)),
            ('timing', lambda d: d.update(event_ns=d['event_ns']+1)),
            ('energy', lambda d: d['meter'].update(mJ=[0, 0])),
            ('readback', lambda d: d['readback']['errors'].__setitem__(-1, 1)),
            ('unequal work', lambda d: d['work'].update(ops=1)),
        ):
            d = deepcopy(self.ds[0])
            mutation(d)
            with self.assertRaisesRegex(ValueError, key):
                energy.validate(d, 0, 'q0')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', nargs='?', type=Path, default=energy.ROOT)
    EnergyTests.root = parser.parse_args().root
    unittest.main(argv=[sys.argv[0]])
