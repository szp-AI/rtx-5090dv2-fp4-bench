"""Check all cases including slow and ambiguous ones. CPU-only replay."""
from pathlib import Path
from fractions import Fraction
from collections import Counter
from statistics import median
import sys,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shapes69 as a,marks69 as b,flow67
from shapes69 import HOME,OFFSET,SIZE,LABELS,N,need,digest,encoded,THRESHOLD,LOGICAL,WORDS,SHOTS
PINS={'plan69.json':'f5c47bc156db7aea008813d01f52f975c58fe814e76565b6c2c58eb146c12769','images69.json':'b330431b08e5b1744002b9e72f1d4c40904d414de9567d1f4c5cae06ccb16828'}
def program():
    return {k:digest((HOME/k).read_bytes()) for k in
        ('shapes69.py','image69.py','run69.py','marks69.py','review69.py')}
def controls():
    p=a.protocol()
    refs={k:json.loads(a.base.pin(HOME/k,h)) for k,h in PINS.items()}
    need(encoded(p)==encoded(refs['plan69.json']),'plan')
    _,c,images=a.prior.controls()
    pack=refs['images69.json'];proof=pack['machine'];meta=pack['images']
    need(pack['device_run'] is False and set(meta)==set(images)|{'dynamic'} and
         all(meta[k]==v for k,v in images.items()),'controls')
    dyn=meta['dynamic']
    need(0<dyn['reg']==proof['record']['registers']<=168 and dyn['nt']==128 and
        dyn['source']==p['image_source'] and proof['stores']>=66 and
        proof['backedge']['mma']==256 and flow67.verify(proof['record'])==proof['verified'],'loop')
    return p,pack
def capacity(d,images):
    a.prior.caps(d['device_capacity'],images)
    by=d['dynamic_capacity']
    need(set(by)==set(map(str,SIZE)) and by['4']==d['device_capacity']['dynamic'],'probe')
    for w in SIZE:
        n=by[str(w)]
        need(type(n) is int and n>0 and n*32*w<=1536 and n*32*w*images['dynamic']['reg']<=65536,'occupancy')
def validate_rows(rows,p):
    need(type(rows) is list and len(rows)==456,'rows')
    z=0;launches=0
    for r,plan in zip(rows,p['schedule'],strict=True):
        need(set(r)==set('phase index side pos tag count launches grid trips warps markers include_start begin_ns end_ns checked_ns event_ns wall_ns with_checks_ns words errors boundaries'.split()),'row schema')
        need(all(type(v) is int and -1<=v<2**53 for k,v in r.items() if k not in ('tag','phase','boundaries','markers')),'types')
        need([r[k] for k in ('phase','index','side','pos','tag')]==plan,'order')
        fn,n,g,t,w,marked=a.spec(r['tag'])
        need([r['launches'],r['grid'],r['trips'],r['warps']]==[n,g,t,w] and
             n*g*t*w==8160 and r['count']==SHOTS,'work items')
        start,left,right,end=[r[k] for k in ('include_start','begin_ns','end_ns','checked_ns')]
        need(z<start<left<right<end<100*10**9 and right-left==r['wall_ns']<1400*10**6 and
             end-start==r['with_checks_ns'] and 0<r['event_ns']<1200*10**6 and
             999*r['event_ns']<=1000*(right-left)+2000000,'brackets')
        need(r['boundaries'] is True and r['words']==4*WORDS and r['errors']==0,'comparison')
        b.validate(r['markers'],g,marked,r['event_ns'],r['wall_ns'])
        z=end;launches+=n
    need(launches==684,'submissions')
    return launches
def stats(xs):
    if not xs:return None
    return [len(xs),min(xs),int(2*median(xs)),max(xs),sum(xs)]
