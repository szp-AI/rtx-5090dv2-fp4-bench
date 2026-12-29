"""Reject semantically bad loop records even without their outer file digests."""
from pathlib import Path
from copy import deepcopy
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import tile82 as b,registers82 as t,chains82 as a,search82 as s,choose82 as k
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.img=t.catalog()[11];cls.trace=t.read()[11]
    def test_record(self):
        q,x=self.img,self.trace
        self.assertEqual(a.loops(q,x)['shortest'],4)
        self.assertEqual(t.trace(q,t.decode(q,x)),x)
    def test_live_alias(self):
        x=deepcopy(self.trace)
        x[1][5]=3   # MOV copied R61 to R3 before first use
        self.assertEqual(a.loops(self.img,x),a.loops(self.img,self.trace))
        with self.assertRaises(ValueError):t.decode(self.img,x)
    def test_registers(self):
        for iy,col,bad in ((8,3,44),(8,0,44),(1,1,28),(8,1,8),(8,2,20),(1,4,2),(1,5,2),
                           (0,1,60),(2,0,2),(-1,0,0),(-3,0,3),(4,-1,0)):
            with self.subTest(index=iy,field=col,value=bad):
                x=deepcopy(self.trace)
                self.assertNotEqual(x[iy][col],bad)
                x[iy][col]=bad
                with self.assertRaises(ValueError):a.loops(self.img,x)
    def test_boundaries(self):
        for field in ('start','end','mma','count','pads'):
            q=deepcopy(self.img);q['loop'][field]+=1
            with self.assertRaises(ValueError):a.loops(q,self.trace)
        for field in ('stack','stores','loads','local'):
            with self.assertRaises(ValueError):a.loops({**self.img,field:1},self.trace)
    def test_format(self):
        for v in ([9],[-1],[0,61,1],[2,999,0],[False],[],[4,3],[2,3,4,5]):
            with self.assertRaises(ValueError):t.decode(self.img,[v,*self.trace[1:]])
    def test_paths(self):
        for bad in ([0]*8,list(range(1,9)),list(range(7)),[False,*range(1,8)]):
            with self.assertRaises(ValueError):b.source(s.case(2),bad)
        items=s.space()
        self.assertEqual(len(items),1680)
        for i,(r,p) in enumerate(items):
            self.assertEqual(p[0],0);self.assertEqual(r,2 if i<840 else 4)
            self.assertEqual(s.canon(r,[7-u for u in p]),tuple(p))
    def test_select(self):
        x={'regs':80,'adj':[192,0],'renames':0,'other':6,'gap':4,'maxgap':12,'short':1,
           'dev':16,'sq':44,'below8':4,'first':4,'hints':[0,0,0,0,254],'body':'a','i':0}
        y={**x,'adj':[192,2],'body':'b','i':1}
        z={**y,'adj':[192,55],'short':2,'i':2}
        self.assertEqual(k.contrast([z,y,x]),(x,y))
        with self.assertRaises(ValueError):k.contrast([x,z])
if __name__=='__main__':unittest.main()
