"""Recompute checkpoint placement and the energy interval from anonymous relative records."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base140 import SAMPLE,RETRY,CORE,CUT,FIRST,LENGTH,phases,need,enc,review,energy,ref,ms137
N=10**9
def num(x,lo=0,hi=120*N):
    return type(x) is int and lo<=x<hi
def shape(d,fields):
    need(set(d)==set(fields),'telemetry fields')
    need(d['limit']==d['enforced']==400,'power limit')
    return [energy.milli(d[h]) if h=='W' else int(d[h]) if h in ('limit','enforced') else d[h] for h in fields]
def restore(v,keys):
    need(type(v) is list and len(v)==len(keys),'reading shape')
    z=dict(zip(keys,v,strict=True))
    need(num(z['W'],1,2000000) and num(z['limit'],400,401) and num(z['enforced'],400,401),'power fields')
    z['W']=z['W']/1000
    return z
def project(k,doc):
    need(doc['final_check'] is doc['seen'] is doc['after_release'] is True and doc['complete'] is True,'incomplete')
    need([r['phase'] for r in doc['rows']]==phases(k),'checkpoint phases')
    return dict(stage=k,end=doc['end_ns'],rows=[[r[t] for t in CORE] for r in doc['rows']],
                checkpoints=doc['checkpoints'],polls=[shape(r,SAMPLE) for r in doc['samples']],
                retries=[[i,n,v,shape(a,RETRY),shape(b,RETRY)] for i,n,v,a,b in doc['rechecks']])
def rows_of(k,raw):
    need(type(raw) is list and len(raw)==LENGTH[k],'rows')
    labels=phases(k)
    out=[];last=11900000000
    for label,x in zip(labels,raw,strict=True):
        need(type(x) is list and len(x)==len(CORE) and all(num(n) for n in x),'time fields')
        a,b,h,e,t=x
        need(last<a<b<h<e and a<111*N and (k=='trial' or e<116*N) and h-b<1400000000 and
             0<t<1200000000 and ms137.possible(t),'event geometry')
        out.append(dict(zip(CORE,x,strict=True),phase=label,wall_ns=h-b))
        last=e
    return out
def summarize(data,setup=None):
    need(type(data) is dict and set(data)=={'stage','end','polls','checkpoints','rows','retries'},'observation')
    k=data['stage']
    need(type(k) in (int,str) and k in LENGTH and type(data['polls']) is list and
         15<=len(data['polls'])<=15+2*LENGTH[k] and num(data['end'],11900000001),'scope')
    rows=rows_of(k,data['rows'])
    ss=[restore(x,SAMPLE) for x in data['polls']]
    need(type(data['retries']) is list and len(data['retries'])<=len(ss),'retry count')
    retry=[[j,n,v,restore(a,RETRY),restore(b,RETRY)] for j,n,v,a,b in data['retries']]
    cp=data['checkpoints']
    need(type(cp) is list and all(type(x) is list and len(x)==2 and num(x[0],1)
        and num(x[1],-1,len(ss)) for x in cp),'checkpoints')
    record=dict(samples=ss,rechecks=retry,checkpoints=cp,end_ns=data['end'],seen=True,final_check=True,after_release=True)
    need((k==137)==(setup is not None),'setup type')
    if k==137:
        need(all(num(setup[t]) for t in ('start','upload','sync','end')) and
             ss[11]['sample_ns']<setup['start']<setup['upload']<setup['sync']<=setup['end']<ss[12]['start_ns'],
             'graph creation and upload clocks')
    required=tuple(dict.fromkeys(r['phase'] for r in rows[FIRST[k]:]))
    meta=review.meter(record,rows,first=FIRST[k],required=required)
    active=ss[12:-1]
    gap=max(b['e1_ns']-a['e0_ns'] for a,b in zip(active,active[1:]))
    maximum=max(r['wall_ns'] for r in rows)
    need(gap>=maximum,'a kernel cannot contain a sampling call')
    over=sum(ref.verified.ev.violation(r['wall_ns'],r['event_ns']) for r in rows)
    elec=energy.compare(ss,rows[CUT[k]]['include_start'],rows[-1]['checked_ns'])
    verdict=gap<=N and over==0 and elec['consistent'] is True and elec['enough_coverage'] is True
    return dict(polls=len(ss),active=meta['active'],event_excess=over,gap_ns=gap,maximum_ns=maximum,
                electrical=elec,usable=verdict)
def export(k,doc):
    raw=project(k,doc)
    return dict(observation=raw,summary=summarize(raw,doc.get('setup')))
