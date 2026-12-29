"""Exact extrema over ALL integer-nanosecond intervals at least W long.
Rates are compared as rationals with arbitrary-precision integer arithmetic.
No start times or measurements from different runs are joined.
"""
from pathlib import Path
import sys,json,argparse
from itertools import groupby
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import read,sha,cut,number,need,save,encode,OPS,NS
PIN='64c8e5e3afbe84a330743dc9289d2500b5af85d93b476058b19d8b284e483b5b'
def plan():
    f=root/'band_plan.json'
    need(sha(f.read_bytes().replace(b'\r\n',b'\n'))==PIN,'exposure policy')
    return read(f)
def states(times,end):
    """Each prefix count is constant on the inclusive integer range [a,b]."""
    need(number(end) and end>0 and times==sorted(times) and
         all(number(t) and 0<t<=end for t in times),'completion clock')
    rows=[];left=0;count=0
    for t,g in groupby(times):
        rows.append((left,t-1,count))
        count+=sum(1 for _ in g);left=t
    rows.append((left,end,count))
    return rows
def fixed_high(rows,w):
    # For a state with start time a, the largest b=a+w belonging to
    # that end plateau is unnecessary: the earliest end minimizes the
    # left-prefix count. Always include the first possible endpoint w.
    i=0;v=0
    for a,b,c in rows:
        if b<w:continue
        x=max(w,a)-w
        while rows[i][1]<x:i+=1
        v=max(v,c-rows[i][2])
    return [v,w]
def optimum(rows,w,maximum):
    """Improve the current rational p/q by maximizing signed gain q*C-p*T.
    The next ratio must strictly improve, and the endpoint set is finite.
    For a minimum widen both ends. For a maximum shrink both up to W,
    treating windows that hit exactly W via fixed_high.
    """
    need(number(w) and 0<w<=rows[-1][1],'minimum exposure')
    start=1 if maximum else 0
    stop=1-start
    direction=1 if maximum else -1
    p,q=fixed_high(rows,w) if maximum else (rows[-1][2],rows[-1][1])
    while True:
        i=0;best=0;seen=None
        for z in rows:
            last=z[stop]
            while i<len(rows) and rows[i][start]<=last-w:
                a=rows[i][start];c=rows[i][2]
                value=(c*q-a*p)*direction
                if seen is None or value<seen:
                    seen=value;first=a;offset=c
                i+=1
            if seen is None:continue
            gain=(z[2]*q-last*p)*direction-seen
            if gain>best:
                best=gain;next_p=z[2]-offset;next_q=last-first
        if not best:return [p,q]
        need(w<=next_q and (next_p*q-p*next_q)*direction>0,'strict improvement')
        p,q=next_p,next_q
def solve(times,end,widths):
    s=states(times,end)
    return {str(w):[optimum(s,w,False),optimum(s,w,True)] for w in widths}

def extract(a,b):
    specs=plan();g=read(root/'gap_comparison.json')
    out=dict(settings=PIN,gap=sha(encode(g)),qualification=None)
    for tag,f in [('immediate',a),('deferred',b)]:
        source=cut(f);summary=g[tag]
        need(sha(source)==summary['source'],'same trace')
        d=json.loads(source)
        if tag=='immediate':times=[v[6] for v in d]
        else:
            x=d['segment'];times=[v[7]-x['start_ns'] for v in x['rows']]
        need(len(times)==summary['shots'],'verified count')
        out[tag]=solve(times,summary['elapsed_ns'],[w*NS for w in specs['bands']])
    verify(out);return out

def verify(doc):
    g=read(root/'gap_comparison.json')
    s=plan()
    need(doc['settings']==PIN and doc['gap']==sha(encode(g)) and doc['qualification'] is None,'sources')
    result=[]
    def tops(pair):
        return OPS*pair[0]/(1000*pair[1])
    earlier=read(root/'gpu_run.json')
    prior={}
    for seconds in s['bands']:
        width=seconds*NS
        for side in ('immediate','deferred'):
            m=g[side];v=doc[side]
            need(set(v)=={str(w*NS) for w in s['bands']},'band coverage')
            lo,hi=v[str(width)]
            need(all(number(n) and 0<n<=m['shots'] and number(dt) and width<=dt<=m['elapsed_ns']
                     for n,dt in (lo,hi)),'rate inputs')
            need(lo[0]*m['elapsed_ns']<=m['shots']*lo[1] and
                 hi[0]*m['elapsed_ns']>=m['shots']*hi[1],'includes complete run')
            if side in prior:
                a,b=prior[side]
                need(a[0]*lo[1]<=lo[0]*a[1] and b[0]*hi[1]>=hi[0]*b[1],'nested extrema')
            if side=='immediate' and str(seconds) in earlier['windows']:
                hist=earlier['windows'][str(seconds)]
                need(lo[0]*width<=hist[0][0]*lo[1] and hi[0]*width>=hist[-1][0]*hi[1],'known widths')
            prior[side]=(lo,hi)
        old,new=prior.values()
        x=new[0][0]*old[1][1];y=old[1][0]*new[0][1]
        result.append(dict(seconds=seconds,immediate=list(map(tops,old)),deferred=list(map(tops,new)),
            min_gain_pct=100*(x-y)/y,strict=x>y))
    return result
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',nargs=2,type=Path)
    args=parser.parse_args();target=root/'sustained_bands.json'
    if args.source:
        found=extract(*args.source)
        if not target.exists():save(target,found,False)
        need(encode(found)==encode(read(target)),'changed intervals')
    print(json.dumps(verify(read(target)),indent=2))
