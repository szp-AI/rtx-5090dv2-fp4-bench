"""Simulated comparisons; none of these durations are observations."""
from pathlib import Path
import sys,copy,json,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import trial24 as t,audit24 as audit
from trial24 import need
def synthetic(q,ns,history=False,late=False):
    rows=[];m=[];cp=[]
    def check(a,force=False,lag=0):
        if not force and a-m[-1]['start_ns']<205000000:
            cp.append([a,-1]);return
        cp.append([a,len(m)])
        idle=len(m)<12
        m.append(dict(start_ns=a,e0_ns=a+lag,e1_ns=a+lag+800,sample_ns=a+lag+900,C=49,
            W=65 if idle else 398,util=0 if idle else 100,clock=2810,flags=0,limit=400,enforced=400,
            external=0,compute=0,new_mixed=0,retry_bad=0,delta_mJ=(a+lag-10**9)*397//10**6))
    for i in range(1,14):check(i*10**9,True)
    d=dict(rows=rows,samples=m,checkpoints=cp,rechecks=[],code=t.sources(),seen=True,final_check=True,after_release=True,
      input_contract=t.CONTRACT,complete=True,device_capacity={k:x['blocks'] for k,x in q['arms'].items()})
    now=13950000000 if late else 13008000000
    class Artificial:
        def run(self,phase,index,side,tag,count):
            nonlocal now
            lag=92_000_000 if not rows and late else 0
            check(now+1000,lag=lag)
            start=now+lag+10_000
            dt=(31_000_000 if tag=='q0' else ns)*count
            if history and phase=='holdout':
                dt+=9_000_000*int(rows[-2]['tag']!='q0')+4_000_000*int(rows[-1]['tag']==tag)
            stop=start+dt
            check(stop+1000)
            end=stop+4_000_000
            result=dict(phase=phase,index=index,side=side,tag=tag,count=count,words=count*4177920,errors=0,boundaries=True,
                      include_start=now,begin_ns=start,end_ns=stop,checked_ns=end,event_ns=dt-1000,wall_ns=dt)
            now=end+1000
            return result
    t.runwork(q,Artificial(),d)
    check(now+100000,True);check(now+1000000,True)
    d['end_ns']=now+2000000
    return d
def cases(p):
    for speed in [31_000_000,30_000_000,32_000_000,19_000_000]:
        yield synthetic(p,speed)
    yield synthetic(p,31_000_000,True)
    yield synthetic(p,31_000_000,late=True)
    x=synthetic(p,31_000_000);x['rows'][-1]['event_ns']+=1_000_000
    yield x
def broken(x):
    for i in range(238):
        q=x.copy()
        q['rows']=list(x['rows'])
        q['rows'][i]=x['rows'][i].copy()
        q['rows'][i]['boundaries']=False
        yield q
    for k in range(491):
        q=x.copy()
        q['checkpoints']=x['checkpoints'][:k]+x['checkpoints'][k+1:]
        yield q
    for path,value in [(('pick',),'q0'),(('input_contract',),'AB'),(('complete',),False),
        (('device_capacity','q0'),20),(('rows',21,'checked_ns'),1),(('rows',20,'count'),True),
        (('rows',116,'phase'),'test'),(('rows',123,'tag'),'changed'),(('rows',94,'errors'),1),
        (('samples',44,'W'),-1),(('samples',44,'e0_ns'),33),(('samples',44,'limit'),395),
        (('samples',44,'enforced'),399),(('samples',44,'flags'),8),(('code','plan24.py'),'!')]:
        z=copy.deepcopy(x);v=z
        for j in path[:-1]:v=v[j]
        v[path[-1]]=value;yield z
def main():
    p=t.frozen();results=[]
    for i,d in enumerate(cases(p)):
        x=audit.replay(p,d);results.append(x)
        need(x['eligible']==(i<5) and x['qualification'] is None,'eligibility')
        want=[False,True,False,True,False,None,None][i]
        need(x['signal'] is want,'signal')
        if i==4:
            for clock in x['score']:
                need(all(s['ratio']==1 for s in x['score'][clock]),'two-prior control')
        if sys.argv[1:]==['--node']:print(json.dumps([d,x],separators=(',',':')))
    n=0
    for q in broken(synthetic(p,31_000_000)):
        try:audit.replay(p,q)
        except (ValueError,TypeError,IndexError,KeyError):n+=1
        else:raise AssertionError('missed corruption')
    need(n==744,'control cases')
    if len(sys.argv)==1:print(json.dumps(dict(synthetic=True,checked=len(results),rejected=n,device_pass=None)))
if __name__=='__main__':main()
