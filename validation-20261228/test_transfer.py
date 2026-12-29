"""CPU-only falsification checks, never measurements of GPU performance."""
from pathlib import Path
from copy import deepcopy
import sys,unittest
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import transfer_plan as p
import transfer_device as d
import transfer_review as r
from stream_protocol import NS,encode,read
def history(rates=None):
    if rates is None:rates={}
    records=[]
    for i,paths in enumerate(p.check_order(p.ORDER)):
        totals=[];span=0
        for j,tag in enumerate(paths):
            ns=rates.get((i,tag),rates.get(tag,31_000_000))
            def agg(n):
                return [n*ns,n*(ns-41000),n*41000,n*400000,n*1000000]
            z=agg(p.BLOCK)+agg(p.BLOCK-p.WARM)
            if j==0:z[2]-=41000
            span+=sum(z[1:3])
            totals.append(z)
        records.append(dict(segments=totals,compute_span_ns=span,last_join_ns=200,
                           elapsed_ns=200+sum(z[0] for z in totals)))
    return dict(contract=p.sealed(),duration_claim=None,records=records,
                uninterrupted_telemetry=True,max_gap_ns=239000000,sensor_queries=2190)
class Transfer(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(p.contract(),read(root/'transfer_plan.json'))
        self.assertEqual(r.RECORD_BYTES,p.SIZE*104)
        self.assertEqual(r.END,18+p.RUNS*(p.SIZE+2))
        self.assertRaises(ValueError,p.check_order,list(reversed(p.ORDER)))
        paths=p.check_order(p.ORDER)
        for i in range(len(paths[0])):
            self.assertEqual([sum(j for j in range(p.RUNS) if paths[j][i]==t) for t in p.ARMS],[7]*4)
    def test_signals(self):
        q=history()
        self.assertIsNone(p.summarize(q)['retest'])
        q=history({'device':30_000_000})
        self.assertEqual(p.summarize(q)['retest'],'device')
        q.update(uninterrupted_telemetry=False,max_gap_ns=NS+1)
        self.assertIsNone(p.summarize(q)['retest'])
        for fixture in ({'replica':30_000_000,'device':30_200_000},
                        {'host':30_945_000},{'host':29_000_000,(1,'host'):35_000_000,(3,'host'):35_000_000}):
            self.assertIsNone(p.summarize(history(fixture))['retest'])
    def test_mutations(self):
        for keys in [('contract',),('duration_claim',),('max_gap_ns',),('uninterrupted_telemetry',),
                     ('records',1,'compute_span_ns'),('records',3,'elapsed_ns'),
                     ('records',7,'segments',8,0),('records',2,'segments',1,7)]:
            q=history();obj=q
            for k in keys[:-1]:obj=obj[k]
            obj[keys[-1]]=False if keys==('uninterrupted_telemetry',) else True
            with self.subTest(keys=keys), self.assertRaises(ValueError):p.summarize(q)
    def test_fill_paths(self):
        t=object.__new__(d.GPU)
        calls=[]
        t.cu=lambda *args:calls.append(args)
        t.pin=500;t.buffer=300;t.upload=1
        for a in p.ARMS:t.fill(777,8192,a)
        self.assertEqual([k[0] for k in calls],['cuMemsetD8Async']*2+['cuMemcpyHtoDAsync_v2','cuMemcpyDtoDAsync_v2'])
        self.assertEqual([k[2] for k in calls],[0x96,0x96,500,300])
        self.assertTrue(all(a[1]==777 and a[3].value==8192 and a[-1]==1 for a in calls))
        self.assertRaises(ValueError,t.fill,0,123,'skip')
    def test_aggregate(self):
        rows=[[0]*6+[(i+1)*50,2,41,3] for i in range(p.SIZE)]
        gaps=[0]+[9]*(len(rows)-1)
        doc=p.compress(rows,gaps)
        self.assertEqual(len(doc),32)
        self.assertEqual(sum(x[0] for x in doc),p.SIZE*50)
        self.assertEqual(sum(x[5] for x in doc),p.SIZE*50*3//4)
        self.assertEqual(sum(x[2] for x in doc),(p.SIZE-1)*9)
        self.assertRaises(ValueError,p.compress,rows,gaps[1:])
    @unittest.skipUnless((root/'transfer_summary.json').exists(),'no observed test')
    def test_observed(self):
        src=read(root/'transfer_summary.json')
        result=p.summarize(src)
        self.assertIsNone(result['device_pass'])
        self.assertEqual(result['shots'],16384)
        for name,stats in result['stats'].items():
            self.assertEqual(stats['combined']['launches'],3072)
            self.assertEqual(stats['untrimmed']['launches'],4096)
def fixtures():
    """Deterministic clock cases with known choices, for a second implementation."""
    import json
    out=[]
    for it,speed in enumerate([{}, {'host':30_500_000},{'device':30_100_000,'host':30_200_000},
        {'device':30_100_000,'replica':29_900_000},
        {'device':29_500_000,(0,'device'):31_500_000,(1,'device'):31_500_000},
        {'device':30_100_000,'host':30_100_000},{'device':29_200_000}]):
        a=history(speed)
        if it==6:a.update(max_gap_ns=1_000_000_001,uninterrupted_telemetry=False)
        out.append((a,p.summarize(a)))
    assert [s['retest'] for d,s in out]==[None,'host','device',None,None,'device',None]
    print(json.dumps(out,separators=(',',':')))
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:fixtures()
    else:unittest.main()

