"""Replay a full R107 input series with joined compute times and ordered output receipts."""
from pathlib import Path
import sys,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base145 import enc,sha,f,nat,old,a,r,audit,p,need,profile
import clock145 as clock
def check(doc,records,decision,series,previous=None,*,example=False):
    mode=doc['mode'];host=mode=='rehearsal';long=mode=='duration'
    need(mode in f.PERIODS and not (host and example),'scope')
    kind='host' if host else 'synthetic_timing' if example else 'device'
    keys='mode kind tag series negative complete pilot segment selection launches blocks packets identity'.split()
    if not host:keys+=' samples seen final_check after_release end_ns rechecks client_checks checkpoints paired_queries'.split()
    need(set(doc)==set(keys) and doc['complete'] is True and doc['tag']=='late' and doc['kind']==kind
        and type(doc['negative']) is int and doc['negative']==26 and doc['series']==series,'run type')
    need(enc(doc['selection'])==enc(decision) and (decision is None)==host,'decision')
    if long:
        need(previous is not None and previous['mode']=='pilot' and previous['qualified'] is True and
            previous['kind']==kind and previous['series']==series and previous['selection']==sha(enc(decision)) and
            previous['source']==doc['pilot'],'matched pilot')
    else:need(previous is None and doc['pilot'] is None,'prerequisite')
    s=doc['segment'];rows=s['rows'];n=len(rows)
    need(set(s)==set('start_ns boot_ns drain_ns close_ns end_ns units words errors guards record_hash rows page_hashes decisions'.split()),'segment fields')
    need(s['guards'] is True and all(nat(s[k]) for k in ('units','words','errors')) and s['errors']==0
        and s['units']==n and s['words']==n*f.W,'checked words')
    need(nat(doc['launches']) and doc['launches']==(0 if host else n),'launch accounting')
    if host:need(doc['identity'] is None and doc['packets']==[] and enc(doc['blocks'])==b'0','host labels')
    else:
        need(set(decision)=={'profile','evidence'} and len(decision['evidence'])==64
             and bytes.fromhex(decision['evidence']).hex()==decision['evidence'],'records')
        chosen=decision['profile']['candidate']
        need(enc(decision['profile'])==enc(profile(chosen,doc['blocks'])),'selected placement')
    times=[s[k+'_ns'] for k in ('start','boot','drain','close','end')]
    a.boundaries(s,mode)
    clock.ordered(rows,times,host)
    groups=records[:n//f.N]
    need(len(groups)==n//f.N and all(len(x)==f.N*104 for x in groups) and [sha(x) for x in groups]==s['page_hashes']
        and sha(b''.join(groups))==s['record_hash'],'receipt bytes')
    elapsed=times[-1]-times[0]
    report=dict(kind=kind,mode=mode,series=series,selection=sha(enc(decision)),shots=n,words=n*f.W,ns=elapsed,
        launches=doc['launches'],blocks=doc['blocks'],record=s['record_hash'],pilot=doc['pilot'],ready=False,
        qualified=None,duration_pass=None,all_1800s=None)
    if host:return report
    board=audit.counts.audit(doc['identity'],doc)
    monitor=old.guard(doc,s)
    joint=clock.fit(rows,s['decisions'][-1],doc['packets'],chosen)
    power=monitor['energy']
    ready=power['consistent'] is True and power['enough_coverage'] is True and monitor['max_gap_ns']<=f.NS
    report.update(identity=board,ready=ready,monitor=monitor,joint=joint,wall_TOPS=old.rate(n,elapsed),
        required=old.floor_req(elapsed),ops=str(n*f.OPS),stages=[old.stats([row[k] for row in rows]) for k in range(8,14)])
    if long:
        signed=[row[7]-times[0] for row in rows]
        table=[a.windows(signed,elapsed,k*f.NS) for k in a.SECONDS_LIST]
        report.update(duration_pass=ready and n>=old.floor_req(elapsed),windows=table,
             all_1800s=ready and table[-1]['smallest']>=table[-1]['required'])
    else:report['qualified']=ready and n*f.OPS*10>23117824*elapsed
    return report
def evaluate(blob,plans,raw,decision,series,previous=None):
    plain=gzip.decompress(blob)
    doc=json.loads(plain)
    need(enc(doc)==plain,'canonical record')
    _,_,rec=f.assemble(plans,raw,doc['mode'])
    out=check(doc,rec,decision,series,previous)
    return dict(out,source=sha(blob))
