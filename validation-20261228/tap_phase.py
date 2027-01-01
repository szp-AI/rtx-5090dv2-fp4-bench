"""Host proposal for the 30 intermediate read points of a 31-stage FP4 job.
No device calls. An address plan belongs to a (slot, rotation) pair. Existing
event checks, guards, full final comparison and wall accounting remain required.
"""
from pathlib import Path
import sys,hashlib,json
HERE=Path(__file__).resolve().parent
FOLDS={'first180':1,'tight31':1,'three':3,'six':6}
# Each offset corresponds to the actual job number modulo twelve, not modulo six.
OFFSETS={
 'first180':(0,25,20,3,28,23,15,10,5,18,13,8),
 'tight31': (0,12,25,7,20,3,15,28,10,23,5,18),
 'three':   (0,24,22,16,19,13,15,10,7,2,4,28),
 'six':     (0,3,6,9,12,15,13,16,19,22,25,28)}
PAD=16384
UNIT=557056
BODY=16711680
N=30
PERIOD=360
def require(value,message):
    if not value:raise ValueError(message)
def digest(data):
    return hashlib.sha256(data).hexdigest()
def dump(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def stamp(name,i):
    require(type(name) is str and name in OFFSETS and type(i) is int and 0<=i<2**53,'job position')
    cycle,key=divmod(i,12)
    r=((cycle+OFFSETS[name][key])*(7 if name=='six' else 1))%N
    return (i,i%6,r,0x96 if key<6 else 0x69)
def layout(m,r):
    """Half-open byte ranges in source and destination including their outer pads."""
    require(type(m) is int and m in (1,3,6) and type(r) is int and 0<=r<N,'policy or rotation')
    left=PAD
    for j in range(N):
        yield j,left,0,PAD
        left+=PAD
        yield j,left,PAD+BODY,PAD
        left+=PAD
        for k in range(m):
            strip=(j+7*r+k*(30//m))%30
            yield j,left,PAD+UNIT*strip,UNIT
            left+=UNIT
    require(left==PAD+60*PAD+m*BODY,'page size')
def addresses(host,output,m,r):
    require(all(type(v)is int and v>0 and v%16==0 for v in (host,output)),'aligned bases')
    steps=[[] for _ in range(31)]
    for j,d,s,n in layout(m,r):steps[j].append((host+d,output+s,n))
    return tuple(map(tuple,steps))
def spans(bases,length):
    require(len(bases)==6 and all(type(v)is int and v>0 and v%16==0 and
            v+length<2**63 for v in bases),'six buffers')
    s=sorted(bases)
    require(all(y>=x+length for x,y in zip(s,s[1:])),'aliased region')
class Book:
    """CPU address rehearsal. Latch a failure, never change the rotation at readback."""
    def __init__(self,name,host,output):
        stamp(name,0)
        m=FOLDS[name];spans(host,62*PAD+m*BODY);spans(output,BODY+2*PAD)
        self.name=name;self.m=m
        self.host=tuple(host);self.output=tuple(output)
        self.sent=self.done=0;self.closed=False;self.failed=False
        self.keys=[None]*6
        self.by_pair={(s,r):addresses(self.host[s],self.output[s],m,r) for s in range(6) for r in range(30)}
    def start(self):
        require(not self.closed and not self.failed,'inactive book')
        self.failed=True
    def issue(self,i,s,token):
        self.start()
        key=stamp(self.name,i)
        require(type(s)is int and type(token)is int and (i,s,token)==(self.sent,key[1],key[3])
                and self.keys[s] is None,'wrong slot, marker or submission order')
        self.keys[s]=key;self.sent+=1
        record=self.by_pair[s,key[2]]
        self.failed=False
        return key,record
    def compare(self,key,host,consumer):
        self.start()
        expected=stamp(self.name,self.done);s=expected[1]
        require(type(key)is tuple and all(type(x)is int for x in key) and key==expected==self.keys[s]
                and type(host)is int and host==self.host[s],'stale, foreign or out of order')
        require(consumer(self.m,key[2],key[3]) is True,'incomplete verification')
        self.keys[s]=None;self.done+=1;self.failed=False
    def finish(self,expected):
        self.start()
        require(type(expected)is int and expected>0 and expected==self.sent==self.done and
                not any(self.keys),'undrained queue')
        self.closed=True;self.failed=False
def base(m,index,kind):
    require(type(m)is int and m in (1,3,6) and type(index)is int and index>=0,'case')
    if kind=='original':return index%30
    if kind=='block30':return (index+(7 if m==1 else 1 if m==3 else 0)*(index//30))%30
    require(FOLDS[kind]==m,'other mode')
    return stamp(kind,index)[2]
def profiles(m,kind):
    """Grouped output coverage and a stricter fixed-copy-position model.
    Each of 30 segment ends has 30 output groups. Each group has 139264 words.
    Counts refer only to combinatorial opportunities, never measured faults.
    """
    period=60 if kind=='original' or kind=='block30' and m==6 else 900 if kind=='block30' else PERIOD
    r=[base(m,i,kind) for i in range(period)]
    require(period%12==0 and all(base(m,i+period,kind)==x for i,x in enumerate(r)),'cycle')
    def exposure(q,step):
        hits=[[] for _ in range(step*q)]
        for i,t in enumerate(r):hits[(i%step)*q+t%q].append(i)
        g=[(b-a)//step for group in hits if group for a,b in zip(group,group[1:]+[period+group[0]])]
        # Each congruence covers 30/q groups for a given segment end.
        misses=lambda n:sum(not group or group[0]>=n for group in hits)*30*(30//q)
        missing=misses(period)
        return dict(cases=step*900,miss_64=misses(64),miss_180=misses(180),
            miss_256=misses(256),miss_360=misses(360),blind=missing,shortest=min(g),
            longest=None if missing else max(g),max_first=None if missing else 1+max(group[0] for group in hits))
    def model(q):
        return {name:exposure(q,step) for name,step in [('all',1),('slot',6),('slot_mark',12)]}
    raw=[(7*t)%30 for t in r]
    per_six=[len({(raw[(s+d)%period]+30*k//m)%30 for d in range(6) for k in range(m)}) for s in range(period)]
    return dict(m=m,kind=kind,period=period,groups=model(30//m),fixed_copy=model(30),
       min_strips_per_six=min(per_six),max_strips_per_six=max(per_six),bytes_per_job=60*PAD+m*BODY,
       calls_per_job=30*(m+2),extra_operations=0,cycle_sha256=digest(bytes(r)))
def fault_check(m,kind):
    """Exercise all step/group/slot/marker bit positions directly at a 360-job endpoint."""
    by_slot=[set() for _ in range(6)];by_mark=[set() for _ in range(12)]
    by_copy=[set() for _ in range(12)]
    count=[]
    for i in range(360):
        r=base(m,i,kind)
        for j,d,s,n in layout(m,r):
            if n!=UNIT:continue
            tile=(s-PAD)//UNIT
            by_slot[i%6].add((j,tile));by_mark[i%12].add((j,tile))
            by_copy[i%12].add((d,tile))
        if i+1 in (64,180,256,360):
            count.append([i+1,5400-sum(map(len,by_slot)),10800-sum(map(len,by_mark)),
                 10800*m-sum(map(len,by_copy))])
    return count
def measures():
    out=[]
    for m in (1,3,6):
        for k in ['original','block30']+[k for k,v in FOLDS.items() if v==m]:
            r=profiles(m,k)
            masks=fault_check(m,k)
            for n,x,y,z in masks:
                h='miss_'+str(n)
                require([x,y,z]==[r['groups']['slot'][h],r['groups']['slot_mark'][h],
                  m*r['fixed_copy']['slot_mark'][h]],'direct byte location cross-check')
            out.append(r)
    return out
if __name__=='__main__':
    for x in measures():
        y=x['groups']
        print(x['kind'],x['m'],x['min_strips_per_six'],y['slot']['blind'],y['slot_mark']['blind'],
              y['slot']['longest'],y['slot_mark']['longest'],y['all']['longest'])
