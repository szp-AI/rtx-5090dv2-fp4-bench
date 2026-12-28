"""Synthetic positive, null and corruption controls for paired scheduling."""
from pathlib import Path
import sys,unittest,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import matched as m
from stream_protocol import OPS
class Checks(unittest.TestCase):
    def case_rows(self,ratio=0):
        args=('q0','probe',range(1,9))
        rows=[]
        for r in m.schedule(*args):
            # Seed, history and block-position effects. Every history and every
            # position occurs equally often on both physical kernels.
            t=124000000+r['index']*23000+r['position']*77777+(int(r['history'] or '0',2))*1250000
            t-=r['bit']*ratio
            rows.append(dict(**r,count=4,event_ns=t,wall_ns=t+15000))
        return rows,args
    def test_null(self):
        self.assertEqual(m.layout()['scored'],128)
        rows,args=self.case_rows()
        q=m.contrast(rows,*args)
        for clock in m.CLOCKS:
            self.assertEqual(q['clocks'][clock]['pooled']['percent'],0)
            self.assertEqual(q['clocks'][clock]['positive_rotations'],0)
        self.assertFalse(q['eligible_for_duration'])
    def test_positive(self):
        rows,args=self.case_rows(4800000)
        q=m.contrast(rows,*args)
        self.assertTrue(q['eligible_for_duration'])
        self.assertGreater(q['clocks']['wall_ns']['pooled']['percent'],3.5)
        for v in rows:
            if v['position']<0:v['event_ns']=v['wall_ns']=778888
        self.assertEqual(m.contrast(rows,*args),q)
    def test_reject(self):
        rows,args=self.case_rows()
        for k,z in [('side',None),('block',-2),('bit',3),('index',0),('arm','unknown'),('position',8),
                    ('history','101'),('event_ns',0),('count',3),('wall_ns',True)]:
            q=copy.deepcopy(rows);q[43][k]=z
            self.assertRaises(ValueError,m.contrast,q,*args)
        self.assertRaises(ValueError,m.contrast,rows[::-1],*args)
    def test_screen(self):
        args=(['q0','x','y','z','a','b','c','d'],'q0',[1,2],'demo')
        rows=[]
        for r in m.screen(*args):
            t=(12000000+r['position']*100000)*(9 if r['arm']=='y' else 10)
            rows.append(dict(**r,count=4,event_ns=t,wall_ns=t))
        a,b=m.rank(rows,*args,OPS)
        self.assertEqual(a[0],'y')
        self.assertEqual(b['y']['event_ns']['ratio'],[10/9,10/9])
        for tag in a[1:]:self.assertEqual(b[tag]['wall_ns']['ratio'],[1,1])
        self.assertRaises(ValueError,m.rank,rows[:-1],*args,OPS)
if __name__=='__main__':unittest.main()
