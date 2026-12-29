"""Independent exhaustive pairs of endpoints. Synthetic cases only."""
import sys,json,random,itertools,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import gap_windows as g

def exhaustive(rows,p,q):
    n=len(rows);margin=1000*p['host_slack_ns_per_stamp']
    low=lambda x:max(0,(1000-q)*x-p['event_add_ns']*1000)
    high=lambda x:(1000+q)*x+p['event_add_ns']*1000
    values={}
    for i,j in itertools.combinations(range(n),2):
        a,b=rows[i],rows[j]
        inner=(b[0]-a[1])*1000-2*margin+sum(map(low,b[2]+a[4]))
        outer=(b[1]-a[0])*1000+2*margin-sum(map(low,a[2]+b[4]))
        small=max(0,inner-sum(high(x[3]) for x in rows[i+1:j]))
        large=outer-sum(low(x[3]) for x in rows[i:j+1])
        if small>large: raise AssertionError((i,j))
        values.setdefault(j-i,[]).append((small,large))
    extrema={k:[min(z[0] for z in v),max(z[1] for z in v)] for k,v in values.items()}
    fails={}
    for u in p['threshold_us']:
        a=max([0]+[w for w,x in extrema.items() if x[0]<=u*w*10**6])
        b=max([0]+[w for w,x in extrema.items() if x[1]>=u*w*10**6])
        fails[str(u)]=[a,b]
    return dict(full_ps=extrema[n-1],windows={str(w):extrema[w] for w in p['widths'] if w<n},exceptions=fails)
def synthetic():
    rng=random.Random(506117)
    for i in range(113):
        n=rng.randint(2,18);rows=[]
        p=dict(g.policy(),widths=list(range(1,n+2)),threshold_us=[1,250,400,500,600,700],
               event_permille=[0,1,5,10],host_slack_ns_per_stamp=0 if i<12 else rng.choice([10**6,100,0]),
               event_add_ns=0 if i<12 else rng.choice([0,2000]))
        t=(1 if i%2 else 1798)*10**9
        for j in range(n):
            u=[rng.randrange(2_000_000) for _ in range(1+i%2)]
            d=[rng.randrange(800_000) for _ in range(1+i%2)]
            core=rng.randrange(29_000_000,31_000_000)
            extra=[0,0] if i<12 else [rng.randrange(32_000_000),rng.randrange(1_000_000)]
            rows.append([t-sum(u)-extra[0],t+core+sum(d)+extra[1],u,core,d])
            t+=core+(500000+(i%3)-1 if i<12 else rng.randrange(1_000_000))
        yield rows,p,{str(q):exhaustive(rows,p,q) for q in p['event_permille']}

class Test(unittest.TestCase):
    def test_exhaustive(self):
        for rows,p,data in synthetic():self.assertEqual(g.analyze(rows,p),data)
    def test_ties(self):
        count=0
        for n in range(2,7):
            a=list(itertools.product([0,2],repeat=n))
            for x,y,m,t in itertools.product(a,a,[0,1,2],[1,-1]):
                exact=max([0]+[j-i for i,j in itertools.combinations(range(n),2)
                                 if (y[j]-x[i]-m*(j-i))*t<=0])
                self.assertEqual(exact,g.longest(x,y,m,t))
                count+=1
        self.assertEqual(count,32736)
    def test_invalid(self):
        rows,p,_=next(synthetic())
        self.assertRaises(ValueError,g.analyze,rows[:1],p)
        self.assertRaises(ValueError,g.analyze,[rows[0]]*2,p)
        for value in [-1,False,0,1.5,10**9]:
            bad=[list(v) for v in rows];bad[1][3]=value
            self.assertRaises(ValueError,g.analyze,bad,p)
if __name__=='__main__':
    if sys.argv[1:]==['--fixtures']:print(json.dumps(list(synthetic()),separators=(',',':')))
    else:unittest.main()
