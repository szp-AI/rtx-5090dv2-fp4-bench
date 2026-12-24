"""CPU-only verifier for the segmented, whole-event, and equal-work controls.
No GPU, third-party dependencies or network. Python 3.10+.
"""
from pathlib import Path
from statistics import median
from itertools import product
from math import isclose
from collections import Counter
import gzip,json

ROOT=Path(__file__).resolve().parent
rates={'u8mix':800,'fp4sp':3352,'ffma':None}
def need(x,why):
    if not x:raise ValueError(why)
def same(x,y):
    need(isclose(x,y,rel_tol=1e-9,abs_tol=1e-8),'derived field')
def ops(mode,nt,level=4096):
    # Per block, multiply and add separately. Sparse FP4 uses logical dense k.
    return (nt//32)*32*level*{'u8mix':2*16*8*32,'fp4sp':2*16*8*128,'ffma':4*32*2}[mode]

def load(name):
    p=ROOT/('k780_'+name)
    with (gzip.open if p.suffix=='.gz' else open)(p,'rt',encoding='ascii') as f:r=json.load(f)
    need(r['SMs']==170 and r['lane_checks'] and r['shmem']==65536,'preflight')
    need(r['mode'] in ('shared','idle'),'load conditions')
    for row in r['rows']+[r['pre'],r['final']]:
        need(row['limit']==400 and row['C']<70,'telemetry')
    print(name,r['mode'],len(r['rows']),'records')
    return r

def segments(obj):
    data=obj['rows']
    keys=list(product(rates,[256,512],[1,32],range(9)))
    need(Counter((a['mode'],a['nt'],a['parts'],a['rep']) for a in data)==Counter(keys),'segment design')
    for m,nt in product(rates,[256,512]):
        timed=[a for a in data if (a['mode'],a['nt'])==(m,nt)]
        values=[]
        for p in (1,32):
            group=[a for a in timed if a['parts']==p]
            aggregate=170*len(group)*ops(m,nt)/1e9/sum(a['event_ms'] for a in group)
            print(m,nt,p,'aggregate event %.4f'%aggregate)
            for a in group:
                need(a['ops_block']==ops(m,nt) and 0<a['event_ms']<550,'work count')
                need(len(a['ns'])==len(a['ids'])==len(set(a['ids']))==170 and a['moved']==0,'SM map')
                need(all(len(q)==p+1 and all(y>x for x,y in zip(q,q[1:])) for q in a['ns']),'segment order')
                t=list(zip(*a['ns']))
                need(min(t[0])==0 and max(t[0])<min(t[-1]),'nonoverlap')
                if p==1 or not rates[m]:continue
                # Use earliest START and latest END among all 170 CTAs.
                # No per-SM extrapolation. Count streaks only when every
                # constituent interval also independently clears the threshold.
                for i in range(p):
                    for j in range(i+1,p+1):
                        end=max(t[j])
                        if ops(m,nt)*170/p/1000/(end-min(t[j-1]))<rates[m]:break
                        span=end-min(t[i])
                        v=ops(m,nt)*170*(j-i)/p/1000/span
                        if v>=rates[m]:values.append((span,v,i,j,a['rep']))
        if rates[m]:
            single=[x for x in values if x[3]-x[2]==1]
            print('passing segments',len(single),'of 288, launches with a pass',len({x[4] for x in single}),
                  'longest streak (ns, TOPS, start, end, repetition)',max(values,default=None))

def whole(obj,ref):
    levels=[256,512,768,896,1024,2048,4096]
    rows=obj['rows']
    need(Counter((a['mode'],a['level'],a['rep']) for a in rows)==Counter(product(rates,levels,range(17))),'whole event design')
    for a in rows:
        m,n=a['mode'],a['level']
        need(obj['ptx'][m]==ref['ptx_sha256'][m+'256'],'PTX digest')
        need(a['nt']==256 and a['blocks']==170 and a['ops_block']==ops(m,256,n) and 0<a['ms']<550,'whole work')
        start,end,cycles,first,last=zip(*a['timing'])
        need(first==last and len(first)==len(set(first))==170 and min(start)==0 and min(cycles)>0,'CTA endpoints')
        need(a['common_ns']==min(end)-max(start)>0,'CTA overlap')
        same(a['event_T'],170*ops(m,256,n)/1e9/a['ms'])
        same(a['span_T'],170*ops(m,256,n)/1000/max(end))
        same(a['clock_from_timers_MHz'],median(1000*c/(e-s) for s,e,c in zip(start,end,cycles)))
        same(a['SM_ops_per_cycle'],ops(m,256,n)/median(cycles))
    for m in rates:
        hit=[]
        for n in levels:
            g=[a for a in rows if (a['mode'],a['level'])==(m,n)]
            peak=max(a['event_T'] for a in g)
            med=median(a['event_T'] for a in g)
            pooled=ops(m,256,n)*170*len(g)/1e9/sum(a['ms'] for a in g)
            good=[a for a in g if rates[m] and a['event_T']>=rates[m]]
            print(m,n,'median %.3f pooled %.3f peak %.3f'%(med,pooled,peak),'hits',len(good) if rates[m] else 'n/a')
            hit.extend(good)
        if hit:print(m,'hits',len(hit),'longest ms',max(x['ms'] for x in hit),
            'minimum global span TOPS in passing set',min(x['span_T'] for x in hit),
            'estimated clock MHz range',min(x['clock_from_timers_MHz'] for x in hit),max(x['clock_from_timers_MHz'] for x in hit))

def queue(obj,ref):
    counts=[1,2,4,8,16]
    rows=obj['rows']
    need(obj['ptx']==ref['ptx'],'queue PTX')
    need(Counter((a['mode'],a['count'],a['rep']) for a in rows)==Counter(product(rates,counts,range(21))),'queue design')
    for mode,n in product(rates,counts):
        v=[a for a in rows if (a['mode'],a['count'])==(mode,n)]
        work=170*ops(mode,256)
        need(all(a['ops']==work and 0<a['event_ms']<550 and a['wall_s']>0 for a in v),'queue work')
        event=len(v)*work/1e9/sum(a['event_ms'] for a in v)
        wall=len(v)*work/1e12/sum(a['wall_s'] for a in v)
        peak=max(work/1e9/a['event_ms'] for a in v)
        print(mode,n,'event %.4f batch wall %.4f peak %.4f'%(event,wall,peak))

if __name__=='__main__':
    for prefix in ('','idle_'):
        segments(load(prefix+'windows.json'))
        durations=load(prefix+'duration.json.gz')
        whole(durations,json.loads((ROOT/'k780_scale.json').read_text('ascii')))
        queue(load(prefix+'queue.json'),durations)
