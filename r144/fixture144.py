"""Only in-memory examples. None can pass the private machine binding."""
from copy import deepcopy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from base144 import *
import review144 as check
def payload(name='a60',off=False):
    caps={n:(3 if n=='q0' else 1) for n in NAMES}
    witness=dict(sha=sha(b'synthetic'),links=[[k,sha(enc(['example',k])),sha(enc(['header',k]))] for k in (97,96,83)],capacity=caps)
    doc=dict(version=144,plan=PLAN,source=sources(),witness=witness,device_capacity=caps.copy(),
        transfers=expected_counts(),rows=[],draws=[],decision=name,complete=True,samples=[],checkpoints=[],rechecks=[],
        seen=True,after_release=True,final_check=True,paired_queries=[],client_checks=[])
    clock=13100000000
    def packet(phase,i,tg):
        nonlocal clock
        a=design(len(doc['rows']),phase,i,tg)
        total=4000000 if not i else 110000000 if tg=='P/'+name else 125000000
        if tg.startswith('P/'):
            edges=[(0,0.25),(0,0.5),(0.25,0.75),(0.75,1)]
        else:edges=[(x/4,(x+1)/4) for x in range(4)]
        intervals=[]
        for x,y in edges:
            z=int(x*total);v=int(y*total)
            intervals.append([z,v,v-z,total-v])
        start=clock+2000000
        end=start+total+20000
        a.update(include_start=clock,begin_ns=start,submit_ns=start+3000,submitted_ns=start+100000,
                 end_ns=end,checked_ns=end+5000000,event_ns=total,wall_ns=total+20000,inside_ns=total+17000,
                 spans=intervals,words=p.WORDS*4,boundaries=True,errors=0)
        clock=a['checked_ns']+50000
        doc['rows'].append(a)
    for row in p.initial():packet(*row)
    for row in p.fixed(name):packet(*row)
    for n,v in enumerate(p.votes(name)):
        bit=(n//18)%2
        doc['draws'].append([clock-20000,clock-10000,bit])
        packet(*p.choose(v,bit))
    def meter(t,force=False):
        ss=doc['samples'];n=len(ss)
        active=force or t-ss[-1]['start_ns']>=205000000
        doc['checkpoints'].append([t,n if active else -1])
        if not active:return
        ss.append(dict(W=91 if off else 100,limit=400,enforced=400,C=40,util=0,clock=1000,flags=0,
              start_ns=t,e0_ns=t+3000,e1_ns=t+4000,sample_ns=t+6000,delta_mJ=(t-1000000000)//10000,
              external=0,compute=0,new_mixed=0,retry_bad=0))
        doc['client_checks'].extend([[n,0],[n,1]])
        doc['paired_queries'].append([n,3,t+500,t+1000,t+1500,t+2000,3,3,3,0])
    for i in range(13):meter(1000000000*(i+1),True)
    for r in doc['rows']:
        meter(r['include_start']+10);meter(r['end_ns']+20)
    meter(clock,True);meter(clock+250000,True)
    doc['end_ns']=clock+300000
    doc['identity']=BOARD.evidence(doc,[[2]*6 for _ in doc['paired_queries']],len(doc['samples'])+5,2)
    return doc
