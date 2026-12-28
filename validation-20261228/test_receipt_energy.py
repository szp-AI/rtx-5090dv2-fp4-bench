"""Tests with two full synthetic sample grids. No data access or device needed."""
from pathlib import Path
import sys,unittest,copy
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import receipt_energy as r
from prl_review import WORK,Log
B=r.B
def testdata():
    t0=100;end=t0+86400
    changes=[203,321,330,400,550,550,681,2001,43190,43521,43595,44202,44920,86001]
    outcomes=[[t,'ok',100,None] for t in changes]+[[j,'closed',None,None] for j in (429,431,433,456)]
    reports=[[j,2800,sum(1 for t in changes if t<=j),0,56,50,400,14000,2800,900] for j in range(0,end+61,60)]
    log=Log(dict(schema='peakminer-numeric-1',unit=WORK,parts=[dict(first=0,last=reports[-1][0],version='synthetic',
         jobs=[1,445,458,677],reports=reports,outcomes=sorted(outcomes))]))
    def power(n):
        tick=n*B
        return [n,tick,tick+10000,tick+1000000,n*400000,400000,400000,400000,400000,400000,55,100,2800,14001,4,tick]
    raw=[power(i) for i in range(end+1)]
    for t in (203,43521,44202,44920):
        raw[t][11]=25;raw[t][8]=90000
        for j in range(t+1,t+11):raw[j][4]-=8000
    rows=list(range(0,end+1))
    rows[2000]=1999
    raw[43595][5]=350000
    meter=(raw,rows,B)
    return log,[meter,meter],0,[[0,0,1,430*B,0],[1,1,2,489*B,0]],t0,True
class Evaluations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.z=r.export(*testdata())
    def test_mining(self):
        z=self.z['periods'];q=z['discovery']
        self.assertEqual(q['closure'],dict(closed=4,combined=[2,16],clipped=0,unobserved_return=0,failed_status=2,failed_at_closure=1))
        self.assertEqual(q['meters'][0]['rejected'],dict(boundary=0,event=4,job=1,clock=1,limit=0))
        self.assertEqual(z['second']['meters'][0]['rejected']['limit'],1)
        self.assertEqual(z['after_15min']['receipts'],3)
        self.assertEqual(z['discovery']['meters'][0]['raw']['repeated'],1)
    def test_energy(self):
        q=r.verify(self.z)['discovery']['meters'][0]
        self.assertEqual(q['eligible'],3)
        self.assertEqual(q['low_util_counts'],[0,1,0])
        self.assertLess(q['mean_W'][1],q['mean_W'][0])
        self.assertEqual(q['raw']['low_util']['near_low'],1)
        self.assertAlmostEqual(q['change_W'],1.)
    def test_changes(self):
        for k in range(9):
            d=copy.deepcopy(self.z)
            v=d['periods']['second'];u=v['meters'][0]
            if k==0:d['offsets'][0]=10
            if k==1:u['windows'][0][1]=-1
            if k==2:u['windows'][0][2]=101
            if k==3:u['raw']['filters']['low_util']['near'][0]+=25
            if k==4:u['raw']['nearby'][0]+=999999
            if k==5:v['receipts']+=1
            if k==6:v['closure']['combined']=[86400]
            if k==7:d['periods'].pop('after_15min')
            if k==8:u['rejected']['job']+=1
            self.assertRaises(ValueError,r.verify,d)
def dual():
    import subprocess,tempfile,csv,json,gzip
    log,meters,_,api,anchor,complete=testdata()
    record=r.export(log,meters,0,api,anchor,True)
    r.verify(record)
    with tempfile.TemporaryDirectory() as d:
        d=Path(d)
        buf=d/'hist.json.gz'
        import fixed_time as clocks
        raw=dict(schema='peakminer-numeric-1',unit=WORK,parts=log.parts)
        raw['binding']=clocks.bind(raw,12345,'00'*32)
        buf.write_bytes(gzip.compress(json.dumps(raw).encode()))
        trace=d/'api.csv'
        with trace.open('w',newline='') as f:
            a=csv.writer(f);a.writerow(r.FIELDS)
            for k in api:a.writerow([*k[:3],k[3]+12345*B,k[4]])
        power=d/'power.csv';meta=d/'method.json'
        with power.open('w',newline='') as f:
            w=csv.writer(f);w.writerow(r.NVML)
            for z,t in zip(meters[0][0],meters[0][1]):w.writerow(z[:15]+[t*B+1000000])
        meta.write_text('{"utc_origin_ns":12345000000000}')
        out=d/'public.json';out.write_text(json.dumps(record))
        args=['node','--permission','--allow-fs-read='+str(d),'--allow-fs-read='+str(root),str(root/'receipt_v8.cjs'),
            str(out),str(buf),'12345',str(trace),str(power),str(meta),str(anchor),str(d),'--synthetic']
        subprocess.run(args,check=True)
        record['periods']['second']['meters'][1]['windows'][0][4]+=1
        out.write_text(json.dumps(record))
        z=subprocess.run(args,capture_output=True)
        r.require(z.returncode and b'AssertionError' in z.stderr,'wrong energy accepted')
        print('Cross-check rejected altered reading')
if __name__=='__main__':
    if sys.argv[1:]==['--dual']:dual()
    else:unittest.main()

