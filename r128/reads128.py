"""Physical transfer schedule for single-plus-optional-second prefix reads."""
from pathlib import Path
import sys,hashlib,ctypes as c,json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent if (HERE.parent/'r123').is_dir() else HERE.parent/'release'
def need(s,msg):
    if not s:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def pinned():
    d=ROOT/'r123'
    m=d/'SHA256SUMS'
    need(not d.is_symlink() and not m.is_symlink() and sha(m.read_bytes())=='c060bc390e6eaa0fa9c71204b17cb82dc2e075f202df87b9566bfaeb244deffc','parent')
    for line in m.read_text('ascii').splitlines():
        h,k=line.split('  ');f=d/k
        need(Path(k).name==k and not f.is_symlink() and sha(f.read_bytes())==h,'source')
pinned()
sys.path[:0]=[str(ROOT/'r123'),str(HERE)]
import perm123 as past,cover128
old=past.r;core=old.layout
PAD,B,UNIT=core.PAD,core.B,core.UNIT
need((PAD,B,UNIT)==(16384,16711680,557056) and c.sizeof(c.c_void_p)==8,'layout')
BASE=[0,17,7,20,4,29]
PLUS=[[0,0,25,25],[25,25,0,0],[0,0,5,5],[5,5,0,0],[5,5,0,0],[0,0,25,25]]
PERIOD=360
def offsets(job):
    need(type(job) is int and 0<=job<2**53,'job')
    turn,slot=divmod(job,6)
    x=(BASE[slot]+11*cover128.phi(turn))%30
    d=PLUS[slot][turn%4]
    return (x,(x+d)%30) if d else (x,)
def marker(job):
    need(type(job) is int and 0<=job<2**53,'job')
    return (0x96,0x69)[job//6%2]
def size(job):return len(offsets(job))*B+60*PAD
PAGE=2*B+62*PAD
def bind(job,host,device):
    need(all(type(x) is int and 0<x<2**63-PAGE and x%16==0 for x in (host,device)),'base')
    choices=offsets(job)
    # The first read and any additional strip are taken from R113 bindings.
    # Rebuild the destination order so each transferred byte has a unique location.
    slices=[old.copies.bindings(host,device,1,(13*x)%30) for x in choices]
    need(all(len(table)==31 and not table[-1] for table in slices),'chain')
    steps=[];high=host+PAD
    for j in range(30):
        row=list(slices[0][j])
        if len(slices)>1:row.append(slices[1][j][-1])
        entries=[]
        for _,src,n in row:
            entries.append((c.c_void_p(high),src,n))
            high+=n.value
        steps.append(tuple(entries))
    need(high==host+PAD+size(job),'extent')
    return tuple(steps)+((),)
def decode(job,host,device,steps):
    need(len(steps)==31 and not steps[-1],'end')
    result=[];dst=host+PAD
    want=offsets(job)
    seen=[0]*30
    for j,seq in enumerate(steps[:-1]):
        need(len(seq)==2+len(want),'per-boundary copies')
        for k,(to,addr,span) in enumerate(seq):
            n=span.value;off=addr.value-device
            need(to.value==dst and host+PAD<=dst<dst+n<=host+PAGE-PAD,'host range')
            if k<2:need((off,n)==((0,PAD+B)[k],PAD),'guard')
            else:
                position,tail=divmod(off-PAD,UNIT)
                need(n==UNIT and tail==0 and 0<=position<30 and (position-j)%30==want[k-2],'strip')
                seen[position]+=1
            result.append([j,off,dst-host-PAD,n])
            dst+=n
    need(seen==[len(want)]*30 and dst==host+PAD+size(job),'result length')
    return result
def build(hosts,devices):
    for points,length in [(hosts,PAGE),(devices,B+2*PAD)]:
        need(len(points)==6 and all(type(z) is int and 0<z<2**63-length and z%16==0 for z in points),'pointers')
        s=sorted(points)
        need(all(a+length<=b for a,b in zip(s,s[1:])),'multiple owners')
    return tuple(bind(j,hosts[j%6],devices[j%6]) for j in range(PERIOD))
