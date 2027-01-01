"""Supplementary identity and overlap checks for the two existing finite screens.
No idle decision is made here. All original raw rows still pass to the original
all-adapter checks, including rows not used as witnesses.
"""
from pathlib import Path
import sys,os,gzip,json
HERE=Path(__file__).resolve().parent
ROOT=HERE if (HERE/'engine_scope.py').is_file() else HERE.parent/'public'
sys.path[:0]=[str(HERE),str(ROOT)]
import engine_scope as es,adapter_match as am,card_scope as cs,pdh_pair
from stream_protocol import need,number,encode,sha
VERSION='target-witness-1'
STAGE=b'finite-identity-v1'
def files():
    out={}
    for path in (HERE/'bound_pair.py',HERE/'bound_screen.py',
            *(ROOT/name for name in ('card_scope.py','engine_scope.py','adapter_match.py'))):
        out[path.name]=sha(path.read_bytes())
    return out
def witness(raw,binding):
    """Ignore allowed first appearances for identity only. They remain in the raw census."""
    need(type(raw) is dict and raw,'reader result')
    cleaned={};used=set()
    for k,(state,value) in raw.items():
        pid,luid,phys,engine,label=es.instance(k)
        key=pid,luid,phys,engine
        need(key not in used and luid in binding[1] and (luid!=binding[0] or phys==0),'ambiguous instance')
        used.add(key)
        if type(state) is int and state==0xc0000bba:
            need('cuda' not in label and 'compute' not in label,'invalid compute reading')
            continue
        cleaned[k]=(state,value)
    return es.check(cleaned,binding,os.getpid())[0]
class Join:
    def __init__(self,binding):
        self.binding=binding
        self.prior=None
        self.previous=3
        self.labels={}
        self.next=0
        self.history=[]
        self.poison=False
    def step(self,x,y):
        need(not self.poison,'stopped join')
        self.poison=True
        mask=int(x is not None)+2*int(y is not None)
        need(self.previous&mask,'no surviving reader')
        groups=[witness(rows,self.binding) if rows is not None else set() for rows in (x,y)]
        common=set.intersection(*(g for g in groups if g))
        need(common and (self.prior is None or common&self.prior),'no continuing target row')
        # Preserve only continuity. A returning name gets a fresh local label after it disappears.
        names=groups[0]|groups[1]
        labels={i:self.labels[i] for i in names if i in self.labels}
        for i in sorted(names-labels.keys()):
            labels[i]=self.next
            self.next+=1
        self.labels=labels
        self.history.append([sorted(labels[k] for k in g) for g in groups])
        self.prior=common
        self.previous=mask
        self.poison=False
class Channel:
    def __init__(self,eng,join):
        self.eng=eng
        self.join=join
        self.opened=0
        self.calls=0
        self.left=None
        self.failed=False
    def reader(self,stack):
        i=self.opened
        need(i<2,'third reader')
        self.opened+=1
        base=self.eng.reader(stack)
        if i==0:self.first=base
        else:need(self.first is not base,'aliased reader')
        def read():
            need(not self.failed and self.opened==2 and self.calls%2==i,'broken query order')
            self.failed=True
            missing=False
            try:r=base()
            except RuntimeError as err:
                if str(err)!=pdh_pair.MISSING:raise
                missing=True
                r=None
            need(missing or type(r) is dict and r,'malformed query')
            if i==0:self.left=r
            else:
                self.join.step(self.left,r)
                self.left=None
            self.calls+=1
            self.failed=False
            if missing:raise RuntimeError(pdh_pair.MISSING)
            return r
        return read
def positions(d):
    n=len(d['rows'])
    reads=d['pdh_pair']['reads']
    out=[]
    for phase,index in [('locked',0),('idle',12),('active',13),('before_release',14+2*n),('released',15+2*n)]:
        stop=d['checkpoints'][index-1][1]+1 if index else 0
        if index:need(stop>0,'must follow forced sample')
        out.append([phase,index,sum(v[0]<stop for v in reads)])
    return out
def check(history,reads):
    need(type(history) is list and len(history)==len(reads)>0,'pair count')
    available=set()
    label=0;old=None;mask=3;dual=0;minimum=None;steady=None
    across=None;continuous=3
    for row,(_,a,b,total,_) in zip(history,reads,strict=True):
        need(type(row) is list and len(row)==2,'two target sets')
        for g,count in zip(row,[a,b],strict=True):
            need(type(g) is list and all(number(x)for x in g) and
                 sorted(set(g))==g and len(g)<=count and bool(g)==bool(count),'target list')
        left,right=map(set,row)
        m=bool(left)+2*bool(right)
        need(mask&m,'counter gap')
        cover=left|right
        need(max(a,b)<=total<=a+b and len(cover)<=total and
             len(left&right)<=a+b-total,'incompatible with global census')
        both=left&right if m==3 else cover
        across=both if across is None else across&both
        continuous&=m
        need(both,'target gap')
        minimum=min(minimum,len(both)) if minimum is not None else len(both)
        if m==3:dual+=1
        if old is not None:
            count=len(both&old)
            need(count,'target changed between samples')
            steady=count if steady is None else min(steady,count)
        new=cover-available
        need(new==set(range(label,label+len(new))),'aliased or stale labels')
        label+=len(new)
        old=both;available=cover;mask=m
    return dict(reads=len(reads),paired=dual,single=len(reads)-dual,
         min_target=minimum,min_continuing=steady,transitions=len(reads)-1,
         full_rows=len(across),full_readers=continuous.bit_count())
def document(d,source,mode,records,history):
    return dict(schema=VERSION,mode=mode,kind=d['kind'],plan=d['plan'],runner=files(),capture=sha(source),
        checkpoints=records,target=history)
def audit(mode,d,source,r,fixture=False):
    need(mode in ('six','mosaic') and type(fixture)is bool,'scope')
    need(d['kind']==('simulation' if fixture else 'observation') and d['complete'] is True and
         (d.get('fixture') is True if fixture else 'fixture' not in d),'kind')
    need(gzip.decompress(source)==encode(d),'record')
    need(encode(r)==encode(document(d,source,mode,positions(d),r['target'])),'evidence binding')
    return check(r['target'],d['pdh_pair']['reads'])
class Link:
    def __init__(self,local,mode):
        self.local=local
        self.mode=mode
        self.physical=am.bind(local)
        self.join=Join(self.physical)
        self.records=[]
        self.channel=None
    def attach(self,eng):
        need(self.channel is None,'channel exists')
        self.channel=Channel(eng,self.join)
        return self.channel
    def mark(self,key,d):
        need(key==('locked','idle','active','before_release','released')[len(self.records)],'boundary')
        if key in ('active','before_release'):need(am.cross(self.local,self.physical),'context')
        else:need(am.bind(self.local)==self.physical,'adapter inventory')
        q=self.channel
        need(q is not None and not q.failed and not self.join.poison and q.opened==2 and
             q.calls==len(self.join.history)*2==len(d['pdh_pair']['reads'])*2,'paired reads')
        self.records.append([key,len(d['checkpoints']),len(self.join.history)])
    def proof(self,d,source):
        r=document(d,source,self.mode,self.records,self.join.history)
        audit(self.mode,d,source,r)
        return r
