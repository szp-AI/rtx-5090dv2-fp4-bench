"""Offline regression and randomized cross-engine power coverage cases."""
from pathlib import Path
import unittest,random,sys,copy,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_overlap as m
B=m.B
ORIGIN=1_788_000_000_000_000_099
def run(a,p):
    return m.align(a,p,ORIGIN)
def fixture(size=21):
    a=[[i,x*B,x*B+2040,ORIGIN+x*B,1,x,1,0,2**48,2**53,32000,0,200,400,55,99,2880,13801,473,1,2]
       for i,x in enumerate(range(0,size,5))]
    p=[[j,j*B,j*B+300,j*B+400,j*400000,400000,400000,400000,400000,400000,55,99,2880,13801,4,j*B]
       for j in range(size)]
    return a,p
def jump(a,p,k,d):
    for v in p:
        if v[0]>=k:v[-1]+=d
    for v in a:
        if v[1]>=k*B:v[3]+=d
def examples():
    a,p=fixture()
    p[17][6]=350000
    yield a,p
    jump(a,p,15,-11*B)
    yield a,p
    for k in range(21):
        a,p=fixture()
        p[k][5]=390000
        jump(a,p,15,-11*B)
        yield a,p
    a,p=fixture();a[1][3]+=B//2-1020
    yield a,p
    a,p=fixture();a[2][4]=0;a[2][5:]=[None]*16
    yield a,p
    a,p=fixture();p.pop(9)
    yield a,p
    a,p=fixture();a[1][3]=a[0][3]+B//10
    yield a,p
    a,p=fixture();a[1][3]+=90*B
    yield a,p
    a,p=fixture()
    for q in a:q[3]+=45*B
    yield a,p
    a,p=fixture()
    for v in p[8:]:v[15]+=140_000_000
    yield a,p
    a,p=fixture();p[0][5]=410000
    yield a[1:],p
    a,p=fixture();a.pop(3)
    yield a,p
    a,p=fixture(36);p=p[:31]+p[-1:];p[-1][0]=31
    yield a,p
    a,p=fixture(36);a.pop(3)
    for j,v in enumerate(a):v[0]=j
    yield a,p
    # All time changes affect both clocks unless deliberately perturbed.
    for seed in range(300):
        r=random.Random(seed)
        a,p=fixture(r.randrange(27,93))
        for i in range(r.randrange(4)):
            k=r.randrange(12,len(p)-1)
            d=r.randint(-9,9)*B+r.choice([0,0,-51_000_000,51_000_000,50_000_000])
            if min(v[-1]+d for v in p[k:])>=0:jump(a,p,k,d)
        for _ in range(r.randint(0,3)):
            v=r.choice(p);v[r.choice([5,6])]=r.choice([350000,400000,420000])
        for v in a:v[3]+=r.randint(-100_000,100_000)
        for _ in range(r.randint(0,2)):p.pop(r.randrange(1,len(p)-1))
        if r.randrange(4)==1:a.pop(r.randrange(1,len(a)-1))
        if r.randrange(4)==1:
            v=r.choice(a);v[4]=0;v[5:]=[None]*16
        yield a,p
class Join(unittest.TestCase):
    def test_original_counterexample(self):
        a,p=fixture();p[17][6]=350000
        z=run(a,p)
        self.assertTrue(z['continuous_pairing'])
        self.assertFalse(z['aligned_samples_at_400W'])
        self.assertEqual(z['whole']['limit_deviations'],1)
        jump(a,p,15,-11*B)
        x=run(a,p)
        self.assertEqual((x['limit_deviations'],x['whole']['duration_ns_x2'],x['excluded']['ambiguous_clock']),(1,40*B,3))
        self.assertEqual(x['candidate_envelope']['limit_deviations'],1)
        self.assertFalse(x['continuous_pairing'])
        self.assertIsNone(x['mean_power_W'])
    def test_clean(self):
        a,p=fixture();z=run(a,p)
        self.assertTrue(z['aligned_samples_at_400W'])
        self.assertEqual((z['comparisons'],z['mean_power_W'],z['whole']['limit_deviations']),(5,400.,0))
        for seq,i in [(a,2),(p,8)]:
            with self.subTest(i=i):
                q=seq.pop(i)
                self.assertFalse(run(a,p)['continuous_pairing'])
                seq.insert(i,q)
        p.pop()
        self.assertFalse(run(a,p)['continuous_pairing'])
    def test_edges(self):
        a,p=fixture()
        a[1][3]+=B//2-1020
        self.assertEqual(run(a,p)['excluded']['tied'],1)
        a[1][3]=a[0][3]+B//10
        self.assertEqual(run(a,p)['excluded']['reused_or_earlier'],1)
        a,p=fixture()
        for v in p[4:]:v[-1]+=m.CLOCK_STEP
        self.assertTrue(run(a,p)['continuous_pairing'])
        for v in p[4:]:v[-1]+=1
        self.assertFalse(run(a,p)['continuous_pairing'])
        a,p=fixture()
        p[0][6]=360000
        x=run(a[1:],p)
        self.assertEqual(x['whole']['limit_deviations'],1)
        self.assertFalse(x['aligned_samples_at_400W'])
    def test_all_rows(self):
        for a,p in examples():
            x=run(a,p)
            dev=sum(z[5:7]!=[400000,400000] for z in p)
            self.assertEqual(x['whole']['limit_deviations'],dev)
            self.assertEqual(x['comparisons']+sum(x['excluded'].values()),len(a))
            if dev:self.assertFalse(x['aligned_samples_at_400W'])
            if x['continuous_pairing']:
                self.assertEqual(len(x['blocks']),1)
                self.assertEqual(x['comparisons'],len(a))
                self.assertTrue(x['mean_power_W']>0)
            else:self.assertIsNone(x['mean_power_W'])
    def test_real_gap(self):
        a,p=fixture(36);p=p[:31]+p[-1:];p[-1][0]=31
        z=run(a,p)
        self.assertEqual(z['comparisons'],8)
        self.assertGreaterEqual(z['whole']['max_gap_ns'],5*B)
        self.assertFalse(z['continuous_pairing'])
        self.assertFalse(z['aligned_samples_at_400W'])
        a,p=fixture(36);a.pop(3)
        for j,v in enumerate(a):v[0]=j
        z=run(a,p)
        self.assertGreater(z['api_gap_bound_ns'],10*B)
        self.assertFalse(z['continuous_pairing'])
    def test_reject(self):
        for i,k,v in [(1,1,-2),(1,5,None),(2,4,0),(12,11,101),(12,0,1),(10,1,12*B)]:
            a,p=fixture();p[i][k]=v
            with self.assertRaises(ValueError):run(a,p)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:
        strings=lambda q:[[str(t) if t is not None else '' for t in r]for r in q]
        for a,p in examples():
            print(json.dumps([run(a,p),strings(a),strings(p),str(ORIGIN)],separators=(',',':'),allow_nan=False))
    else:unittest.main()
