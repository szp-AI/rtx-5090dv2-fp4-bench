"""Descriptive overlap of sampled power-cap indications and FP4 throughput.
No changes to the official timed interval, no estimate of actual duration under a cap.
"""
from pathlib import Path
import sys,argparse,json
from bisect import bisect_left,bisect_right
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import need,NS,number,encode,sha,save,read,tops
WIDTHS=(10,20,30)
LABELS=('clear','set','mixed','uncovered')
def quantiles(v):
    d=sorted(v)
    return [d[0],d[(len(d)-1)//2],d[-1]]
def scan(data,samples,elapsed,widths):
    need(data and samples and elapsed>0 and all(0<=a<=b<=elapsed and f in [0,1] for a,b,f,*_ in samples)
        and all(y[0]>x[1] for x,y in zip(samples,samples[1:])),'read order')
    begin,end,flags,clock,temp=map(list,zip(*samples))
    left,right,done,cost=map(list,zip(*data))
    need(all(v==sorted(v) for v in (left,right,done)) and
         all(0<=a<=b<=c<=elapsed and k>0 for a,b,c,k in data),'timestamps')
    def accum(values):
        x=[0]
        for t in values:x.append(x[-1]+t)
        return x
    active=accum(flags);duration=accum(cost)
    clear=len(flags)-active[-1]
    runs=[0];i=0
    for i,v in enumerate(flags):
        if not v:runs[-1]+=1
        elif runs[-1] or i==0:runs.append(0)
    def describe(rows):
        n=len(rows)
        if not n:return None
        low,mid,high=quantiles([v[0] for v in rows])
        # Keep paired integers, to avoid rounding the order of ratios.
        def ratio(x):
            from fractions import Fraction
            return Fraction(x[1],x[2])
        ranked=sorted(rows,key=ratio)
        return dict(completions=[low,mid,high],event_counts=[[ranked[k][1],ranked[k][2]]
                       for k in (0,(n-1)//2,-1)],mhz=[min(v[3] for v in rows),max(v[4] for v in rows)],
                    thermal=[min(v[5] for v in rows),max(v[6] for v in rows)])
    groups=[]
    for width in widths:
        bucket={l:[] for l in LABELS}
        for start in range(elapsed//NS-width+1):
            a=start*NS;b=a+width*NS
            i=bisect_right(end,a)-1;j=bisect_left(begin,b)
            if i<0 or j==len(flags):bucket['uncovered'].append(None);continue
            n=active[j+1]-active[i]
            label='clear' if n==0 else 'set' if n==j+1-i else 'mixed'
            lo=bisect_left(left,a);hi=bisect_right(right,b)
            need(lo<hi,'window lacks enclosed launch')
            bucket[label].append((bisect_right(done,b)-bisect_right(done,a),hi-lo,duration[hi]-duration[lo],
               min(clock[i:j+1]),max(clock[i:j+1]),min(temp[i:j+1]),max(temp[i:j+1])))
        groups.append(dict(width=width,counts={k:len(v) for k,v in bucket.items()},
                     data={k:describe(v) for k,v in bucket.items() if k!='uncovered'}))
    return dict(readings=len(flags),set_count=active[-1],initial_clear=runs[0],
       clear_runs=sorted([k for k in runs if k],reverse=True),windows=groups)
def derive(d,rows,run):
    need(sha(encode(d))==run['artifact'] and sha(encode(rows))==run['times'] and len(rows)==run['n'],'binding')
    t=d['origin_ns'];elapsed=run['elapsed_ns']
    x=[[s['start_ns']-t,s['sample_ns']-t,int(bool(s['flags']&4)),s['clock'],s['C']]
       for s in d['samples'] if s['start_ns']>=t and s['sample_ns']<=t+elapsed]
    a=scan([[r[1],r[4],r[6],r[8]] for r in rows],x,elapsed,WIDTHS)
    return dict(schema='FP4/sampled-states/1',source=run['artifact'],report=a,causal_effect=None)
def check(x,r,e):
    h=x['report']
    need(x['schema']=='FP4/sampled-states/1' and x['causal_effect'] is None
         and x['source']==r['artifact']==e['source'] and r['mode']=='duration' and
         h['readings']==e['inside'] and h['set_count']==e['sampled_sw_limit'] and
         sum(h['clear_runs'])+h['set_count']==h['readings'] and h['clear_runs']==sorted(h['clear_runs'],reverse=True)
         and all(number(v) and v for v in h['clear_runs']) and number(h['initial_clear']) and
         (not h['initial_clear'] or h['initial_clear'] in h['clear_runs']),'sample binding')
    results=[]
    for q,w in zip(h['windows'],WIDTHS,strict=True):
        need(q['width']==w and set(q['counts'])==set(LABELS) and all(number(n) for n in q['counts'].values()) and
             sum(q['counts'].values())==r['elapsed_ns']//NS-w+1 and set(q['data'])==set(LABELS[:-1]),'count')
        row=dict(seconds=w,windows=q['counts'])
        for k,v in q['data'].items():
            need(bool(q['counts'][k])==(v is not None),'empty bin')
            if v is None:continue
            f=v['completions'];p=v['event_counts']
            need(len(f)==len(p)==3 and f==sorted(f) and all(number(j) and 0<j<=r['n'] for j in f) and
                 all(number(a) and number(b) and a<=r['n'] and min(a,b)>0 for a,b in p)
                 and all(a*d<=b*c for (a,b),(c,d) in zip(p,p[1:])),'distribution')
            for key,limit in [('mhz',10000),('thermal',63)]:
                y=v[key]
                need(len(y)==2 and all(number(z) and z<limit for z in y) and y[0]<=y[1],'meter')
            row[k]=dict(confirmed=[tops(j,w*NS) for j in f],events=[tops(a,b) for a,b in p])
        results.append(row)
    return results
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('--source',type=Path)
    opt=a.parse_args();r=read(root/'gpu_run.json');e=read(root/'energy_sweep.json')
    dest=root/'flag_windows.json'
    if opt.source:
        q=derive(read(opt.source/'run.json.gz'),read(opt.source/'times.json.gz'),r)
        check(q,r,e)
        if not dest.exists():save(dest,q,False)
        need(encode(read(dest))==encode(q),'mismatch')
    print(json.dumps(check(read(dest),r,e)))

