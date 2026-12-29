"""Exact artificial placements, independent of the measurement archive."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from predecessor import bound, fifo, conflicts, RATES


class TestPredecessor(unittest.TestCase):
    def test_placements(self):
        # Place two kernels with independently chosen preceding gaps on an
        # absolute grid. The last preparation can intersect either or both.
        unit = 100_000
        count = 0
        for k0,k1,g0,g1,p,u in product((4,11),(3,12),(0,2,7),(0,5,13),
                                       (0,1,3,8,14,26),(1,5,19)):
            starts = [60,60+k0+g0,60+k0+g0+k1+g1]
            stops = [60+k0,starts[1]+k1,starts[2]+9]
            left = starts[-1]-p-u
            exact = [len(set(range(left,left+u)) & set(range(x,y)))
                     for x,y in zip(starts,stops)]
            # Two early preparations at [0,1] and [1,2].
            r = [[0]*8+[1,59,k0,1,1], [0]*8+[1,starts[1]-2,k1,1,1],
                 [0]*8+[u,p,9,1,1]]
            r[-1][5] = stops[-1]+2
            r = [[x*unit for x in row] for row in r]
            for t in RATES:
                total,one,two,g = bound(r,t)
                self.assertLessEqual(one,exact[1]*unit*1000)
                self.assertLessEqual(two,exact[0]*unit*1000)
                self.assertGreaterEqual(g,(g0+g1)*unit*1000)
                self.assertGreaterEqual(total,u*unit*1000)
                count+=1
        self.assertEqual(count,2592)

    def test_shared_gap(self):
        # The same gap costs both lag-two intersections three units each.
        unit = 1_000_000
        rows = [[0]*8+[u,p,10,1,1] for u,p in [(1,59),(1,68),(10,10),(10,10)]]
        rows[-1][5] = 105
        rows = [[v*unit for v in row] for row in rows]
        _,_,two,_ = bound(rows,0)
        self.assertLessEqual(two,14*unit*1000)
        self.assertGreater(two,13*unit*1000)

    def test_fifo(self):
        rows = [[0]*14 for _ in range(3)]
        for i,v in enumerate(rows):
            v[1] = i*21_000_000
            v[5] = v[1]+(60 if i%2==0 else 24)*1_000_000
            v[10] = 20_000_000
            v[12] = 2_000_000
        self.assertTrue(all(fifo(rows,t) for t in (False,True)))
        self.assertEqual(conflicts(rows),0)
        rows[0][11] = 36_000_000
        self.assertFalse(any(fifo(rows,t) for t in (False,True)))
        rows[1][5] = 60_000_000
        rows[2][5] = 69_000_000
        self.assertEqual(conflicts(rows),1)
        self.assertFalse(fifo(rows,True))

    def test_impossible(self):
        with self.assertRaises(ValueError):
            bound([[0]*10+[10_000,0,0]]*3,0)


if __name__ == '__main__':
    unittest.main()
