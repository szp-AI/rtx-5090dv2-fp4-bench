"""Independent-draw protocol tests. All assignments and timings here are invented."""
from pathlib import Path
import sys,itertools,math
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import independent_draws as d
import independent_check as c
from independent_check import need
bad=0
def reject(f,*args,**kw):
    global bad
    try:f(*args,**kw)
    except (RuntimeError,ValueError):bad+=1
    else:raise AssertionError('did not fail closed')
def check_errors():
    for data in [None,(),d.START[:2],d.START+(3,),list(d.START),(-1,1,1),(1,1,0),(1.0,1,1),(1,True,1)]:
        z=d.Trial();a=z.issue();reject(z.receive,a,data,valid=True);reject(z.issue)
    for fail in [False,1,None]:
        z=d.Trial();a=z.issue();reject(z.receive,a,d.START,valid=fail);reject(z.issue)
    z=d.Trial();a=z.issue();reject(z.issue);reject(z.receive,a,d.START,valid=True)
    z=d.Trial();a=z.issue()
    reject(z.receive,d.Assignment(a.index,a.input_index,a.candidate),d.START,valid=True);reject(z.issue)
    z=d.Trial();z.abort();reject(z.issue)
    z=d.Trial();reject(z.receive,None,d.START,valid=True);reject(z.issue)
    with patch.object(d.secrets,'randbits',side_effect=RuntimeError):
        z=d.Trial();reject(z.issue);reject(z.issue)
def prescribed(pre,total,want,covered=True,third=True):
    calls=0
    def coin(bits):
        nonlocal calls
        need(bits==1,'one bit')
        calls+=1
        return (calls%2) if covered else 0
    with patch.object(d.secrets,'randbits',side_effect=coin):
        z=d.Trial();prior=d.reset()
        for i in range(d.FINAL):
            a=z.issue();need((a.index,a.input_index,calls)==(i,i//32%6,i+1),'fixed input')
            if i%32==0:prior=d.reset()
            win=(i<pre)if i<192 else (i-192<total-pre)
            m=d.CUT if a.candidate else d.BASE
            times=tuple((x+m-1)//m-int((win and (j!=2 or third))==a.candidate) for j,x in enumerate(prior))
            prior=tuple(t*m for t in times)
            sample=z.receive(a,times,valid=True)
            if sample is not None:break
        need(calls==sample['n']==want,'fixed looks')
        v=pre if want==192 else total
        need(sample['wins']==(v,v,v if third else 0) and sample['coverage']==covered,'votes')
        flag=(v>=(129 if want==192 else 338))and third
        need(sample['crossed']==flag and sample['supplementary_flag']==(flag and covered),'crossing')
        reject(z.issue)
def backsolve():
    # Maximize next-state crossing counts over all null win sets at each
    # possible history. At most one branch can be a success on each step.
    v=[int(j>=334)for j in range(577)]
    for i in range(575,-1,-1):
        v=[max(2*a,a+b)for a,b in zip(v,v[1:])]
        if i==192:v[125:]=[1<<384]*(193-125)
    need(v==[int(c.fixed()['clean'][2])],'adversary maximum')
def brute():
    # Compare a short path enumeration against the packed recurrence.
    for x in [[30480000]*9,[30300100,29801000,28500024,32003452,30999104,29009870,32999123,28999998,30480000]]:
        for gain in c.INJECT:
            h=[0]*10
            for bits in itertools.product([0,1],repeat=len(x)):
                start=30480000*(100000+gain);w=0
                for y,b in zip(x,bits):
                    trial=y*(102244 if b else 100000+gain)
                    w+=int((trial<start)==bool(b))
                    start=trial
                h[w]+=1
            with patch.object(c,'N',len(x)):
                z=c.block(x,gain)
                need([(z>>(c.WIDTH*i))&c.MOD for i in range(10)]==h,'short exact paths')
def damage():
    # Two arbitrary post-processing changes affect only these four indices.
    rows=[(bool(i%2),d.START)for i in range(576)]
    def trace(rows):
        prev=d.reset();wins=[]
        for i,(a,t) in enumerate(rows):
            if i%32==0:prev=d.reset()
            prev,v=d.step(prev,a,t);wins.append(v)
        return wins
    base=trace(rows)
    for i in range(576):
        j=(i+259)%576
        alt=rows[:]
        for k in (i,j):alt[k]=(rows[k][0],(1,10**10,1))
        delta={h for h,(v,w) in enumerate(zip(base,trace(alt)))if v!=w}
        need(delta<={i,i+1,j,j+1}and len(delta)<=4,'damage radius')
if __name__=='__main__':
    with patch.object(d.secrets,'randbits',return_value=1):check_errors()
    prescribed(129,129,192)
    prescribed(128,338,576)
    prescribed(128,337,576)
    prescribed(192,576,192,covered=False)
    prescribed(192,576,576,third=False)
    backsolve();brute();damage()
    print('Rejected',bad,'misuses. Boundaries, 8192 short paths and 576 edit pairs verified.')

