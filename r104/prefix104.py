"""Coarse PM timing at a fixed instruction rank. Hypothetical segment selection only."""
from pathlib import Path
from bisect import bisect_left,bisect_right
from itertools import accumulate
from fractions import Fraction
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import design104 as d
from design104 import need,enc,digest,HERE,ROOT,U,G,T,LOGICAL,PER
from build104 import bind
H55='2bc53b3efac297ef0a18d775307b4e90c1e8e6a87712da0ce084be5c62bbb8d6'
MS=10**6
GOALS=(500000,900000,1000000)
GRID=(7,128)
def nat(v):return type(v) is int and v>=0
def goal(ns):return (ns*G+U-1)//U
class First:
    def __init__(self,rows):
        need(type(rows) is list and rows and all(type(v) is list and len(v)==2 and
            all(nat(k) for k in v) and v[0]>0 for v in rows),'counts')
        self.time=list(accumulate((v[0] for v in rows),initial=0))
        self.c=list(accumulate(v[1] for v in rows))
        self.i=bisect_left(self.c,1)
        need(self.c[-1]>0,'no work')
        self.a,self.b=self.time[self.i:self.i+2]
    def span(self,n):
        need(type(n) is int and 1<=n<=self.c[-1],'work rank')
        if n==1:return [0,0]
        j=bisect_left(self.c,n)
        # The first counted instruction is in [a,b]. The ranked
        # instruction is in bin j. Only bin order is imposed.
        return [max(0,self.time[j]-self.b),self.time[j+1]-self.a]
    def count(self,t):
        need(nat(t) and t>0,'window')
        start=bisect_right(self.time,self.a+t)-1
        stop=min(len(self.c),bisect_left(self.time,self.b+t))
        return [max(1,self.c[start-1] if start else 0),self.c[stop-1]]
    def candidate(self,c):
        # Work-equivalent ranks, with a hypothetical fresh prefix per segment.
        # These are deliberately not assembled into an observed throughput.
        ns=[self.span(2*n*PER) for n,_ in d.chain(c)]
        return [sum(x) for x in zip(*ns,strict=True)]
    def sliding(self):
        first=self.i
        c=[0]+self.c
        e=self.time
        accepted=[]
        for i in range(first,len(self.c)):
            # For a moving start in [e_i,e_{i+1}) the latest touched bin
            # ends just at or after e_{i+1}+MS.
            j=bisect_left(e,e[i+1]+MS,lo=i+1)-1
            if j>=len(self.c):j=len(self.c)-1
            if c[j+1]-c[i]<goal(MS):continue
            for k in range(i,j+1):
                n=c[k+1]-c[i]
                if n<goal(MS):continue
                lo,hi=max(e[i],e[k]-MS),min(e[i+1],e[k+1]-MS)
                if lo<hi:
                    inner=c[k]-c[i+1]
                    accepted.append(dict(pair=[i,k],total=n,open_start=[lo,hi],
                        min_delay_ns=max(0,lo-self.b),edge_work=goal(MS)-inner,
                        edge_ns=MS-e[k]+e[i+1],slack=n-goal(MS)))
        return accepted
def run(pow=H55):
    bins=json.loads(gzip.decompress(d.fixed(ROOT/'r55/fp4_bins.json.gz',pow)))
    import tight102
    matches=list(tight102.rows())[:3]
    need(len(bins)==3,'inputs')
    rows=[];cal=[]
    for j,v in enumerate(bins):
        key,i,_,e,t,_=matches[j]
        a=First(v);cal.append(a)
        need(key=='fp4' and i==j and a.time==e and a.c==list(accumulate(t)) and a.c[-1]*6==T,'trace identity')
        table=[]
        for dur in GOALS:
            ab=a.count(dur);lr=a.span(goal(dur))
            need((lr[0]>=dur)==(ab[1]<goal(dur)) and (lr[1]<=dur)==(ab[0]>=goal(dur)),'rank duality')
            table.append(dict(ns=dur,required=goal(dur),count=ab,rank_ns=lr))
        rows.append(dict(first=a.i,bracket_ns=[a.a,a.b],bins=len(v),tensor=a.c[-1],fixed=table,sliding=a.sliding()))
    alternatives=[]
    for c in range(GRID[0],GRID[1]+1):
        durations=[a.candidate(c) for a in cal]
        n,r=divmod(d.BLOCKS,c)
        strong=sum(max(a.span(2*k*PER)[1] for a in cal) for k,_ in d.chain(c))
        best=sum(min(a.span(2*k*PER)[0] for a in cal) for k,_ in d.chain(c))
        extra=8*d.WORDS*(c-1)
        allowance=Fraction(LOGICAL-strong*G,(c-1)*G)
        need(best<=min(l for l,h in durations) and strong>=max(h for l,h in durations),'envelope')
        alternatives.append(dict(n=c,whole=n,longer=r,segments_ns=durations,combined_ns=[best,strong],
            extra_result_bytes=extra,low_margin_ops=LOGICAL-strong*G,high_margin_ops=LOGICAL-best*G,
            spare_ns_per_boundary=[allowance.numerator,allowance.denominator]))
    def edge(i):
        return [next(x['n'] for x in alternatives if x['segments_ns'][k][i]*G<=LOGICAL) for k in range(3)]
    best=max(alternatives,key=lambda x:Fraction(*x['spare_ns_per_boundary']))
    return dict(input_sha=pow,device_run=False,physical_bound=False,observed_tops=None,
        first_windows=rows,projected=alternatives,first_possible=edge(0),first_conservative=edge(1),
        strongest_setup_margin=best['n'],sweep=list(GRID),ns_budget_floor=LOGICAL//G)
if __name__=='__main__':
    need(sys.argv[1:] in [[],['--write']],'arguments')
    x=run()
    print('PM rows',sum(r['bins'] for r in x['first_windows']),x['first_possible'],x['first_conservative'],x['strongest_setup_margin'])
    print('conditional',bind('prefix104.json',enc(x)+b'\n',len(sys.argv)>1))