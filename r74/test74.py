"""Cross-check moving-window endpoints, post timings and stop thresholds without device work."""
from pathlib import Path
from random import Random
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan74 as p,review74 as a
from plan74 import N,NS,OPS,SECONDS,W,need
def windows():
    rng=Random(519073)
    for j in range(1800):
        length=rng.randrange(4,150)
        d=length*10**6+rng.randrange(10**6)
        span=rng.randint(1,length);s=span*10**6
        t=[0,10**6,s-1,s,d-1,d]
        t.extend(rng.randrange(0,d+1) for _ in range(rng.randrange(128)))
        t.sort()
        data=a.window(t,d,span)
        counts=[sum(k*10**6<=x<k*10**6+s for x in t) for k in range(length-span+1)]
        need(sum(counts)==sum(x*y for x,y in data['counts']) and data['smallest']==min(counts)
            and data['largest']==max(counts) and data['earliest_min']==counts.index(min(counts))
            and data['earliest_max']==counts.index(max(counts)) and data['starts']==len(counts)
            and data['at_target']==sum(x*OPS>=1000*p.TARGET*s for x in counts),'time bins')
    print('Moving windows',j+1)
def clocks():
    target=SECONDS*NS
    want=a.floor_req(target)
    need(want==86079 and a.floor_req(target+284523800)==86093,'minimum jobs')
    for m in range(1,131072,11):
        dt=m*OPS//(1000*p.TARGET)
        need(a.floor_req(dt)==m and a.floor_req(dt+1)==m+1,'rounding')
    need(len(set.union(*(set(p.positions(k)) for k in p.PERIODS)))==101856,'identity')
def fails(f):
    try:f()
    except (IndexError,TypeError,ValueError,KeyError):return 1
    raise RuntimeError('bad input admitted')
def stop_cases():
    # Small set of synthetic group timestamps centered exactly on the deadline.
    total=64;left=13*NS;floor=left+NS*SECONDS
    q=[[0]*14 for _ in range(total)]
    for i in range(total):
        q[i][0]=floor-(total-i)*31000000
        q[i][3]=q[i][0]+1500000
        q[i][4]=q[i][0]+32000000
    stamps=[q[i][0]-25000 for i in range(0,total,N)]+[floor]
    part=dict(rows=q,boot_ns=left+1000,start_ns=left,end_ns=floor+100000000,decisions=stamps)
    a.boundaries(part,'duration')
    points=0
    for key,i,new in [('decisions',4,floor-1),('decisions',3,floor),('decisions',0,left),('decisions',4,floor+1000001)]:
        old=part[key][i];part[key][i]=new
        points+=fails(lambda:a.boundaries(part,'duration'));part[key][i]=old
    for stop in (floor-1,floor+3*NS):
        part['end_ns']=stop;points+=fails(lambda:a.boundaries(part,'duration'))
    need(points==6,'simulated boundary errors')
    print('Boundary controls',points)
def timings():
    # Chronologically plausible host times with all device intervals set to zero.
    left=14*NS;r=[];t=[]
    n=64
    for i in range(n):
        x=left+200000+i*32000000
        if i%N==0:t.append(x-5000)
        post=x+3005000 if i==n-1 else x+34100000
        v=x+82000000
        r.append([x,x+1500000,x+2000000,x+3000000,post,v,v+2100000,v+7100000]+[0]*6)
    t.append(x+3001000)
    end=left+2400000000
    part=dict(rows=r,decisions=t,boot_ns=left+1000,start_ns=left,end_ns=end)
    stamps=[left,left+1000,end-2,end-1,end]
    a.boundaries(part,'rehearsal')
    a.validate(r,stamps,True,True)
    count=0
    for i in range(n):
        for col in range(14):
            before=r[i][col]
            r[i][col]=int(col>=8)
            count+=fails(lambda:a.validate(r,stamps,True,True))
            r[i][col]=before
    for i,z in enumerate(t):
        t[i]=0;count+=fails(lambda:a.boundaries(part,'rehearsal'));t[i]=z
    count+=fails(lambda:a.boundaries(part,'duration'))
    need(count==902,'tests')
    print('Host timing mutations',count)
def channels():
    import paired74 as q,observer
    comp='pid_1_cuda';desk='pid_2_3d'
    used={comp:(0,.1),desk:(1,3)}
    bad=0xc0000bba
    invalid={desk:(bad,0.),comp:(0,.2)}
    combined=q.Combined(invalid,used)
    need(set(combined)==set(used) and observer.classify(combined,{comp})==(1,3.2,.2),'maximum and pending')
    def rejected(fn):
        try:fn()
        except (RuntimeError,ValueError):return
        raise AssertionError('bad query allowed')
    rejected(lambda:observer.classify(combined,{desk}))
    for second in [{comp:(bad,0.)},{desk:(3,0.)},{desk:(0,-1.)},{comp:(0,.5)},
            {desk:(0,float('nan'))},{'pid_4_copy':(1,32)},{desk:(bad,0.)}]:
        rejected(lambda:q.Combined(used,second))
    rejected(lambda:q.Combined({},{}))
    rejected(lambda:q.read(lambda:{}))
    def fail(msg):raise RuntimeError(msg)
    for msg in ('sample','read 0xc0000bba rows 1','read 0x3 rows 0'):
        try:q.read(lambda:fail(msg))
        except RuntimeError as e:need(str(e)==msg,'propagate')
        else:raise AssertionError('exception dropped')
    need(q.read(lambda:fail(q.MISS))=={},'specific exception')
    full=[0,3,0,1,2,3,2,2,2,0]
    only1=[0,1,0,1,2,3,2,0,2,0]
    only2=[0,2,0,1,90000001,90000010,0,2,2,0]
    need(q.rule(full,None)==3,'initial pair')
    for x in (only1,only2):
        rejected(lambda:q.rule(x,None))
        for p in [1,2]:rejected(lambda:q.rule(x,p))
        need(q.rule(full,q.rule(x,3))==3,'recovery')
    for j,v in enumerate([-1,3,3,2,3,250000000,1,0,1,3]):
        x=only2.copy();x[j]=v
        rejected(lambda:q.rule(x,3))
    class Mock:
        def __init__(self):self.it=iter([[used,None,used,used],[used,used,used,None]])
        def reader(self,stack):
            seq=iter(next(self.it))
            def sample():return next(seq) or fail(q.MISS)
            return sample
    doc={'samples':[],'rechecks':[]}
    pair=q.Readers(Mock(),doc);read=pair.reader(None);pair.origin=q.tick()
    for i in range(4):
        start=q.tick()-pair.origin
        need(set(read())==set(used),'input coverage')
        doc['samples'].append(dict(start_ns=start,e0_ns=q.tick()-pair.origin,retry_bad=0))
    m=q.verify(doc)
    need(m['polls']==4 and m['first_only']==m['second_only']==1,'fallback path')
    print('Paired queries verified')
if __name__=='__main__':
    clocks();timings();stop_cases();windows();channels()
