"""Synthetic controls for review. Relative integers only. No persistence or hardware access."""
from pathlib import Path
from copy import deepcopy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import review137 as check,plan137 as p,test105,ms137
from base137 import need,enc,sha,graph,a,sources,large,key,classic as c
def change(case,name,phase):
    if name=='g31':
        if case in (1,3,6,7):return 1600000
        if case==4 and phase=='plain':return 1800000
    if case==3 and name=='c31':return 1500000
    if case in (2,6) and name=='g24':return 1900000
    if case==5 and name in ('g1','c1'):return 1600000
    return 0
def setup():
    x=12010000000
    start=x-100000
    out=[];total=0
    for i in range(9):
        for t in graph.GRAPHS:
            n=len(graph.sequence(i,t))
            out.append([i,t,n,x,x+1000000,x+2000000,x+3000000])
            x+=4000000;total+=n
    return dict(start=start,build=out,nodes=total,edges=total-54,upload=x,sync=x+5000000,end=x+10000000)
def fixture(case=1):
    q=p.verify()
    caps=test105.capacities()
    prior=dict(review=sha(b'synthetic'),stages=[[sha(bytes([i,k])) for k in (0,1)] for i in range(7)],capacity=caps.copy())
    bits=[(j//6+v+i)%2 for i in range(6) for j,v in c.probes(i)]
    if case==7:bits=[0]*864
    rows=[];draws=[];now=13250000000
    def row(phase,i,j,t):
        nonlocal now
        if phase=='draw':draws.append([now-900,bits[len(draws)],now-800])
        cost=30500000-change(case,t,phase)+37*i if i else 175500
        begin=now+200000
        stop=begin+cost+8200
        arm=q['arms'][key(t)]
        n=len(graph.sequence(i,t))
        graph_id=1+6*i+graph.GRAPHS.index(t) if t in graph.GRAPHS else 0
        calls=1 if graph_id else n
        rows.append(dict(phase=phase,index=i,slot=j,tag=t,include_start=now,begin_ns=begin,
            submit_ns=begin+500,submitted_ns=begin+500+calls*8000,end_ns=stop,checked_ns=stop+900000,
            event_ns=ms137.from_float(cost),wall_ns=stop-begin,inside_ns=stop-begin-500,grid=arm['grid'],nt=arm['nt'],
            boundaries=True,errors=0,words=p.WORDS,launches=n,submissions=calls,graph_index=graph_id))
        now=stop+1000000
    for v in p.layout():row(*v)
    for v in p.calibrated():row(*v)
    chosen=p.select(rows[p.FIRST:])
    nomination=[now-6000,chosen,now-5000]
    for v in list(p.order(chosen,bits))[p.DRAW:]:row(*v)
    groups=[]
    for j,g in enumerate(q['order']):
        off=p.PROFILE+16*j
        block=rows[off:off+16]
        names=['x%02d_%s_%d_%d'%(i,v['tag'],v['index'],i) for i,v in enumerate(block)]
        raw=[dict(name=n,counters=[13900000000,13250000000,2139095040,39750000000,106000000000]) for n in names]
        groups.append(dict(metrics=c.columns('EATRW'),manual=True,dropped=0,passes=1,raw=raw[::-1],planned=names,
                           event_ns=[v['event_ns'] for v in block]))
    doc=dict(rows=rows,nominated=nomination,draws=draws,groups=groups,code=sources(),plan=sha(enc(q)),previous=prior,
             setup=setup(),proof_capacity=caps.copy(),device_capacity=caps.copy(),seen=True,complete=True,
             verified_inputs=18,transfers=check.transfers(),final_check=True,after_release=True,
             host_sizes={'EATRW':1784},device_sizes={'EATRW':1792},availability_bytes=20,
             samples=[],rechecks=[],client_checks=[],paired_queries=[],checkpoints=[])
    def meter(t,force=False):
        ss=doc['samples'];n=len(ss)
        active=force or t-ss[-1]['start_ns']>=205000000
        doc['checkpoints'].append([t,n if active else -1])
        if not active:return
        ss.append(dict(W=100,limit=400,enforced=400,C=40,util=0,clock=1000,flags=0,
            start_ns=t,e0_ns=t+3000,e1_ns=t+4000,sample_ns=t+6000,delta_mJ=(t-1000000000)//10000,
            external=0,compute=0,new_mixed=0,retry_bad=0))
        doc['client_checks'].extend([[n,0],[n,1]])
        doc['paired_queries'].append([n,3,t+500,t+1000,t+1500,t+2000,3,3,3,0])
    for i in range(13):meter(1000000000*(i+1),True)
    for r in rows:
        meter(r['include_start']+10);meter(r['end_ns']+20)
    end=rows[-1]['checked_ns']
    meter(end+100000,True);meter(end+250000,True)
    doc['end_ns']=end+300000
    polls=[[2]*6 for item in doc['paired_queries']]
    doc['board']=a.guard.evidence(doc,polls,len(doc['samples'])+5,2)
    return doc
if __name__=='__main__':
    v=fixture()
    print('Synthetic only',check.audit(v)['results']['qualified'])
