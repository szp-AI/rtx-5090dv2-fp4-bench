"""De-correlate a single transient PDH failure inside the existing time budget.

After a zero-row INVALID_DATA on the first query, pause submissions, hold the
already-primed second query uncollected for 90 ms, then sample it once. The
paired reader still rejects two failures or a total latency of 250 ms. Never
accept a pair with no reader valid both here and on the preceding call.
"""
from time import perf_counter_ns as clock,sleep
from pathlib import Path
from stream_protocol import need,number,sha
import pdh_pair
WAIT=90_000_000
SCHEMA='continuous-second-reader/1'
def identity():return sha(Path(__file__).read_bytes())
class Stagger:
    def __init__(self,eng,d):
        self.eng=eng;self.pos=0;self.previous=3;self.mask=0;self.probe=0
        self.trail=d['pdh_spacing']=dict(schema=SCHEMA,source=identity(),delays=[])
    def reader(self,stack):
        index=self.pos
        need(index in (0,1),'reader count')
        self.pos+=1
        fn=self.eng.reader(stack)
        def read():
            need(self.probe%2==index,'alternating queries')
            step=self.probe//2
            self.probe+=1
            if index==0:self.mask=0
            elif not self.mask:
                need(self.previous&2,'backup unavailable on prior observation')
                t=clock();sleep(WAIT/10**9)
                delay=clock()-t
                need(WAIT<=delay<250_000_000,'standby delay')
                self.trail['delays'].append([step,delay])
            try:values=fn()
            except RuntimeError as err:
                if str(err)!=pdh_pair.MISSING:raise
                if index==1:
                    need(self.mask&self.previous,'no continuous reader')
                    self.previous=self.mask
                raise
            self.mask|=1<<index
            if index==1:
                need(self.mask&self.previous,'no continuous reader')
                self.previous=self.mask
            return values
        return read
def monitor(observer,stack,d,quiet,eng):
    return pdh_pair.monitor(observer,stack,d,quiet,Stagger(eng,d))
def audit(d):
    report=pdh_pair.audit(d)
    rec=d['pdh_spacing']
    need(set(rec)=={'schema','source','delays'} and rec['schema']==SCHEMA and rec['source']==identity(),'spacing')
    delays=rec['delays'];count=0;previous=3;total=0
    for j,(_,a,b,_,dt) in enumerate(d['pdh_pair']['reads']):
        mask=int(a>0)+2*int(b>0)
        need(mask&previous,'reader discontinuity')
        if not a:
            need(count<len(delays),'no delay evidence')
            k,v=delays[count]
            need(number(k) and number(v) and k==j and WAIT<=v<dt,'delay placement')
            count+=1;total+=v
        previous=mask
    need(count==report['primary_invalid']==len(delays),'unpaired hold')
    return dict(held=count,delay_ns=total,discontinuous=0)

