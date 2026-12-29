"""Clock-event counter and instrument placement tests, all synthetic."""
from pathlib import Path
import sys,unittest,json,copy
from types import SimpleNamespace as NS
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from policy_meter import relative,Trace,audit
def record():
    us=[505050,511050,1051050,1056050]
    ns=[16,128,459_344_005,460_322_032]
    times=[[u*1000-10000,u*1000+10000] for u in us]
    raw=[[dict(kind=3,ns=ns[i],us=u,rc=0) for i,u in enumerate(us)],[dict(rc=3)]*4]
    return dict(origin_ns=510000000,elapsed_ns=545000000,end_ns=1060000000,
                clock_events=relative(times,raw))
def cases():
    x=record()
    yield x,audit(x)
    for k,j,v in [('us',2,0),('us',1,100000),('ns',1,-1),('ns',3,700000000),('us',3,10000000),
                  ('ns',3,1),('us',0,5),('ns',0,-1),('ns',3,1.5),('rc',2,3),('types',1,1)]:
        q=copy.deepcopy(x)
        q['clock_events']['values']['sw_power'][k][j]=v
        try:r=audit(q)
        except ValueError:r=None
        yield q,r
    for i in range(4):
        for j in range(2):
            q=copy.deepcopy(x)
            q['clock_events']['times'][i][j]+=10_000_000 if j else -10_000_000
            try:r=audit(q)
            except ValueError:r=None
            yield q,r
class Test(unittest.TestCase):
    def test_deltas(self):
        result=audit(record())
        self.assertEqual(result['fields']['sw_thermal'],dict(state='unavailable'))
        self.assertEqual(result['fields']['sw_power'],dict(state='reported',inner_ns=459343877,outer_ns=460322016,
            inner_reference_us=540000,outer_reference_us=551000))
        self.assertEqual(result['extra_ns'],6020000)
        self.assertEqual(result['omitted_ns'],5020000)
    def test_invalid(self):
        seq=list(cases())
        self.assertEqual(len(seq),20)
        for k in range(1,7):self.assertEqual(seq[k][1]['fields']['sw_power']['state'],'inconsistent')
        for k in range(7,12):self.assertIsNone(seq[k][1])
        self.assertGreaterEqual(sum(r is None for _,r in seq),9)
    def test_trace(self):
        for name,st,hit in [('cuda',1,False),('compute',0xc0000bba,True),('3d',0xc0000bba,False),('other',5,True)]:
            q={};values={name:(st,0.)}
            read=Trace(NS(reader=lambda _:lambda:values),q).reader(None)
            self.assertIs(read(),values)
            self.assertEqual(bool(q.get('unreadable')),hit)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(cases()),allow_nan=False,separators=(',',':')))
    else:unittest.main()

