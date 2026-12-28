"""Reject wrong timing, telemetry and equal-exposure statistics. Offline only."""
from pathlib import Path
import unittest,sys,copy,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import prl_power_pair as p
import warp_summary as w,warp_trial as v
from test_trials import Simulation
from stream_protocol import sha,encode,read,NS,WORDS
def fixture():
    arms=read(w.root/'warp_compile.json')
    s=Simulation()
    out=dict(inputs=sha(encode(read(w.root/'fp4_inputs.json')['screen'])),codes=sha(encode(arms)),
        capacity={name:1 for name in arms},rows=[])
    raw=bytearray()
    for phase,idx,key in w.layout():
        a=s.t+50;s.cp();b=s.t+5000;c=b+32_000_000;s.t=c;s.cp();s.t+=3_000_000
        d=None
        if key.endswith('_m'):
            segment=b''.join(w.REC.pack(sm,sm,0,30_000_000,81_000_000) for sm in range(170))
            segment*=arms[key]['warps']//170
            d=sha(segment);raw+=segment
        out['rows'].append(dict(tag=key,phase=phase,index=idx,event=31_000_000,errors=0,words=WORDS,
            boundaries=True,digest=d,start=a,begin=b,end=c,checked=s.t))
    out['trace']=sha(raw);s.finish(out)
    return out,raw
class Diagnostics(unittest.TestCase):
    def test_disjoint_and_sliding(self):
        import contiguous as c,random
        from collections import Counter
        rng=random.Random(9177)
        for _ in range(256):
            elapsed=rng.randint(2,112);width=rng.randint(1,elapsed)
            t=sorted(rng.randint(1,elapsed) for k in range(rng.randint(1,102)))
            counts=Counter(sum(i-width<x<=i for x in t) for i in range(width,elapsed+1))
            self.assertEqual(c.sliding(t,elapsed,width),sorted([k,v] for k,v in counts.items()))
        d=read(p.root/'cpu_transport.json')
        self.assertEqual(c.check(d)['whole_tops'],None)
        for k,v in [('n',1),('gpu',True),('errors',1),('elapsed_ns',0),('mode','pilot'),('tail_ns',False)]:
            self.assertRaises(ValueError,c.check,dict(d,**{k:v}))
        d['blocks'][1][2]=1
        self.assertRaises(ValueError,c.check,d)
    def test_union(self):
        self.assertEqual(w.union([(8,10),(0,3),(4,6),(2,5),(6,7)]),(9,11,2))
        self.assertEqual(w.union([(3,4),(4,5),(5,6)]),(3,3,1))
        self.assertRaises(ValueError,w.union,[(44,44)])
    def test_relative(self):
        try:import numpy as np
        except ImportError:self.skipTest("NumPy needed for the array conversion")
        a=np.array([[41,5110,3,41,5125,43],[31,5100,8,31,5120,59]],dtype='<u8')
        self.assertEqual(list(w.REC.iter_unpack(v.relative(a))),[(41,41,10,25,40),(31,31,0,20,51)])
        a[0,3]=0x9696969696969696
        self.assertRaises(ValueError,v.relative,a)
    def test_one(self):
        r=lambda sm,i,a,b,d:w.REC.pack(sm,i,a,b,d)
        mk=lambda q,n=1:q*n
        q=mk(r(1,1,0,2,5),169)+r(5,5,1,4,7)
        x=w.one(q,170,1,5)
        self.assertEqual((x['span_ns'],x['union_sm_ns'],x['warp_ns'],x['observed_sms']),(4,5,341,2))
        for bad in [r(1,2,0,3,9),r(1,1,0,0,2),r(1,1,0,12,1),r(1,1,0,4,0)]:
            self.assertFalse(w.one(mk(bad,170),170,1,5)['valid'])
    def test_trace(self):
        d,t=fixture();a=w.verify(d,t)
        self.assertEqual(a['words'],80*WORDS)
        for u in a['cases'].values():
            self.assertEqual((u['fill'],u['valid'],u['median_clock']),(1.,8,2700.))
            self.assertEqual(u['envelope_tops'],u['equalized_tops'])
        for k,x in [('digest',''),('tag','-'),('begin',True),('errors',True),('event',0),('event',45_000_000),('index',None)]:
            z=copy.deepcopy(d);z['rows'][7][k]=x
            self.assertRaises(ValueError,w.verify,z,t)
        z=copy.deepcopy(d);z['samples'][13]['limit']=401
        self.assertRaises(ValueError,w.verify,z,t)
        t[-2]^=1;d['trace']=sha(t)
        self.assertRaises(ValueError,w.verify,d,t)
    def test_exact(self):
        for n in [6,20,100]:
            for x in [.0003,.04,.2,.4,.91,.9999]:
                for k in range(-1,n+1):
                    q=sum(math.comb(n,j)*x**j*(1-x)**(n-j) for j in range(k+1))
                    self.assertAlmostEqual(q,p.lower_tail(n,k,x),12)
        for x,y in [(1,1),(3,122),(2303,2207),(1516,1214)]:
            l,h=p.ratio95(x,y);b,a=p.ratio95(y,x)
            self.assertAlmostEqual(l*a,1.,10);self.assertAlmostEqual(h*b,1.,10)
            self.assertLess(l,x/y);self.assertGreater(h,x/y)
    def test_contrast(self):
        doc=read(p.root/'power_history.json')
        x,y=p.validate(doc)
        self.assertEqual([z['hours'] for z in x],list(p.HOURS))
        self.assertEqual([x[-1][s]['receipts'] for s in ('high','low')],[2303,2207])
        self.assertAlmostEqual(x[-1]['low']['reported'],285.24631389,7)
        self.assertLess(abs(y['low']['reported']-x[-2]['low']['reported']),.1)
        doc['pairs'][-1][1][0]-=1
        self.assertRaises(ValueError,p.validate,doc)
if __name__=='__main__':unittest.main()
