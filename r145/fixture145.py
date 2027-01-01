"""Artificial schedules and placeholder receipts for offline tests only."""
from pathlib import Path
from copy import deepcopy
from struct import unpack,pack
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base145 import p,old,a,enc,sha,profile,b,need
import test107,clock145 as clock,audit145 as audit
KEY=sha(b'synthetic-clock-examples-only')
def ns(x):
    return round(unpack('<f',pack('<f',x/1000000))[0]*1000000)
def prepare(n,slow=False,name='a60',link=None,energy=True,overlap=True):
    caps={name:1,p.BASE:3}
    primary=dict(profile=profile(name,caps),evidence=KEY)
    sample=dict(selected=dict(blocks=caps,executable=dict(args=[[32768]])))
    doc,fake=test107.make(n,sample,slow,link)
    doc.update(selection=deepcopy(primary),series=KEY,packets=[])
    rows=doc['segment']['rows']
    period=rows[1][0]-rows[0][0]
    start=2500000;end=period*4+2150000
    parts=[]
    for j in range(4):
        shift=period*j
        k=3000000
        z=period+([5000000 if overlap else 2500000,-1000000,2000000,2000000][j])
        ua,ub=1900000,2400000
        r=max(z,period+2500000)+100000;x=r+600000
        dt=[ub-ua,k-ub,z-k,r-z,x-r,x-ua]
        span=[k+shift-start,z+shift-start,z-k,end-z-shift]
        parts.append(([ns(v) for v in dt],[ns(v) for v in span]))
    for i,row in enumerate(rows):
        row[8:]=parts[i%4][0][:]
        if not i%4:doc['packets'].append([ns(end-start),[s[:] for _,s in parts]])
    if not energy:
        for e in doc['samples'][12:]:e['W']=130
    doc['identity']=b.BOARD.evidence(doc,[[2]*6 for _ in doc['paired_queries']],len(doc['samples'])+5,2)
    return doc,fake,primary
def read(doc,fake,decision,prior=None):
    report=audit.check(doc,fake,decision,KEY,prior,example=True)
    need(report['kind']=='synthetic_timing','simulation tag')
    report['source']=sha(enc(doc))
    return report
def cases(long=True):
    for i,key in enumerate(p.HIGH):
        doc,fake,q=prepare(2048,slow=i==1,name=key,energy=i!=2,overlap=i!=1)
        report=read(doc,fake,q)
        need(report['ready']==(i!=2) and report['qualified']==(i==0),'pilot eligibility')
        need((report['joint']['envelope_bounds_ns'][0]>0)==(i!=1),'envelope')
        if not i:pilot=report
        yield doc,fake,q,report
    if long:
        for n in (86080,86096):
            doc,fake,q=prepare(n,link=pilot['source'])
            report=read(doc,fake,q,pilot)
            yield doc,fake,q,report
