"""Two Windows query handles. Both observe the same provider and may fail together."""
import math
from time import perf_counter_ns as tick,sleep
from scheme75 import need
MISS='read 0xc0000bba rows 0'
MIN_RETRY=90_000_000
CAP=250_000_000
class Combined:
    """Retain the maximum valid reading and any invalid status separately for each key."""
    def __init__(self,a,b):
        self.names=set(a)|set(b)
        self.good={};self.bad={}
        for table in (a,b):
            valid=0
            for key,(status,v) in table.items():
                compute='cuda' in key or 'compute' in key
                if status in (0,1):
                    need(math.isfinite(v) and v>=0,'usage value')
                    self.good[key]=(0,max(self.good.get(key,(0,0))[1],v))
                    valid+=1
                else:
                    need(status==0xc0000bba and not compute,'engine status')
                    self.bad[key]=(status,v)
            need(not table or valid>0,'empty channel')
        total=sum(v for s,v in self.good.values())
        compute=sum(v for name,(s,v) in self.good.items() if 'cuda' in name or 'compute' in name)
        need(self.good and total<35 and compute<.5,'external load')
    def __len__(self):
        return len(self.good)+len(self.bad)
    def __iter__(self):
        return iter(self.names)
    def items(self):
        yield from self.good.items()
        yield from self.bad.items()

def read(fn):
    try:
        result=fn()
    except RuntimeError as e:
        if str(e)!=MISS:raise
        return {}
    need(type(result) is dict and result,'empty success')
    return result
def rule(row,previous):
    need(type(row) is list and len(row)==10 and
         all(type(i) is int and 0<=i<2**53 for i in row),'query fields')
    i,mask,a,b,c,d,x,y,n,bad=row
    need(mask==(int(x>0)+2*int(y>0)) and mask in (1,2,3),'query counts')
    need((previous==3 or mask==3) and (previous is None or previous&mask),'query continuity')
    need(0<=bad<=n and max(x,y)<=n<=x+y and a<=b<=c<=d and d-a<CAP,'query order')
    need(x or c-b>=MIN_RETRY,'short retry')
    return mask
class Readers:
    def __init__(self,eng,doc):
        self.eng=eng;self.doc=doc
        doc['paired_queries']=[]
        self.origin=None;self.prev=None
    def reader(self,stack):
        primary=self.eng.reader(stack)
        backup=self.eng.reader(stack)
        need(primary is not backup,'separate queries')
        def poll():
            start=tick()-self.origin
            a=read(primary)
            end=tick()-self.origin
            if not a:sleep(.091)
            begin=tick()-self.origin
            b=read(backup)
            finish=tick()-self.origin
            values=Combined(a,b)
            row=[len(self.doc['samples']),int(bool(a))+2*int(bool(b)),start,end,begin,finish,
                len(a),len(b),len(values.names),len(values.bad)]
            self.prev=rule(row,self.prev)
            self.doc['paired_queries'].append(row)
            return values
        return poll

def verify(doc):
    rows=doc['paired_queries'];m=doc['samples']
    need(len(rows)==len(m)+len(doc['rechecks']),'query count')
    idx={r[0]:r for r in doc['rechecks']}
    previous=None;cursor=0
    for i,s in enumerate(m):
        if s['retry_bad']:
            j,delay,n,a,b=idx[i]
            spans=[(a['census1_ns'],a['power0_ns'],n),(a['power1_ns']+88_000_000,b['census0_ns'],0)]
        else:spans=[(s['start_ns'],s['e0_ns'],0)]
        for lo,hi,n in spans:
            row=rows[cursor];cursor+=1
            previous=rule(row,previous)
            need(row[0]==i and row[9]==n and lo<=row[2]<=row[5]<=hi,'query position')
    return dict(polls=cursor,first_only=sum(q[1]==1 for q in rows),second_only=sum(q[1]==2 for q in rows),
        longest_ns=max(q[5]-q[2] for q in rows),smallest_union=min(q[8] for q in rows))
