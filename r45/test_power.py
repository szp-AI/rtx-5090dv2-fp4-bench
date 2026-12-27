"""Independent checks of interval arithmetic, conditioning and input shape."""
from pathlib import Path
from fractions import Fraction
import copy,itertools,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_power as power
d=power.read(power.source);gaps=power.read(power.here/'counter_gaps.json')
v=power.read(power.here/'prior.json.gz')
groups=power.reconstruct(d,gaps)
class Power(unittest.TestCase):
    def test_whole(self):
        r=power.analyze()
        self.assertEqual(len(r['windows']),24)
        self.assertEqual(r['sample_count'],69)
        self.assertEqual(r['windows'][17]['mJ'],452249)
        self.assertAlmostEqual(r['windows'][17]['W'],445.11687013,7)
        self.assertAlmostEqual(r['windows'][23]['W'],398.17038087,7)
        self.assertEqual(r['high_pair']['start_sample'],11)
        self.assertAlmostEqual(r['high_pair']['joined']['W'],400.1361467,6)
        self.assertEqual(r['prior']['changes'],325)
        self.assertEqual(r['prior']['windows'][1]['rates_W']['n'],1515)
        for key in ['actual_delay_ms','calibrated_W','continuous_limit_certified','device_pass']:
            self.assertIsNone(r[key])
    def test_energy_ledger(self):
        flat=[p for a in groups for p in a]
        sum1=sum(power.span(u,v)['mJ'] for u,v in zip(flat,flat[1:]))
        sum2=sum(row['meter'][-1][2] for row in d['windows'])+sum(gaps['gaps'])
        self.assertEqual(sum1,sum2)
        self.assertEqual(sum1,power.span(flat[0],flat[-1])['mJ'])
        # Telescoping midpoint interval, including cross-window gaps.
        duration=sum(power.span(u,v)['ms'] for u,v in zip(flat,flat[1:]))
        self.assertAlmostEqual(duration,power.span(flat[0],flat[-1])['ms'],6)
    def test_bracket(self):
        for group in groups:
            x,y=group[0],group[-1]
            d=power.span(x,y)
            a,b=d['call_only_W']
            endpoints=[(y[2]-x[2])*1e6/(j-i) for i in x[:2] for j in y[:2]]
            self.assertAlmostEqual(a,min(endpoints));self.assertAlmostEqual(b,max(endpoints))
            self.assertTrue(a<=d['W']<=b)
        x,y=groups[17]
        self.assertGreater(power.span(x,y)['call_only_W'][0],444.79)
        with self.assertRaises(ValueError):power.span(y,x)
    def test_earliest(self):
        all_points=sum(groups,[])
        for trace,target in ((all_points,113862100),(groups[23],87460500)):
            q=power.bound(trace,400)
            self.assertEqual(int(q['exact_ns']),target)
            self.assertIsNone(power.witness(trace,400,target-1))
            self.assertTrue(power.witness(trace,400,target))
            # Use an independent cumulative excess calculation, scaled by watts.
            worst=prior=None
            for a,b,e,_ in trace:
                left=400*a-10**6*e
                right=400*b-10**6*e
                prior=left if prior is None else max(prior,left)
                worst=max(worst or 0,prior-right)
            self.assertEqual(Fraction(worst,400),target)
    def test_carry_over(self):
        # Adjacent pairs alone miss a binding distant pair.
        q=[(0,0,0,0),(1000,1000,1,1),(2000,2000,2,2)]
        self.assertEqual(power.bound(q,400)['binding'],[0,2])
        self.assertEqual(power.bound(q,400)['exact_ns'],'3000')
        self.assertEqual(power.bound(q,1000)['exact_ns'],'0')
    def test_tiny_exhaustive(self):
        # At 1000 W one mJ takes 1000 ns. Exhaust all legal integer-us stamps.
        for jump in itertools.product([0,1,2,3,4],repeat=2):
            pts=[(0,1000,0,0),(2000,3000,jump[0],1),(4000,5000,sum(jump),2)]
            for delay in range(0,6):
                values=[range(a//1000-delay,b//1000+1) for a,b,_,_ in pts]
                feasible=any(b-a>=jump[0] and c-b>=jump[1] for a,b,c in itertools.product(*values))
                self.assertEqual(feasible,power.witness(pts,1000,delay*1000) is not None)
                self.assertEqual(feasible,int(power.bound(pts,1000)['exact_ns'])<=delay*1000)
    def test_no_backwards_energy(self):
        pts=[(0,0,2,0),(1,1,1,1)]
        with self.assertRaises(ValueError):power.witness(pts,400,0)
        with self.assertRaises(ValueError):power.bound(pts,0)
        with self.assertRaises(ValueError):power.witness(pts,400,-1)
    def test_old(self):
        for key,val in [('parent_sha256','x'),('fields',[]),('rows',v['rows'][:-1])]:
            with self.assertRaises(ValueError):power.prior(dict(v,**{key:val}),[10**9])
        row=copy.deepcopy(v)
        row['rows'][3][1]=-1
        with self.assertRaises(ValueError):power.prior(row,[10**9])
    def test_bridge(self):
        for k,v in [('unit','J'),('base_sha256','x'),('definition','total'),
             ('gaps',[0.0]*23),('gaps',[-2]*23),('gaps',[0]*22),('gaps',[0]*24)]:
            with self.assertRaises(ValueError):power.reconstruct(d,dict(gaps,**{k:v}))
def bad(keys,value):
    def case(self):
        z=copy.deepcopy(d)
        x=z
        for k in keys[:-1]:x=x[k]
        x[keys[-1]]=value
        with self.assertRaises(ValueError):power.reconstruct(z,gaps)
    return case
for i,(keys,val) in enumerate([
        (['complete'],False),(['scored'],True),(['windows',17,'start'],1),(['windows',17,'end'],10**15),
        (['windows',17,'role'],'holdout'),(['windows',23,'kind'],'longk'),(['windows',23,'meter'],[]),
        (['windows',17,'meter',0,2],1),(['windows',17,'meter',1,2],-1),
        (['windows',17,'meter',1,0],0),(['windows',17,'meter',1,3,'limit'],450),
        (['windows',17,'meter',0,3,'C'],94),(['windows',17,'meter',1,3,'flags'],32),
        (['windows',17,'meter',0,3,'W'],0),(['windows',23,'meter',6,1],1),
        (['windows',23,'meter',7,2],0),(['windows',23,'meter',1,3,'W'],700)]):
    setattr(Power,f'test_bad_{i:02}',bad(keys,val))
if __name__=='__main__':unittest.main()
