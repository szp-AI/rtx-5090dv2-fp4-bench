"""Two separately initialized, continuously sampled Windows counter queries.
No empty/missing query is converted into zero load. A single invalid array is
usable only with a valid, already-running second query on the same guard call.
The first counter and its peer see the same GPU. They are redundant readers,
not independent physical sensors.
"""
from pathlib import Path
from time import perf_counter_ns as clock
import math
from stream_protocol import need,number,sha
import client_watch
SCHEMA='paired-pdh/1'
MISSING='read 0xc0000bba rows 0'
def identity():return sha(Path(__file__).read_bytes())
def combine(values):
    table={};observed={}
    for result in values:
        if result is None:continue
        need(type(result) is dict and result,'empty counter array')
        for key,(status,v) in result.items():
            if status in (0,1):
                need(math.isfinite(v) and v>=0,'invalid usage value')
                observed[key]=max(observed.get(key,0.),v)
            else:
                need(status==0xc0000bba and 'cuda' not in key and 'compute' not in key,'unreadable engine')
            if key not in table:table[key]=(status,v)
            else:
                before,old=table[key]
                if status not in (0,1):table[key]=(status,v)
                elif before not in (0,1):
                    # The original noncompute first-appearance recheck takes precedence.
                    continue
                else:table[key]=(0,max(old,v))
    need(table,'both GPU counter arrays invalid')
    need(sum(observed.values())<35 and sum(v for k,v in observed.items() if 'compute' in k or 'cuda' in k)<.5,'external engine load')
    return table
class Pair:
    def __init__(self,eng,doc):
        self.eng=eng
        self.doc=doc
        self.rec=doc['pdh_pair']=dict(schema=SCHEMA,source=identity(),reads=[])
    def reader(self,stack):
        counters=[self.eng.reader(stack),self.eng.reader(stack)]
        need(counters[0] is not counters[1],'distinct counters')
        def poll():
            start=clock()
            rows=[]
            for counter in counters:
                try:
                    active=counter()
                    need(type(active) is dict and active,'empty result')
                except RuntimeError as exc:
                    if str(exc)!=MISSING:raise
                    active=None
                rows.append(active)
            table=combine(rows)
            elapsed=clock()-start
            need(0<elapsed<250_000_000,'counter pair latency')
            a,b=[len(t) if t is not None else 0 for t in rows]
            self.rec['reads'].append([len(self.doc['samples']),a,b,len(table),elapsed])
            return table
        return poll
def monitor(parent,stack,doc,q,eng):
    return client_watch.monitor(parent,stack,doc,q,Pair(eng,doc))
def audit(doc):
    raw=doc['pdh_pair']
    need(set(raw)=={'schema','source','reads'} and raw['schema']==SCHEMA and raw['source']==identity(),'counter pair')
    rows=raw['reads']
    samples=doc['samples']
    j=0;missing=[0,0];max_delay=0
    for i,v in enumerate(samples):
        total=0
        for _ in range(1+int(v['retry_bad']>0)):
            need(j<len(rows),'missing reader')
            rec=rows[j];j+=1
            need(len(rec)==5 and all(number(x) for x in rec),'integer reader')
            k,a,b,n,elapsed=rec
            need(i==k and max(a,b)<=n<=a+b and 0<n<10**6 and 0<elapsed<250_000_000,'counter observation')
            missing[0]+=int(a==0);missing[1]+=int(b==0)
            total+=elapsed
            max_delay=max(max_delay,elapsed)
        need(total<=v['sample_ns']-v['start_ns'],'query outside guard')
    need(j==len(rows)>0,'orphan counter')
    return dict(probes=j,primary_invalid=missing[0],backup_invalid=missing[1],both_missing=0,max_query_ns=max_delay)

