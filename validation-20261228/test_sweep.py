"""Brute force at every integer endpoint on small invented examples."""
from pathlib import Path
import sys,random,unittest,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from energy_sweep import sweep
def brute(data,start,stop,w):
    rows=[]
    for t in range(start,stop-w+1):
        high=min(x[2] for x in data if x[0]>=t+w)-max(x[2] for x in data if x[1]<=t)
        low=max(x[2] for x in data if x[1]<=t+w)-min(x[2] for x in data if x[0]>=t)
        seen=sum(t<=x[3] and x[4]<=t+w and x[5] for x in data)
        rows.append((max(0,low),high,seen))
    return dict(width_ns=w,lower_mJ=min(q[0] for q in rows),upper_mJ=max(q[1] for q in rows),
                least_positive_readings=min(q[2] for q in rows))
def cases():
    r=random.Random(15213)
    for j in range(140):
        energy=0;clock=0;data=[]
        for _ in range(r.randint(4,22)):
            t=clock+r.randint(1,4)
            a=t+r.randint(0,3);b=a+r.randint(0,3)
            clock=b+r.randint(0,3)
            if j%13:energy+=r.randint(0,9)
            data.append((a,b,energy,t,clock,bool(j%7 and r.randrange(4))))
        start=data[0][1]+r.randint(0,1);stop=data[-1][0]-r.randint(0,1)
        for w in {1,2,stop-start,(stop-start)//2,r.randint(1,stop-start)}:
            if w>0:yield (data,start,stop,w),brute(data,start,stop,w)
    for key,val in [(0,99),(1,-1),(2,-1),(3,0),(4,100000),(5,1)]:
        x=[list(v) for v in data];x[1][key]=val
        yield (x,start,stop,1),None
    for a,b,w in [(start,stop,0),(start,stop,stop),(start,stop+5,5),(0,stop,2)]:
        yield (data,a,b,w),None
class Check(unittest.TestCase):
    def test_exact(self):
        count=0
        for inp,out in cases():
            if out is None:self.assertRaises(ValueError,sweep,*inp)
            else:self.assertEqual(sweep(*inp),out)
            count+=1
        self.assertGreater(count,600)
    def test_zero_inside(self):
        a=[(k,k,0 if k<120 else 900,k,k,False) for k in range(180)]
        q=sweep(a,0,179,60)
        self.assertEqual([q[k] for k in ('lower_mJ','upper_mJ','least_positive_readings')],[0,900,0])
        q=sweep(a,0,179,179)
        self.assertEqual((q['lower_mJ'],q['upper_mJ']),(900,900))
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(cases()),separators=(',',':')))
    else:unittest.main()

