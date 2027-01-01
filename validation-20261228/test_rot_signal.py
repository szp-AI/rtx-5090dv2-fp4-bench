"""Host-only nomination, tie, precision and history controls."""
from pathlib import Path
import sys,struct,gzip,json
from collections import Counter
from fractions import Fraction as F
from itertools import product
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rot_signal as rs
from rot_signal import design as R,need,OPS,WORDS,sha,encode,bound_screen
def packet(mode,case):
    app,plan=bound_screen.fixed(mode)
    seq=list(app.design.records(plan['deck']))
    clock=1000;rows=[]
    for phase,j,s,t,n in seq:
        # Test-only signed conditions, no device information, no observer.
        base=31_000_000 if n==4 else 30_000_000
        faster=t==case or (case=='tie'and t not in ('q0','q0_repeat'))
        if case=='partial' and t==R.possible(mode)[0] and s==1:faster=True
        e=(base-1_000_000*int(faster))*n
        w=e+20_000;end=clock+100_000+w
        rows.append(dict(phase=phase,index=j,side=s,tag=t,count=n,errors=0,boundaries=True,words=n*WORDS,
                        include_start=clock,begin_ns=clock+100_000,end_ns=end,checked_ns=end+2_000_000,wall_ns=w,event_ns=e))
        clock=end+3_000_000
    return rows
def old(mode):
    if mode=='six':from six_rehearse import simulated
    else:from mosaic_test import simulated
    d=simulated()
    need(d['kind']=='simulation' and d['fixture'] is True,'synthetic')
    for r in d['rows']:
        # Normalize this isolated CPU test fixture, never a measured record.
        r['event_ns']=round(struct.unpack('<f',struct.pack('<f',r['event_ns']/1e6))[0]*1e6)
    app,_=bound_screen.fixed(mode)
    app.audit(d,True)
    rs.signal(mode,d['rows'])
    r=next(x for x in d['rows'] if x['count']==4)
    r['event_ns']=next(t for t in range(r['event_ns']+1,r['event_ns']+20)if not rs.compatible(t))
    app.audit(d,True)
    try:rs.signal(mode,d['rows'])
    except ValueError as e:need('single-precision' in str(e),'wrong rejection')
    else:raise ValueError('impossible simulator clock not rejected')
    return d
def bounds():
    n=0;out=[]
    for length in [4,20,40,72,144,288]:
        for speed in [F('2311.78'),F('2311.7824'),F('3352')]:
            center=int(length*OPS/1000/speed)
            for t in range(center-1,center+3):
                num=length*OPS
                rate=F(num,1000*t)
                baseline=F(t*25561,25000)
                for dt in [-1,0,1]:
                    b=int(baseline)+dt
                    z=rs.level(t,b,length)
                    need(z['fine']==(rate>F('2311.7824')) and z['absolute']==(rate>F('2311.78'))
                        and z['target']==(rate>=3352) and z['relative']==(F(b,t)>F('1.02244')),'threshold')
                    n+=1;out.append([t,b,length,z])
    for dt in [-1,0,1]:
        z=rs.level(31000000,31695640+dt,1)
        need(z['relative']==(dt>0),'relative ties')
        out.append([31000000,31695640+dt,1,z])
    return out
def controls():
    ans=[]
    for mode in R.MODE:
        labels=R.possible(mode)
        for test in [None,'tie','partial',*labels]:
            q=rs.signal(mode,packet(mode,test))
            expected=labels[0]if test in ('tie','partial')else test
            need(q['proposed']==expected and q['stricter_mismatches']==0 and q['qualification'] is None,'nominee')
            if test=='partial':need(q['scores'][expected]['signals']==2,'reverse only')
            ans.append([mode,test,q])
    return ans
def main(pipe):
    clock=bounds()
    tests=controls()
    altered={}
    for mode in R.MODE:
        d=old(mode);altered[mode]=d
    if pipe:
        print(encode(dict(kind='simulation',bounds=clock,results=tests,altered=altered)).decode('ascii'))
    else:print('Synthetic only',len(clock),len(tests),len(altered))
if __name__=='__main__':main(sys.argv[1:]==['--pipe'])
