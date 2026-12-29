"""Recompute schedule, timing, observer coverage and both per-warp brackets."""
from pathlib import Path
from collections import Counter
from fractions import Fraction
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme75 as a,flow67,record75 as rec,marks69 as first,paired75
from scheme75 import HOME,OFFSET,LABELS,REPS,N,need,digest,encoded,THRESHOLD,LOGICAL,WORDS,SHOTS
def pins():
    return {k:digest((HOME/k).read_bytes()) for k in ['plan75.json','images75.json']}
def controls():
    p=a.protocol()
    need((HOME/'plan75.json').read_bytes()==encoded(p)+b'\n','plan')
    _,old=a.review69.controls()
    pack=json.loads((HOME/'images75.json').read_bytes())
    meta=pack['images'];proof=pack['proof']
    need(pack['device_run'] is False and set(meta)=={'q0','dynamic','paired'} and
        all(meta[k]==old['images'][k] for k in ['q0','dynamic']),'control images')
    pair=meta['paired']
    need(pair['source']==p['source'] and 0<pair['reg']==proof['body']['registers']<=168 and
        pair['nt']==128 and len(proof['spans'])==2 and proof['stores']==72 and
        flow67.verify(proof['body'])==proof['verified'],'loop')
    return p,pack

def capacity(d,images):
    a.a.prior.caps(d['device_capacity'],images)
    caps=d['probe_capacity']
    need(set(caps)=={'dynamic','paired'},'probe capacity')
    for name,by in caps.items():
        need(set(by)=={'2','4'} and by['4']==d['device_capacity'][name],'probe')
        for w in a.WIDTHS:
            n=by[str(w)]
            need(type(n) is int and n>0 and n*32*w<=1536 and n*32*w*images[name]['reg']<=65536,'occupancy')
