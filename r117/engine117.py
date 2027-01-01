"""Associate two existing PDH() query streams with a selected adapter without discarding any raw instances."""
import re,math
from bind117 import require
PATTERN=re.compile(r'pid_([0-9]+)_luid_0x([0-9a-f]{8})_0x([0-9a-f]{8})_phys_([0-9]+)_eng_([0-9]+)_engtype_(.+)')
MISS='read 0xc0000bba rows 0'
def channel(raw,scope):
    require(type(raw) is dict and raw,'empty channel')
    valid=set()
    target=set()
    for k,(status,value) in raw.items():
        m=PATTERN.fullmatch(k)
        require(m is not None,'instance layout')
        luid=int(m[2]+m[3],16)
        require(luid in scope.adapters,'unrecognized adapter')
        if luid==scope.target:
            require(int(m[4])==0,'physical index')
            target.add(k)
            if status in (0,1):
                require(math.isfinite(value) and value>=0,'usage')
                valid.add(k)
    require(valid,'channel lacks a valid target instance')
    return target,valid
class Source:
    """Wrap the source of paired78.Readers. Readers still performs its original checks."""
    def __init__(self,eng,scope):
        self.eng=eng
        self.scope=scope
        self.fn=[]
        self.pending=None
        self.rows=[]
    def reader(self,stack):
        index=len(self.fn)
        require(index<2,'two channels')
        fn=self.eng.reader(stack)
        require(all(fn is not prev for prev in self.fn),'shared reader')
        self.fn.append(fn)
        def read():
            require(len(self.fn)==2 and index==int(self.pending is not None),'channel sequence')
            try:
                raw=fn()
            except RuntimeError as err:
                if str(err)!=MISS:raise
                self.note(index,(set(),set()))
                raise
            self.note(index,channel(raw,self.scope))
            return raw
        return read
    def note(self,index,sets):
        if index==0:
            self.pending=sets
            return
        a,x=self.pending
        b,y=sets
        require(x or y,'two failed channels')
        require(not (x and y) or not x.isdisjoint(y),'no shared valid target instance')
        self.rows.append([len(a),len(b),len(x),len(y),len(a&b),len(x&y)])
        self.pending=None
    def finish(self,doc):
        require(len(self.fn)==2 and self.pending is None,'unfinished query')
        return review(self.rows,doc['paired_queries'])
def review(rows,queries):
    require(type(rows) is list and type(queries) is list and len(rows)==len(queries)>0,'target observations')
    for row,q in zip(rows,queries):
        require(type(row) is list and len(row)==6 and all(type(z) is int and 0<=z<2**31 for z in row),'target counts')
        require(type(q) is list and len(q)==10 and all(type(z) is int and 0<=z<2**53 for z in q),'paired fields')
        a,b,x,y,i,j=row
        _,mask,_,_,_,_,w,z,n,bad=q
        require(mask in (1,2,3) and mask==int(w>0)+2*int(z>0)==int(x>0)+2*int(y>0),'mask')
        require(x<=a<=w and y<=b<=z and j<=min(x,y) and j<=i<=min(a,b),'target containment')
        require((mask==3)==(j>0),'target agreement')
        require(i-j<=(a-x)+(b-y) and (a-x)+(b-y)-min(a-x,b-y,i-j)<=bad<=n,'invalid counts')
        require(i<=w+z-n and a+b-i<=n and a-i<=n-z and b-i<=n-w,'union bounds')
    return dict(polls=len(rows),dual=sum(v[5]>0 for v in rows),
        min_valid=min(a+b-j for _,_,a,b,_,j in rows),
        min_shared=min(v[5] for v in rows if v[5]) if any(v[5] for v in rows) else 0)
