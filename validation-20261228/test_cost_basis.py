"""Synthetic property tests for operation counts, sampled identities and counter extrema."""
from pathlib import Path
from fractions import Fraction as F
from random import Random
import unittest,sys
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import cycle_budget as c,panel_replay as p
class OperationCounts(unittest.TestCase):
    def test_nibbles(self):
        seen=[]
        for i in range(16):
            if i in p.CODES:
                q=p.columns(i);self.assertEqual(q,sorted(set(q)))
                self.assertEqual([q[0]+1,q[2]+1],[q[1],q[3]])
                seen.append(tuple(q))
            else:
                with self.assertRaises(ValueError):p.columns(i)
        self.assertEqual(len(set(seen)),6)
        self.assertEqual(p.operation_count()['logical_ops'],70093866270720)
        self.assertEqual(p.operation_count()['retained_fma'],17523466567680)
    def test_manifest_index(self):
        self.assertEqual(p.selected(48),[0,1,2])
        self.assertEqual(p.selected(64),[0,1,3])
        for bad in [0,True,47,32,49,172176]:
            with self.assertRaises(ValueError):p.selected(bad)
    def test_packed_matrices(self):
        try:import numpy
        except ImportError:self.skipTest('optional matrix replay requires NumPy')
        for e,i,a,b in [
            (0,0,'be8f9c8a3e2a5d2e63f2a70967a52a07ecbfd8e921e26007133f425ba9f1c87f','cb54397e1c6975b859849f6c13ef8e7948ba571255cc233166cf488ec9d6bba4'),
            (1,86079,'7f3bf99e423934f1efc0d49c1a9dbbe6626db99774ec9653495f36f6dd055203','b34ffffa852d9f96fee5560b7eba747e73d45949de8c88d892de16461ed0cafc')]:
            x,y=p.compose(i,e,blocks=6)
            self.assertEqual([p.sha(x),p.sha(y)],[a,b])
    def test_receipt_copies(self):
        raw=bytearray(1664)
        self.assertEqual(p.inspect_receipts(raw,0)['batch_output'],'0'*64)
        for pos in [32,15*96+64,1536,1568,1601,1663]:
            raw[pos]=3
            with self.assertRaises(ValueError):p.inspect_receipts(raw,0)
            raw[pos]=0
        with self.assertRaises(ValueError):p.inspect_receipts(raw,1)
    def test_optimistic_inequality(self):
        rng=Random(6743)
        for i in range(100):
            rows=[]
            for j in range(1+i%8):
                elapsed=rng.randrange(12*10**9,16*10**9)
                active=rng.randrange(8*10**9,elapsed+1)
                rows.append((elapsed,active,c.T,rng.randrange(19*10**6,38*10**6),j))
            q=c.ratios(rows)
            cross=max(F(c.T*32768*a[0],1000*a[3]*b[1]) for a in rows for b in rows)
            self.assertEqual(float(cross),q['marginal_full'])
            self.assertEqual(cross>=3352,q['reaches'])
            self.assertLessEqual(q['pooled_full'],q['marginal_full'])
    def test_threshold(self):
        for dt in [-1,0,1]:
            z=c.ratios([(3352*1000+dt,327680,c.T,c.T//10,0)])
            self.assertEqual(z['reaches'],dt>=0)
        for bad in [(1,2,c.T,123,0),(1,1,c.T-1,5,0),(1,0,c.T,4,0),(4,3,c.T,0,0),(5,2,c.T,1,False)]:
            with self.assertRaises(ValueError):c.ratios([bad])
if __name__=='__main__':unittest.main()