def validate_rows(rows,p):
    need(type(rows) is list and len(rows)==600,'rows')
    z=0;launches=0
    for r,plan in zip(rows,p['schedule'],strict=True):
        need(set(r)==set('phase index side pos tag count launches grid mode warps markers include_start begin_ns end_ns checked_ns event_ns wall_ns with_checks_ns words errors boundaries'.split()),'row schema')
        need(all(type(v) is int and -1<=v<2**53 for k,v in r.items() if k not in ('tag','phase','boundaries','markers')),'types')
        need([r[k] for k in ('phase','index','side','pos','tag')]==plan,'order')
        fn,n,g,w,mode=a.spec(r['tag'])
        need([r['launches'],r['grid'],r['mode'],r['warps']]==[n,g,mode,w] and
             n*g*w==8160 and r['count']==SHOTS,'work items')
        start,left,right,end=[r[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(z<start<left<right<end<116*10**9 and right-left==r['wall_ns']<1400*10**6 and
             end-start==r['with_checks_ns'] and 0<r['event_ns']<1200*10**6 and
             999*r['event_ns']<=1000*(right-left)+2000000,'brackets')
        need(r['boundaries'] is True and r['words']==4*WORDS and r['errors']==0,'comparison')
        if fn=='dynamic':
            first.validate(r['markers'],g,mode==3,r['event_ns'],r['wall_ns'])
        elif mode<2:need(r['markers'] is None,'disabled markers')
        else:need(type(r['markers']) is dict,'markers')
        z=end;launches+=n
    need(launches==900,'submissions')
    return launches
def timing(rows,p):
    data={t:[r for r in rows if r['tag']==t] for t in LABELS}
    need(all(len(v)==48 for v in data.values()),'timing sets')
    scores={}
    for t,group in data.items():
        scores[t]=dict(slow=sum(x['wall_ns']>THRESHOLD for x in group))
        for k in p['clocks']:
            total=sum(x[k] for x in group)
            scores[t][k]=dict(ns=total,TOPS=float(Fraction(p['ops']*len(group),1000*total)),
                by_round=[sum(row[k] for row in group if row['side']==h) for h in range(REPS)],
                by_input=[sum(row[k] for row in group if row['index']==i) for i in range(2,8)])
    pairs={}
    controls=[('aa','q0'),('p2','q0'),('d2','p2'),('u2','p2'),('b2','d2'),('u4','q0')]
    for w in ('2','4'):
        controls.extend([(x+w,y+w) for x,y in [('s','u'),('t','u'),('b','t'),('b','s')]])
    for x,y in controls:
        joint=list(zip(data[x],data[y],strict=True))
        need(all((r['index'],r['side'],r['pos']//N)==(q['index'],q['side'],q['pos']//N) for r,q in joint),'pairs')
        m={}
        for k in p['clocks']:
            a=scores[x][k];b=scores[y][k]
            delta=[r[k]-q[k] for r,q in joint]
            def signs(z):return sum(i<j for i,j in zip(a[z],b[z],strict=True))
            m[k]=dict(ratio=b['ns']/a['ns'],faster=sum(v<0 for v in delta),
                rounds=signs('by_round'),inputs=signs('by_input'),difference=rec.describe(delta))
        pairs[x+'_'+y]=m
    return scores,pairs

def profile(rows):
    trace=[];stats={}
    for i,r in enumerate(rows):
        name=r['tag']
        if name=='d2':
            loc=first.outcome(r['markers'],2)
            shape={k:loc[k] for k in ('extra','above','last_excess','last_maximum')} if loc else None
            if loc:shape['tail_ns']=loc['spread_ns']
            data=dict(span_ns=r['markers']['span_ns'],placement=shape)
        elif r['mode']>=2:
            data=rec.summarize(r['markers'],r['warps'],r['event_ns'],r['wall_ns'],r['mode']==3)
        else:continue
        trace.append(dict(row=i,tag=name,slow=r['wall_ns']>THRESHOLD,**data))
    for t in ('d2','t2','b2','t4','b4'):
        sel=[r for r in trace if r['tag']==t and r['row']>=OFFSET]
        need(len(sel)==48,'diagnostic count')
        valid=[r for r in sel if r['placement'] is not None]
        over=[r for r in valid if r['placement']['extra']]
        z=dict(count=len(sel),position_known=len(valid),unbalanced=len(over),
            slow_unbalanced=sum(r['slow'] for r in over),slow_known=sum(r['slow'] for r in valid),
            last_excess=sum(r['placement']['last_excess'] for r in over),
            last_maximum=sum(r['placement']['last_maximum'] for r in over),
            extra_tail_ns=rec.describe([r['placement']['tail_ns'] for r in over]))
        if t!='d2':
            total_ns=sum(r['body_ns'][-1] for r in sel if r['body_ns'])
            total_cycles=sum(r['body_cycles'][-1] for r in sel if r['body_cycles'])
            z.update(body_ns=total_ns,body_cycles=total_cycles,
                warps=sum(r['body_ns'][0] for r in sel if r['body_ns']))
            for units in ['ns','cycles']:
                ends=[]
                for edge in range(2):
                    v=[r[units][edge] for r in sel if r[units][edge]['sampled']]
                    shape=dict(negative=sum(s['negative'] for s in v))
                    for k in ('sampled','arrival','release','margin'):
                        q=[s[k] for s in v]
                        shape[k]=dict(n=sum(s[0] for s in q),total=sum(s[-1] for s in q),
                            maximum=max((s[-2] for s in q),default=None),p99_per_batch=rec.describe([s[3] for s in q]))
                    ends.append(shape)
                z[units]=ends
        stats[t]=z
    return trace,stats

def review(doc):
    p,pack=controls()
    _,c,_=a.a.prior.controls()
    import review as meter,clients,power_interval
    need(set(doc)==set('program references complete device_capacity probe_capacity uploads final_inputs rows samples checkpoints rechecks seen final_check after_release end_ns client_checks paired_queries'.split()),'schema')
    need(doc['complete'] is True and doc['program']==a.identity() and doc['references']==pins(),'source')
    need(doc['uploads']==doc['final_inputs']==[v[:2] for v in c['packed']],'inputs')
    capacity(doc,pack['images'])
    rows=doc['rows'];count=validate_rows(rows,p)
    coverage=meter.meter(doc,rows,first=OFFSET,required=('measure',))
    pairs=clients.sequence(doc)
    dual=paired75.verify(doc)
    need(all(z['W']>0 for z in doc['samples']) and all(z['W']>0 for j in doc['rechecks'] for z in j[3:]),'power')
    start,end=rows[OFFSET]['include_start'],rows[-1]['checked_ns']
    e=power_interval.compare(doc['samples'],start,end)
    m=doc['samples'][12:-1]
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(m,m[1:]))
    scores,contrasts=timing(rows[OFFSET:],p)
    eligible=e['consistent'] is True and e['enough_coverage'] and gap<=p['max_gap_ns']
    trace,stats=profile(rows)
    return dict(batches=len(rows),launches=count,words=SHOTS*WORDS*len(rows),scored=len(rows)-OFFSET,
        timed_launches=sum(r['launches'] for r in rows[OFFSET:]),samples=coverage,energy=e,
        paired_censuses=pairs,dual=dual,gap_ns=gap,scores=scores,contrasts=contrasts,profiles=stats,
        timing_eligible=eligible,whole_TOPS=LOGICAL*4*(len(rows)-OFFSET)/(1000*(end-start)),duration=None),trace
def check(raw):
    need(len(raw)<40*2**20,'file bounds')
    b=gzip.decompress(raw);doc=json.loads(b)
    need(b==encoded(doc) and len(b)<75*2**20,'canonical')
    analysis,trace=review(doc)
    analysis['source']=digest(raw)
    analysis['trace']=digest(encoded(trace))
    return analysis,trace
if __name__=='__main__':
    if not sys.argv[1:]:
        print(pins(),a.identity())
        controls()
    else:
        need(len(sys.argv)==2,'one file')
        summary,rows=check(Path(sys.argv[1]).read_bytes())
        print(encoded(summary).decode())