def speed(rows,p):
    scores={};approved=[]
    for tag in LABELS:
        metrics={}
        eligible=tag in p['nominate']
        for name in a.base.METRICS:
            phases=[]
            for phase in (-1,0,1,2):
                kept=[r for r in rows if phase==-1 or r['side']==phase]
                def costs(t):
                    return [sum(r[name] for r in kept if r['tag']==t and r['index']==i) for i in range(2,8)]
                ns=costs(tag);tot=sum(ns)
                rate=Fraction(len(kept)//N*LOGICAL*SHOTS,1000*tot)
                relative={}
                for against in p['compare']:
                    cs=costs(against);ratio=Fraction(sum(cs),tot)
                    drop=[Fraction(sum(cs)-i,tot-j) for i,j in zip(cs,ns,strict=True)]
                    victories=sum(x>y for x,y in zip(cs,ns,strict=True))
                    ok=(ratio>1 and (ratio>Fraction(p['minimum_ratio']) or rate>Fraction(p['minimum_TOPS']))
                        and min(drop)>1 and victories>=5)
                    relative[against]=dict(ratio=float(ratio),faster_inputs=victories,
                        leave_min=float(min(drop)),pass_gate=ok)
                    if name!='with_checks_ns':eligible&=ok
                phases.append(dict(TOPS=float(rate),ns=tot,versus=relative))
            metrics[name]=phases
        scores[tag]=metrics
        if eligible:approved.append(tag)
    return scores,approved
def profile(doc):
    rows=doc['rows'];items=[]
    cp=doc['checkpoints'];m=doc['samples']
    def sample(j):
        indices=[i for _,i in cp[13+2*j:15+2*j] if i>=0]
        return int(bool(indices))+int(any(m[i]['flags']&4 for i in indices))
    for j,r in enumerate(rows):
        if j<OFFSET:continue
        lookup=OFFSET+((j-OFFSET)//N)*N
        match={v['tag']:v for v in rows[lookup:lookup+N]}
        pair=match['single']
        need(pair['index']==r['index'] and pair['side']==r['side'],'pair')
        state=b.outcome(r['markers'],r['warps']) if r['markers'] else None
        pre,post=[int(v>=0) for _,v in cp[13+2*j:15+2*j]]
        items.append(dict(r,delta=r['wall_ns']-pair['wall_ns'],diff=r['event_ns']-pair['event_ns'],
            pre=pre,post=post,pow=sample(j)==2,prev=sample(j-1),state=state,
            gap=r['begin_ns']-rows[j-1]['end_ns']))
    def part(rr):
        return dict(n=len(rr),wall=stats([r['wall_ns'] for r in rr]),event=stats([r['event_ns'] for r in rr]),
            paired=stats([r['delta'] for r in rr]),paired_event=stats([r['diff'] for r in rr]),
            gap=stats([r['gap'] for r in rr]),long=sum(r['wall_ns']>THRESHOLD for r in rr),
            long_event=sum(r['event_ns']>THRESHOLD for r in rr),
            disagree=sum((r['event_ns']>THRESHOLD)!=(r['wall_ns']>THRESHOLD) for r in rr),
            pre=sum(r['pre'] for r in rr),post=sum(r['post'] for r in rr),cap_batches=sum(r['pow'] for r in rr))
    panels={}
    for k in LABELS:
        rr=[r for r in items if r['tag']==k]
        panels[k]=dict(total=part(rr),by_preceding_poll=[part([r for r in rr if r['prev']==p]) for p in range(3)])
        if k.startswith('d'):
            valid=[r for r in rr if r['state'] is not None]
            groups={}
            for extra in sorted(set(r['state']['extra'] for r in valid)):
                group=[r for r in valid if r['state']['extra']==extra]
                states=[r['state'] for r in group]
                groups[str(extra)]=dict(part(group),
                    excess_units=stats([s['above'] for s in states]),
                    last_excess=sum(s['last_excess'] for s in states),
                    last_maximum=sum(s['last_maximum'] for s in states),
                    spread=stats([s['spread_ns'] for s in states]),
                    margin=stats([s['order_margin_ns'] for s in states if s['order_margin_ns'] is not None]),
                    interval=stats([r['markers']['span_ns'] for r in group]))
            panels[k].update(inconclusive=len(rr)-len(valid),by_excess=groups)
    return panels
def review(doc):
    p,pack=controls()
    _,c,_=a.prior.controls()
    import review as meter,clients,power_interval
    need(set(doc)==set('program references complete device_capacity dynamic_capacity uploads final_inputs rows samples checkpoints rechecks seen final_check after_release end_ns client_checks'.split()),'file schema')
    need(doc['complete'] is True and doc['program']==program() and doc['references']==PINS,'source')
    need(doc['uploads']==doc['final_inputs']==[v[:2] for v in c['packed']],'input memory')
    capacity(doc,pack['images'])
    rows=doc['rows'];launches=validate_rows(rows,p)
    coverage=meter.meter(doc,rows,first=OFFSET,required=('measure',))
    pairs=clients.sequence(doc)
    need(all(z['W']>0 for j in doc['rechecks'] for z in j[3:]),'power recheck')
    start,end=rows[OFFSET]['include_start'],rows[-1]['checked_ns']
    electrical=power_interval.compare(doc['samples'],start,end)
    scores,candidates=speed(rows[OFFSET:],p)
    ok=electrical['consistent'] is True and electrical['enough_coverage']
    return dict(batches=len(rows),launches=launches,words=SHOTS*WORDS*len(rows),timed_batches=len(rows)-OFFSET,
        timed_launches=sum(r['launches'] for r in rows[OFFSET:]),samples=coverage,power=electrical,
        paired_censuses=pairs,scores=scores,panels=profile(doc),nominated=candidates if ok else [],
        whole_segment_TOPS=LOGICAL*4*432/(1000*(end-start)),timing_eligible=ok,duration_verdict=None)
def main():
    if not sys.argv[1:]:
        p,m=controls()
        print('OFFLINE',len(p['schedule']),m['machine']['verified'])
        return
    need(len(sys.argv)==2,'one file')
    blob=Path(sys.argv[1]).read_bytes();raw=gzip.decompress(blob)
    doc=json.loads(raw)
    need(encoded(doc)==raw,'encoding')
    result=review(doc);result['capture']=digest(blob)
    print(encoded(result).decode('ascii'))
if __name__=='__main__':main()
