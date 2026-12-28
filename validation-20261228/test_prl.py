"""Synthetic regression tests for the PRL rate, capture and cross-checks."""
from pathlib import Path
import bisect,tempfile,random,sys,copy,unittest,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_review as a,prl_capture as c,prl_overlap as m
class TestPRL(unittest.TestCase):
    def test_scan(self):
        for seed in range(128):
            r=random.Random(seed);start=r.randrange(400);end=start+a.DAY+r.randrange(125)
            ts=sorted([start,start+a.DAY,end,start+1,start+1,end-1]+[r.randint(start,end) for _ in range(100)])
            hits=[[x,'ok',100,100] for x in ts]
            hits.append([end,'stale',None,None])
            z=a.rolling([dict(outcomes=hits)],start,end)
            v=[sum(t-a.DAY<x<=t for x in ts) for t in range(start+a.DAY,end+1)]
            self.assertEqual((min(v),max(v),sorted(v)[(len(v)-1)//2],start+a.DAY+v.index(max(v))),
                  (z['minimum'],z['maximum'],z['median'],z['best_end']))
    def test_exact_minimum(self):
        self.assertEqual(a.TARGET,3837)
        self.assertLess(a.rate(3836),400)
        self.assertGreaterEqual(a.rate(3837),400)
        self.assertEqual(a.rolling([dict(outcomes=[])],0,a.DAY)['maximum'],0)
        self.assertEqual(a.rolling([dict(outcomes=[[a.DAY,'ok',0,0]]*3837)],0,a.DAY)['pass_count'],1)
    def test_intervals(self):
        scale=a.WORK/1e12
        self.assertAlmostEqual(a.bounds(0,1)[1]/scale,-math.log(.025),10)
        self.assertAlmostEqual(a.bounds(1,1)[0]/scale,-math.log(.975),10)
        self.assertAlmostEqual(a.bounds(10,1)[1]/scale,18.390356042018,8)
        for n in [1,5,800,2500,5900,80000]:
            low,high=a.bounds(n,a.DAY)
            self.assertLess(low,a.rate(n));self.assertGreater(high,a.rate(n))
    def fixture(self):
        return dict(schema='peakminer-numeric-1',unit=a.WORK,parts=[
          dict(first=0,last=65,version='x',reports=[[1,2500,0,0,50,55,400,14001,2805,991],[61,2800,2,0,51,56,399,14001,2820,995]],
              outcomes=[[1,'ok',367,86],[60,'ok',431,21],[61,'stale',421,None],[62,'invalid',500,None]],jobs=[0]),
          dict(first=90,last=190,version='x',reports=[[120,None,1,0,53,55,401,14001,2812,975],[180,2000,1,0,51,57,390,14001,2812,975]],
              outcomes=[[100,'ok',450,15]],jobs=[91])])
    def test_gaps(self):
        z=a.Log(self.fixture()).interval(1,180,True)
        self.assertEqual((z['meter_seconds'],z['session_gap_s'],z['unpaired_s'],z['display_th']),(120,25,34,240))
        self.assertEqual((z['accepted'],z['invalid'],z['stale']),(2,1,1))
        self.assertEqual(z['meter']['sm_mhz']['hi'],2820)
    def test_malformed(self):
        for name,value in [('last',110),('first',-1),('jobs',[]),('outcomes',[[78,'ok',2,0]]),('version',None)]:
            d=self.fixture();d['parts'][0][name]=value
            self.assertRaises(ValueError,a.Log,d)
        d=self.fixture();d['parts'][0]['reports'][1][2]=1
        self.assertRaises(ValueError,a.Log,d)
    def test_read(self):
        lines=['2002-10-04 09:03:43 INFO new job LOCAL_2097152','2002-10-04 09:03:49 accepted   GPU 0  lat 588ms  diff 9.01 PH  effort 1.1k%',
               '2002-10-04 09:04:43 ───',' 0 RTX 5090 D v2 281.2 TH/s 1 / 0 53°C 57% 400W 702.0 GH/W 14001MHz 2800MHz 999mV','─── peakminer:v2.23.0']
        with tempfile.TemporaryDirectory() as w:
            f=Path(w)/'trial-pearlhash.log';t=c.stamp(lines[0])
            for old,new,valid in [('LOCAL','NEVER_EXPORT_NAME',True),('2097152','2097151',False),('9.01 PH','8.01 PH',False),
                                  ('lat 588ms','unknown latency',False),('GPU 0','GPU 1',False),('1 / 0','2 / 1',False)]:
                f.write_bytes(('\n'.join(lines).replace(old,new)+'\n').encode('utf8'))
                if valid:
                    d=c.parse(Path(w),t,t+60);a.validate(d)
                    self.assertNotIn(new,repr(d));self.assertIsNone(d['parts'][0]['outcomes'][0][-1])
                else:self.assertRaises(ValueError,c.parse,Path(w),t,t+60)
    def test_matches(self):
        d=self.fixture();d['parts']=d['parts'][:1]
        z=a.Log(d)
        def point(t,n,last):
            return [t,t*m.B,t*m.B+4000,t*m.B,1,t,n,0,a.WORK//32,a.WORK,32000,0,200,401,52,99,2805,14001,432,1,last]
        f=point(59,1,1);s=point(60,1,1);g=point(61,2,60)
        result=m.pair(z,0,[f,s,g])[0]['match']
        self.assertEqual((result['last_share_differences'],result['counter_outside_request_second'],result['inclusive_end_differences']),(0,0,1))
        g[-1]=55
        self.assertEqual(m.pair(z,0,[f,s,g])[0]['match']['last_share_differences'],1)
        g[9]//=2
        self.assertRaises(ValueError,m.pair,z,0,[f,s,g])
    def test_clock_step(self):
        nv=[[i,i*m.B,i*m.B+200,i*m.B+250,i*400000,400000,400000,400000,400000,400000,49,99,2800,14000,4,t*m.B] for i,t in enumerate([0,1,2,3,2,3,4,5])]
        api=[[t,t*m.B,t*m.B+100,t*m.B]+[1]+[0]*16 for t in [0,5]]
        r=m.align(api,nv,0)
        self.assertEqual((r['comparisons'],r['utc_nonincreasing_all'],r['mean_power_W']),(2,1,None))
        self.assertFalse(r['continuous_pairing'])
        self.assertEqual(r['whole']['mean_power_W'],400.)
        nv[6][6]=300000
        self.assertEqual(m.align(api,nv,0)['limit_deviations'],1)
if __name__=='__main__':unittest.main()
