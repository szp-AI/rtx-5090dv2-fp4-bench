"""Full relative-time and score replay. Private device binding is a separate local check."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base144 import p,sub,score,t,u,enc,need,sha,sources,design,PLAN,NAMES,expected_counts
FIELDS=set(('complete version plan source witness rows draws identity device_capacity transfers decision '
            'samples rechecks seen paired_queries final_check after_release checkpoints client_checks end_ns').split())
CLOCKS='include_start begin_ns submit_ns submitted_ns end_ns checked_ns'.split()
ROW=set(CLOCKS+list(p.MS))
ROW.update('phase index tag bundle jobs slot guards rounds spans words errors boundaries'.split())
def number(v,lo=0,hi=120000000000):return type(v) is int and lo<=v<hi
def sequences(d):
    records=d['rows']
    need(type(records) is list and len(records)==p.COUNT,'packet count')
    data=score.score_rows(records)
    chosen,_=score.shortlist(data[:p.NOM])
    need(d['decision']==chosen and type(d['draws']) is list and len(d['draws'])==288,'nomination')
    bits=[];last=11900000000;bounds=[]
    for pos,r in enumerate(records):
        need(type(r) is dict and set(r)==ROW,'record shape')
        need(all(number(r[k],1) for k in CLOCKS),'relative clocks')
        x,b,s,e,h,y=(r[k] for k in CLOCKS)
        need(last<x<b<s<e<h<y and b<111000000000 and y<116000000000 and
             h-b==r['wall_ns'] and h-s==r['inside_ns'],'clock bracket')
        if pos>=p.VOTE:
            v=d['draws'][pos-p.VOTE]
            need(type(v) is list and len(v)==3 and all(number(t) for t in v)
                 and last<v[0]<=v[1]<x and v[2] in (0,1),'fresh bit timing')
            bits.append(v[2])
        last=y
        row=design(pos,r['phase'],r['index'],r['tag'])
        need(enc({k:r[k] for k in row})==enc(row),'input or kernel binding')
        need(number(r['words']) and r['words']==4*p.WORDS and r['boundaries'] is True and
             number(r['errors']) and r['errors']==0,'four complete outputs')
        bounds.append(sub.consistency(r['tag'],r['event_ns'],r['spans']))
    return data,bits,bounds
def health(d):
    rows=d['rows'];samples=d['samples']
    need(all(s['W']>0 for s in samples) and all(q['W']>0 for e in d['rechecks'] for q in e[3:]),'positive readings')
    m=u.review.meter(d,rows,first=30,required=('qualify','fixed','draw'))
    active=samples[12:-1]
    gap=max(y['e1_ns']-x['e0_ns'] for x,y in zip(active,active[1:]))
    need(gap>=max(r['wall_ns'] for r in rows),'poll gap')
    excess=sum(u.ref.verified.ev.violation(r['wall_ns'],r['event_ns']) for r in rows)
    energy=u.energy.compare(samples,rows[30]['include_start'],rows[-1]['checked_ns'])
    queries=t.paired78.verify(d)
    need(t.clients.sequence(d)==queries['polls'],'process observations')
    board=t.b.paired.audit(d['identity'],d)
    valid=gap<=1000000000 and not excess and energy['consistent'] is True and energy['enough_coverage'] is True
    return dict(valid=valid,gap_ns=gap,event_excess=excess,energy=energy,polls=queries,board=board,monitor=m)
def review(d,witness):
    need(type(d) is dict and set(d)==FIELDS and d['complete'] is True and type(d['version']) is int and
         d['version']==144 and d['plan']==PLAN and d['source']==sources(),'acquisition source')
    need(witness is not None and enc(witness)==enc(d['witness']) and enc(expected_counts())==enc(d['transfers']),
         'parent review and transfer accounting')
    rows=witness['links']
    need(3<=len(rows)<=5 and [a[0] for a in rows]==[97,96,83,'matched','drawn'][:len(rows)] and
         all(len(a)==3 for a in rows),'original order')
    caps=d['device_capacity']
    need(enc(caps)==enc(witness['capacity']) and set(caps)==set(NAMES),'verified residency')
    for k,n in caps.items():
        g=p.plan()['arms'][k]
        need(number(n,1,33) and n*g['nt']<=1536 and n*g['min_registers']<=65536 and n*170>=g['grid'],'capacity')
    data,bits,overlap=sequences(d)
    monitor=health(d)
    report=score.evaluate(data,bits,monitor['valid'])
    fixed=[j for j,x in enumerate(data) if x[0]=='fixed' and x[2].startswith('P/')]
    need(len(fixed)==48,'fixed pairs')
    wall=sum(data[j][3] for j in fixed)
    included=sum(d['rows'][j]['checked_ns']-d['rows'][j]['include_start'] for j in fixed)
    return dict(version=144,score=report,health=monitor,
        fixed_dual=dict(batches=len(fixed),wall_ns=wall,checked_ns=included,
        envelope_bounds_ns=[sum(overlap[j][col] for j in fixed) for col in (0,1)]),
        words=d['transfers']['words'],duration_result=None)
