"""Two streams over a known constant 400 W synthetic source, with adversarial timing."""
from pathlib import Path
import unittest,sys,json,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import power_window as p
B=p.B
W=1_785_648_000_000_000_000
def source(n,h,delta,which=0):
    def point(j):
        t=j*h+100000+(j*5419)%700000
        k=t+delta
        jump=0
        if which==1:jump=-(2*B if k>=38*B else 0)
        if which==2:jump=100000000 if k>=75*B else 0
        if which==3:jump=-(11*B if k>=128*B else 0)
        if which==4:jump=3*B if k>=152*B else 0
        return [j,t,t+60000,t+100000,k//2500,400000,400000,400000,400000,400000,55,100,2782,14001,4,t+100000+jump]
    q=[point(j) for j in range(n+1)];e=q[0][4]
    for v in q:v[4]-=e
    utc=[W+delta+v[15] for v in q]
    if which==1 and delta>38*B:
        for v in q:v[15]+=2*B
    return q,utc
def example(i):
    n,m,o=(84600,55000,31808*B+271337000) if i==8 else (224,235,48*B+223130000)
    x,a=source(n,p.STEPS[0],0,i);y,b=source(m,p.STEPS[1],o,i)
    if i==5:x[146][5]=350000
    if i==6:y.pop(130);b.pop(130)
    if i==7:x[25][6]=435000
    return x,y,a,b
def simulate(i):
    values=example(i)
    return p.calculate(*values,start=W+B+300_000_000 if i==8 else None)
class Coverage(unittest.TestCase):
    def test_various(self):
        for i in range(8):
            z=simulate(i)
            self.assertEqual(sum(r['limit_deviations'] for r in z['whole']),int(i in [5,7]))
            self.assertEqual(sum(r['missing'] for r in z['whole']),int(i==6))
            self.assertEqual(z['calibration']['cuts'],[[0,0],[1,0],[1,1],[1,1],[1,1],[0,0],[0,0],[0,0]][i])
            v=z['rebasing']
            self.assertLessEqual(v['energy_offset_lo_mJ'],(48*B+223130000)//2500)
            self.assertGreaterEqual(v['energy_offset_hi_mJ'],(48*B+223130000)//2500)
    def test_complete_day(self):
        z=simulate(8)
        for key in ('elapsed_day','utc_window'):
            a,b=z[key]['mean_W']
            self.assertLessEqual(a,400);self.assertGreaterEqual(b,400)
            self.assertLess(b-a,.1)
        self.assertTrue(z['all_limits_sampled_400'])
    def test_prefix(self):
        import partial_power as partial
        n=partial.portion(W,W+73405*B)
        self.assertEqual(n,73200)
        self.assertEqual(partial.portion(W,W+1204*B-1),600)
        self.assertEqual(partial.portion(W,W+1204*B),1200)
        self.assertRaises(ValueError,partial.portion,W,W+603*B)
        self.assertRaises(ValueError,partial.portion,W,W+86404*B)
        x,a=source(520,p.STEPS[0],0)
        y,b=source(500,p.STEPS[1],257*B+236000000)
        z=p.calculate(x,y,a,b,W+B+300000000,600)
        trial=dict(left=10,right=610,seconds=600,accepted=20,confirmed=19)
        q=partial.summarize(z,0,10,trial)
        self.assertIsNone(q['daily_board_kWh'])
        self.assertIsNone(q['daily_pass'])
        self.assertEqual(sum(q['primary_missing']),86400-600)
        self.assertFalse(z['all_limits_sampled_400'])
        self.assertNotIn('elapsed_day',z)
        for bad in [dict(z,elapsed_day={}),dict(z,all_limits_sampled_400=True)]:
            self.assertRaises(ValueError,partial.summarize,bad,0,10,trial)
        for k in ['seconds','left','right','confirmed','accepted']:
            self.assertRaises(ValueError,partial.summarize,z,0,10,dict(trial,**{k:0}))
    def test_corruption(self):
        x,y,a,b=example(0)
        with self.assertRaises(ValueError):p.calculate(x,y,a,b,W,86400)
        with self.assertRaises(ValueError):p.calculate(x[:40],y,a[:40],b)
        y[87][4]+=1_000_000
        with self.assertRaises(ValueError):p.calculate(x,y,a,b)
        x,a=source(224,p.STEPS[0],0,3)
        with self.assertRaises(ValueError):p.endpoints(W+120*B,a,x)
    def test_guard(self):
        x,y,a,b=example(0)
        q=dict(step_ns=B,reader_sha256=p.READER,duration=224,utc_origin_ns=W)
        p.guard(x,q,B,True)
        for k,amount in [(0,1),(1,-1_000_000),(4,-2_000_000),(5,4_000_000),(10,160),(11,1)]:
            z=copy.deepcopy(x);z[50][k]+=amount
            self.assertRaises(ValueError,p.guard,z,q,B,True)
        self.assertRaises(ValueError,p.guard,x[:-1],q,B,True)
if __name__=='__main__':
    if sys.argv[1:]==['--cases']:
        for i in range(9):print(json.dumps(simulate(i),separators=(',',':'),allow_nan=False))
    else:unittest.main()
