"""Fabricated timing/telemetry for rejection tests only. No file writes or devices."""
from pathlib import Path
import sys,unittest,copy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import fp4_trial as f,k780_trial as k,matched
from stream_protocol import *
import stream_meter
class Simulation:
    def __init__(self):
        self.samples=[];self.checkpoints=[];self.rechecks=[]
        self.seen=self.final_check=self.after_release=True
        self.t=0;self.last=-NS
        for _ in range(12):self.t+=NS;self.cp(True)
        self.cp(True)
    def cp(self,forced=False):
        a=self.t+1000;self.t=a
        if not forced and a-self.last<205_000_000:self.checkpoints.append([a,-1]);return
        i=len(self.samples);self.last=a;self.t=a+20000
        self.checkpoints.append([a,i])
        self.samples.append(dict(W=45. if i<12 else 399.,limit=400.,enforced=400.,C=50,util=5 if i<12 else 95,clock=2805,
            flags=4,start_ns=a,e0_ns=a+10,e1_ns=a+100,sample_ns=self.t,delta_mJ=i*81000,external=0.,compute=0.,new_mixed=0,retry_bad=0))
    def finish(self,q):
        self.cp(True);self.cp(True)
        q.update(samples=self.samples,checkpoints=self.checkpoints,rechecks=[],seen=True,final_check=True,after_release=True,
                 complete=True,end_ns=self.t+1000)
def simulate(phase,pick=None):
    s=Simulation()
    seq=list(f.checks(phase,pick));keys={x[3] for x in seq}
    d=dict(input_sha256=sha(encode(read(f.root/'fp4_inputs.json')[phase])),phase=phase,pick=pick,
        arms={x:f.RULES['arms'][x] for x in keys},rows=[],device_capacity={x:1 for x in keys})
    for mode,idx,side,arm,count in seq:
        a=s.t+500;s.cp();b=s.t+4000;c=b+count*31100000
        s.t=c;s.cp();s.t+=count*2000000
        d['rows'].append(dict(phase=mode,index=idx,side=side,tag=arm,count=count,words=count*WORDS,errors=0,boundaries=True,
              include_start=a,begin_ns=b,end_ns=c,checked_ns=s.t,event_ns=c-b-50000,wall_ns=c-b))
    s.finish(d);return d
def k780():
    plan=read(k.root/'k780_inputs.json')
    s=Simulation()
    d=dict(plan=sha(encode(plan)),capacity={x:1 for x in plan['code']},bench_start_ns=s.t,checks=[])
    h=s.t
    second=next(x for x in sorted(k.TAGS) if x not in ('old','fold28'))
    d['other']=second
    for part,x in [('screen',None),('primary','fold28'),('extra',second)]:
        rows=[]
        for z in k.sections(x):
            s.cp();meta=plan['records'][z[0]['index']]
            for tag in (k.TAGS if x is None else ['old',x]):
                s.cp();s.t+=30_000_000;s.cp();s.t+=1_000_000;s.cp();s.t+=30_000_000
                d['checks'].append(dict(tag=tag,seed=meta['seed'],digest=meta['digests'],physical=meta['digests'],lanes=k.COUNT,
                    guards=True,stopped=True,selected=meta['selected'],count=meta['selections']))
            for v in z:
                s.cp();s.t+=10000
                a=s.t-h;dt=100_000_000
                rows.append(dict(**v,count=4,begin=a,end=a+dt,wall_ns=dt,event_ns=dt-10000,pre=[398.,51,2805,100,4,400.],
                    selected=4*meta['selections']))
                s.t+=dt
        d[part]=rows
    s.finish(d);return d,plan
