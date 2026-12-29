"""Synthetic PRL recoveries, recorder start rounding and deliberate discontinuities."""
from pathlib import Path
import sys,json,unittest,copy,bisect
sys.path.insert(0,str(Path(__file__).resolve().parent))
import steady_return as s
def source(h=1,missing=False,step=0,origin_extra=0,quiet=False):
    epoch=1800000000
    base=(epoch+360)*s.B+origin_extra
    n=h*3600+150
    meta=dict(step_ns=s.B,duration=n,reader_sha256=s.p.READER,utc_origin_ns=base)
    a=s.next_second(base)-epoch
    replies=[] if quiet else sorted([a,a,a+1,a+60,a+3600]+list(range(a+120,a+3600*h-5,33)))
    wins=[[t,'ok',33,80] for t in replies]+[[a+2,'invalid',0,0],[a+4,'stale',0,0]]
    wins.sort()
    reports=[[t,2800 if t!=1400 else None,bisect.bisect_right(replies,t),int(t>=a+2),50,60,394,13801,2300,800]
              for t in range(0,a+n,50)]
    parts=[dict(first=0,last=reports[-1][0],version='synthetic',jobs=[0],reports=reports,outcomes=wins)]
    data=dict(schema='peakminer-numeric-1',unit=s.r.WORK,parts=parts)
    rows=[]
    for i in range(n+1):
        if missing and i in [62,400]:continue
        t=i*s.B+900000
        rows.append([i,t,t+300000,t+500000,i*383000,400000,399000 if i==88 else 400000,
           382000,414000,382000,45+i%4,99,2245,13801,4 if i%50 else 0,t+550000+(step if i>=300 else 0)])
    return data,rows,meta,epoch,h
def fixtures():
    for args in [(1,), (2,True,0,89),(1,False,150_000_000,999_999_999),(1,False,-240_000_000,3,True)]:
        d,x,meta,epoch,h=source(*args)
        q=s.derive(s.r.Log(d),x,meta,epoch,h,h)
        yield [d,x,str(meta['utc_origin_ns']),epoch,h,h,q]
class Recovery(unittest.TestCase):
    def test_examples(self):
        for d,x,w,epoch,h,n,q in fixtures():
            t=q['total']
            self.assertEqual(t['limit_deviations'],1)
            self.assertEqual(t['stale'],1)
            self.assertEqual(t['invalid'],1)
            self.assertEqual(t['missing'],2 if h==2 else 0)
            self.assertEqual(t['confirmed'],sum(e[1]=='ok' and e[0]>s.next_second(int(w))-epoch for e in d['parts'][0]['outcomes']))
            st=s.verify(q)['total']
            self.assertFalse(st['complete_day'])
            self.assertLessEqual(st['mean_W'][0],383);self.assertGreaterEqual(st['mean_W'][1],383)
            if not t['confirmed']:self.assertIsNone(st['joules_per_TH'])
            case=copy.deepcopy(q);case['total']['accepted']+=1
            self.assertRaises(ValueError,s.verify,case)
    def test_coverage(self):
        d,x,meta,e,h=source()
        r=s.r.Log(d)
        def test(rows):s.derive(r,rows,meta,e,h,h)
        self.assertRaises(ValueError,test,x[:-190])
        x[500][4]-=10**6
        self.assertRaises(ValueError,test,x)
    def test_anchor(self):
        self.assertEqual(s.next_second(1741320520*s.B),1741320525)
        self.assertEqual(s.next_second(1741320520*s.B+1),1741320526)
if __name__=='__main__':
    if '--fixtures' in sys.argv:print(json.dumps(list(fixtures()),separators=(',',':')))
    else:unittest.main()

