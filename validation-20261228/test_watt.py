"""Synthetic integral, clock placement and uncertainty tests."""
from pathlib import Path
import sys,unittest,random,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from watt_cross import readings,scan,NS
def cases():
    r=random.Random(5090)
    for k in range(84):
        n=r.randint(20,64)
        a=0;bounds=[(0,0)];rows=[]
        for j in range(n):
            w=r.randint(250000,430000)
            a+=w if k%14 else 0
            d=r.randint(0,10000)
            rows.append([w-d,w,w+d,5,0])
            bounds.append((max(a-d,0),a+d) if k%14 else (0,0))
        for count in {1,4,20,n}:
            yield rows,bounds,count,scan(rows,bounds,count)
class Cross(unittest.TestCase):
    def test_exact(self):
        for watts,flag in ((94999,0),(95000,1),(100001,1),(105000,1),(105001,0)):
            rows=[[watts,watts,watts,1,2]]*60
            q=scan(rows,[(j*100000,)*2 for j in range(61)],20)
            self.assertEqual(q['within_5pct'],[41*flag]*2)
        q=scan([[0,100000,210000,4,0]]*60,[(j*100000,)*2 for j in range(61)],20)
        self.assertEqual(q['within_5pct'],[41,0])
        self.assertEqual(q['worst_fraction'],[[0,1],[11,10]])
    def test_no_growth(self):
        q=scan([[1,2,3,2,0]]*20,[(22,22)]*21,20)
        self.assertEqual((q['positive_ranges'],q['within_5pct'],q['worst_fraction']),(0,[0,0],[None,None]))
    def test_midpoints(self):
        def obs(a,b,w):return dict(e1_ns=a,sample_ns=b,W=w)
        values=[obs(1,100,1),obs(NS//2-100,NS//2-10,2),obs(NS//2+10,NS//2+100,3),obs(NS-1,NS+1,4),
                obs(NS+2,2*NS,5)]
        self.assertEqual(readings(values,0,2),[(1000,2000,3000,3,110),(5000,5000,5000,1,2)])
        self.assertRaises(ValueError,readings,values[:-1],0,2)
        self.assertRaises(ValueError,readings,[obs(0,1,1.0005)],0,1)
    def test_fixture(self):
        for rows,ends,k,r in cases():
            a,b=r['within_5pct']
            self.assertLessEqual(b,a)
            self.assertLessEqual(a,r['positive_ranges'])
            self.assertEqual(len(rows)+1-k,r['windows'])
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(cases()),separators=(',',':')))
    else:unittest.main()