class Trials(unittest.TestCase):
    def test_register_ceiling(self):
        f.require_capacity(3,128,134)
        f.require_capacity(4,128,128)
        self.assertRaises(ValueError,f.require_capacity,4,128,134)
        for args in [(True,128,134),(3,128,0),(1,1025,12),(1,32,256),(13,128,32)]:
            self.assertRaises(ValueError,f.require_capacity,*args)
        doc=simulate('r61','c8x64')
        doc['device_capacity']['q0']=4
        self.assertRaisesRegex(ValueError,'occupancy',f.result,doc,'r61','c8x64')
    def test_screen(self):
        d=simulate('screen')
        r=f.result(d,'screen')
        self.assertEqual((r['launches'],r['words']),(968,968*WORDS))
        self.assertTrue(r['picks']['eight'].startswith('p'))
        self.assertIn('_e',r['picks']['scale'])
        for key,val in [('side',8),('words',1),('count',0),('errors',1),('event_ns',True),('event_ns',140_000_000),('tag','x')]:
            b=copy.deepcopy(d);b['rows'][-3][key]=val
            self.assertRaises(ValueError,f.result,b,'screen')
    def test_all_batches_obey_event_budget(self):
        # Including non-scored geometry and warm-up calls.
        for phase,t in zip(f.STAGES,[None,'c8x64','p2x4w4u16z','q0_e4x4'],strict=True):
            d=simulate(phase,t)
            for pos in [0,next(i for i,z in enumerate(d['rows']) if z['phase']=='warmup'),-1]:
                v=copy.deepcopy(d)
                q=v['rows'][pos]
                q['event_ns']=100_000_000 if q['count']==1 else q['wall_ns']+2_000_000
                with self.subTest(phase=phase,pos=pos):
                    self.assertRaisesRegex(ValueError,'event outside',f.result,v,phase,t)
    def test_second(self):
        choices={};picks=['c8x64','p2x4w4u16z','q0_e4x4']
        for name,tag in zip(f.STAGES[1:],picks,strict=True):
            d=simulate(name,tag);r=f.result(d,name,tag)
            self.assertEqual((r['launches'],r['words']),(644,644*WORDS))
            self.assertFalse(r['paired']['eligible_for_duration'])
            choices[name]=r
            d['checkpoints'].pop(45)
            self.assertRaises(ValueError,f.result,d,name,tag)
        self.assertEqual(f.nominate(choices),'q0')
    def test_k780(self):
        d,p=k780()
        q=k.checked(d,p)
        self.assertEqual(q['distinct_cpu_lanes'],2785280)
        self.assertEqual(q['checked_lanes'],82*k.COUNT)
        self.assertEqual(q['timed_launches'],1456)
        for key,val in [('guards',False),('stopped',False),('selected',0),('lanes',1),('count',False),('physical','bad')]:
            b=copy.deepcopy(d);b['checks'][3][key]=val
            self.assertRaises(ValueError,k.checked,b,p)
        for key,val in [('wall_ns',0),('selected',0),('event_ns',1_000_000_000),('event_ns',105_000_000),('side',None)]:
            b=copy.deepcopy(d);b['extra'][4][key]=val
            self.assertRaises(ValueError,k.checked,b,p)
        d['samples'][12]['limit']=410
        self.assertRaises(ValueError,k.checked,d,p)
    def test_stream_monitor(self):
        s=Simulation()
        for _ in range(5):s.cp()
        s.cp(True)
        d=dict(origin_ns=s.t+500);origin=d['origin_ns'];s.t=origin
        data=[]
        for _ in range(500):
            s.cp()
            x=s.t-origin+1000
            data.append([x,x+1,x+2,x+3]);s.t+=32_000_000
        d['after_join_ns']=s.t-origin;s.cp(True)
        d['elapsed_ns']=s.t+500-origin
        for _ in range(5):s.cp()
        s.finish(d)
        self.assertGreater(stream_meter.stream(d,data)['n'],60)
        for key,val in [('elapsed_ns',33*NS),('after_join_ns',20*NS),('origin_ns',0),('seen',1)]:
            b=copy.deepcopy(d);b[key]=val
            self.assertRaises(ValueError,stream_meter.stream,b,data)
if __name__=='__main__':unittest.main()
