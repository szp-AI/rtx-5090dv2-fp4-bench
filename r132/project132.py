"""A clock-only export with assignments. No paths, local board tags or arbitrary receipt strings."""
from pathlib import Path
import sys,re
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents132 import need,a,b,enc,sha,effects106,assess113,effects101
import timing132 as m
STAGES={105:(1543,88),116:(535,56),106:(1854,18),'basis':(717,90),'partial':(24,8),'trial':(2232,18),113:(1080,18)}
ACTIVE={106:(768,864,192),'trial':(384,1728,96),113:(384,576,96)}
def integer(x,lo,hi):return type(x) is int and lo<=x<=hi
def elapsed(r):
    i=r['include_start'];j=r['begin_ns'];end=r['end_ns']
    return [i,j-i,r['wall_ns'],r['inside_ns'],r['event_ns'],r['checked_ns']-end]
def back(row):
    need(type(row) is list and len(row)==6 and all(integer(v,0,120*10**9) for v in row),'time vector')
    start,head,wall,inside,event,tail=row
    need(head>0 and tail>0 and 0<inside<=wall<1400*10**6 and 0<event<1200*10**6,'durations')
    begin=start+head
    end=begin+wall
    return dict(include_start=start,begin_ns=begin,submit_ns=end-inside,end_ns=end,checked_ns=end+tail,
                wall_ns=wall,inside_ns=inside,event_ns=event,errors=0,boundaries=True,words=m.WORDS)
def flatten(k,d,review,pair):
    p=review['policy']
    result=dict(stage=k,rows=len(d['rows']),observed_end_ns=d['end_ns'],
        inputs_returned=review['transfers']['inputs_after'],polls=review['board']['polls'],pair=[sha(x) for x in pair])
    if k in ACTIVE:
        result.update(usable=p['timing_usable'],gap_ns=p['internal_gap_ns'],event_excess=p['event_excess'],
            ranges=p['exact_tensor_ranges'],bits=[row[1] for row in d['draws']],
            vectors=[elapsed(x) for x in d['rows'] if x['phase'] in ('plain','draw')],
            scoring=sha(enc(p['results'])))
    return result
def setrow(row,desc):
    phase,index,slot,tag=desc
    row.update(phase=phase,index=index,slot=slot,tag=tag)
def visible_limits(k,v,rows):
    """Necessary timing constraints in R101, R106, R113, R61 and R78.
    Retain legitimate unscored records. Counts cover the entire original run,
    including the layout, warm-up and profiled rows omitted from the export.
    """
    n,d,post=ACTIVE[k]
    pre=STAGES[k][0]-n-d-post
    need(pre=={106:30,113:24,'trial':24}[k] and len(rows)==n+d,'profile counts')
    excess=sum(999*r['event_ns']-2000000>1000*r['wall_ns'] for r in rows)
    declared=v['event_excess']
    need(excess<=declared<=excess+pre+post and (not v['usable'] or not declared),
         'inconsistent event excess')
    finish=v['observed_end_ns']
    first=rows[0]['include_start']
    last=rows[-1]['checked_ns']
    # R61 has a twelfth idle reading, one pre-work sample, and two closing
    # samples. Each unexported row needs at least four integer clock ticks.
    idle=11900000000
    need(first>=idle+2+4*pre and last+4*post+3<=finish<120*10**9,'monitor bracket')
    need(last+4*(post-1)+1<111*10**9,'trailing launch deadline')
    gap=v['gap_ns']
    previous=None
    for i,r in enumerate(rows):
        start=r['include_start']
        if previous is not None:
            draw=(i%352>=64) if k=='trial' else (i>=n)
            decision=(k!='trial' and i==n)
            need(start-previous>=1+int(draw)+int(decision),'missing assignment time')
            need(start-previous<=gap,'gap between rows')
        need(r['wall_ns']<=gap,'gap across computation')
        previous=r['checked_ns']
    # Non-forced polls occur at most once per 205 ms, and at most twice
    # per original row. At most one paired retry per sample, none at zero.
    max_samples=15+min(2*STAGES[k][0],(finish-idle-1)//205000000)
    polls=v['polls']
    need(18<=polls<=2*max_samples-1,'impossible poll count')
    # Consecutive energy-read endpoints from sample 12 through the first
    # closing sample bracket every active row. q polls imply <= q-14 gaps.
    need(0<gap<finish-idle and (polls-14)*gap>=last-first+4*(pre+post)+2,
         'insufficient sampling span')
    return excess
def recover(k,v):
    n,d,g=ACTIVE[k]
    bits=v['bits']
    need(type(bits) is list and len(bits)==d and all(integer(u,0,1) for u in bits),'assignment')
    need(type(v['vectors']) is list and len(v['vectors'])==n+d,'vector count')
    rows=list(map(back,v['vectors']))
    visible_limits(k,v,rows)
    last=0
    for r in rows:
        need(last<r['include_start'] and r['checked_ns']<v['observed_end_ns'],'timing order')
        last=r['checked_ns']
    if k=='trial':
        order=(r for r in b.schedule.order(bits) if r[0] in ('plain','draw'))
        for r,key in zip(rows,order,strict=True):setrow(r,key)
        z=effects101.analyze(rows,v['usable'])
    else:
        p,e=(a.s.p,effects106) if k==106 else (a.t.p,assess113)
        x,y=rows[:n],rows[n:]
        for r,key in zip(x,p.calibrated(),strict=True):setrow(r,key)
        choices=p.select(x)
        for r,key in zip(y,p.probe_order(choices,bits),strict=True):setrow(r,key)
        z=e.analyze(x,y,v['usable'])
    need(sha(enc(z))==v['scoring'],'score does not match the original')
    return rows,z
def summarize(v):
    common='stage rows observed_end_ns inputs_returned polls pair'.split()
    extra='usable gap_ns event_excess ranges bits vectors scoring'.split()
    k=v['stage']
    need(type(k) in (int,str) and k in STAGES and set(v)==set(common+(extra if k in ACTIVE else [])),'fields')
    need(type(v['pair']) is list and len(v['pair'])==2 and
         all(type(h) is str and re.fullmatch('[a-f0-9]{64}',h) for h in v['pair']),'receipt references')
    values=[v[t] for t in ('rows','observed_end_ns','inputs_returned','polls')]
    need(all(integer(z,1,120*10**9) for z in values) and (v['rows'],v['inputs_returned'])==STAGES[k] and
         v['polls']<1000000,'counts')
    out={key:v[key] for key in common if key!='pair'}
    out.update(word_count=v['rows']*m.WORDS,duration_pass=None)
    if k in ACTIVE:
        need(type(v['usable']) is bool and integer(v['gap_ns'],1,120*10**9) and
             integer(v['event_excess'],0,v['rows']) and type(v['ranges']) is int and v['ranges']==ACTIVE[k][2] and
             (not v['usable'] or v['gap_ns']<=10**9 and v['event_excess']==0),'screen eligibility')
        r,z=recover(k,v)
        out.update(usable=v['usable'],candidates=z['candidates'],panels=m.balanced(k,r),
                   ranges=v['ranges'],event_excess=v['event_excess'],gap_ns=v['gap_ns'])
    return out
def compare(k,pair,report,unpack):
    doc=unpack(pair[0])
    v=flatten(k,doc,report,pair)
    need(enc(summarize(v))==enc(m.evaluate(k,doc,report)),'lossy comparison')
    return v
