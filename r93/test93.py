"""Entirely in-memory tests. No file produced can be used as a measured run."""
from pathlib import Path
from types import SimpleNamespace
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from unittest.mock import patch
from io import StringIO
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan93 as x,grade93 as g,run93
from plan93 import need,enc,digest,TIMES,TAGS,WIDTHS
def fixture(arm,w,stage,case):
    bits=[int((i*13+i//7+case)%5>=2) for i in range(288)] if stage=='drawn' else []
    rows=[];draws=[];now=13_250_000_000
    for j,(phase,i,n,slot,tag) in enumerate(x.scheduled(stage,arm,w,bits)):
        delta=0
        if tag==arm:
            if case==1:delta=650000
            if case==2 and i!=5:delta=650000
            if case==3 and i not in (4,6):delta=1200000
            if case==4 and (slot//72)%6==0:delta=4900000
            if case==5:delta=649999
            if case==6:delta=800000
        # A group-specific quadratic plus a fixed position effect.
        u=slot%24
        cost=30000000+17*i-delta
        if stage=='matched':cost+=(1+slot//24)*(4*u*u-2*u+1)+u%3*11417
        if stage=='drawn' and j>=72 and slot%9==8:
            draws.append([now-111,bits[(j-72)//9],now-20])
        b=now+200000;e=b+cost+8200
        grid,nt=x.a.shape(tag,n)
        ev=cost-(1000000 if case==6 else 0)
        if case==6 and tag==arm and i==4:ev+=800000
        if case==6 and tag==arm and i==6:e+=800000
        rows.append(dict(phase=phase,index=i,width=n,slot=slot,tag=tag,include_start=now,
            begin_ns=b,submit_ns=b+500,end_ns=e,checked_ns=e+900000,inside_ns=e-b-500,
            event_ns=ev,wall_ns=e-b,words=4177920,grid=grid,nt=nt,errors=0,boundaries=True))
        now=e+1000000
    return dict(rows=rows,draws=draws)
def metered(arm,w,stage):
    doc=fixture(arm,w,stage,1)
    cap={str(n):{t:x.a.shape(t,n)[0]//170 for t in TAGS} for n in WIDTHS}
    doc.update(capacity=cap,device_capacity=cap['256'].copy(),verified_inputs=18,seen=True,
        complete=True,after_release=True,final_check=True,stage=stage,arm=arm,width=w,
        samples=[],rechecks=[],client_checks=[],paired_queries=[],checkpoints=[],code=x.identity(),
        screen='unit-test',previous='test' if stage=='drawn' else None,plan=digest(enc(x.protocol())))
    def point(t,force=False):
        ss=doc['samples'];n=len(ss)
        active=force or t-ss[-1]['start_ns']>=205000000
        doc['checkpoints'].append([t,n if active else -1])
        if not active:return
        ss.append(dict(W=100,limit=400,enforced=400,C=40,util=0,clock=1000,flags=0,
            start_ns=t,e0_ns=t+3000,e1_ns=t+4000,sample_ns=t+6000,delta_mJ=(t-1000000000)//10000,
            external=0,compute=0,new_mixed=0,retry_bad=0))
        doc['client_checks'].extend([[n,0],[n,1]])
        doc['paired_queries'].append([n,3,t+500,t+1000,t+1500,t+2000,3,3,3,0])
    for n in range(13):point(1000000000+n*1000000000,True)
    for v in doc['rows']:
        point(v['include_start']+10);point(v['end_ns']+20)
    end=doc['rows'][-1]['checked_ns']
    point(end+100000,True);point(end+250000,True)
    doc['end_ns']=end+300000
    return doc
def rejected(f):
    try:f()
    except (ValueError,AssertionError,KeyError,TypeError,IndexError,RuntimeError):return 1
    raise AssertionError('negative case accepted')
def integration(stage):
    k='m4h';w=64
    doc=metered(k,w,stage)
    def grade():return g.review_run(doc,stage,'unit-test',(k,w),'test' if stage=='drawn' else None)
    v=grade()
    need(v['passes'] and v['words']==11129978880 and not v['causal_interpretation'],'integration')
    faults=0
    for subset,key,val in [(doc,'screen','stale'),(doc,'previous','stale'),(doc,'width',256),(doc,'complete',1),
        (doc,'plan','bad'),(doc,'verified_inputs',17),(doc['capacity']['64'],k,1),
        (doc['samples'][20],'C',63),(doc['samples'][10],'limit',399),
        (doc['samples'][20],'compute',1),(doc['client_checks'][21],1,0),
        (doc['paired_queries'][0],1,2),(doc['checkpoints'][100],0,0)]:
        old=subset[key];subset[key]=val
        try:faults+=rejected(grade)
        finally:subset[key]=old
    def times():return g.timing(doc,stage,k,w)
    for i in (0,71,72,1583,2663):
        r=doc['rows'][i]
        for key,val in [('tag','unknown'),('phase','test'),('width',True),('slot',-1),('grid',0),
            ('boundaries',1),('errors',1),('words',0),('wall_ns',0),('event_ns',0),('submit_ns',0),
            ('inside_ns',False),('checked_ns',1)]:
            old=r[key];r[key]=val
            try:faults+=rejected(times)
            finally:r[key]=old
    if stage=='drawn':
        for i in (0,1,144,287):
            t=doc['draws'][i]
            for key,val in [(0,doc['rows'][79+9*i]['checked_ns']),(1,True),(1,t[1]^1),(2,doc['rows'][80+9*i]['include_start'])]:
                old=t[key];t[key]=val
                try:faults+=rejected(times)
                finally:t[key]=old
    r=doc['rows'].pop();faults+=rejected(times);doc['rows'].append(r)
    doc['draws'].append([]);faults+=rejected(times)
    return faults
def late_draws():
    k='m4e';w=128;stage='drawn'
    simulated=SimpleNamespace(watch=SimpleNamespace(t0=0))
    def blank():return dict(rows=[],draws=[],screen='test',previous='test')
    doc=blank()
    def launch(work,out,*label):out['rows'].append(label)
    def toss(size):
        j=len(doc['draws'])
        need(size==1 and len(doc['rows'])==80+j*9,'pre-draw order')
        return (j^(j>>3))&1
    with TemporaryDirectory() as directory,patch.object(x,'HERE',Path(directory)),patch.object(run93.run,'launch',launch),patch.object(run93.secrets,'randbits',toss),redirect_stdout(StringIO()):
        run93.heldout(simulated,doc,k,w,stage)
        need(doc['rows']==list(x.scheduled(stage,k,w,[b for _,b,_ in doc['draws']])),'live dispatch')
        need(len(doc['draws'])==288,'count')
        try:run93.heldout(simulated,blank(),k,w,stage)
        except FileExistsError:return
        raise AssertionError('restart')
def ranks():
    choices=[['m2h',64],['m2l',256],['m4e',128],['m2l',64]]
    groups={str(n):{t:dict(summary={name:dict(ns=100 if name in TAGS[:2] else 90) for name in TAGS}) for t in TIMES} for n in WIDTHS}
    a=dict(timing_usable=True,results=dict(candidates=choices,timing=groups))
    need(x.rank(a)==[choices[i] for i in (3,1,0,2)],'tie break')
    groups['64']['wall_ns']['summary']['m2h']['ns']=85
    need(x.rank(a)[0]==choices[0],'wall')
    groups['64']['event_ns']['summary']['m2h']['ns']=91
    need(x.rank(a)[-1]==choices[0],'minimum')
    a['timing_usable']=False
    need(x.rank(a)==[],'no advance')
def main():
    ranks();late_draws()
    if sys.argv[1:]==['--meter-test']:
        import gzip,base64
        output=[]
        for stage in x.STAGES:
            f=metered('m4h',64,stage)
            b=gzip.compress(enc(dict(f,fixture=True)),mtime=0)
            result=dict(g.review_run(f,stage,'unit-test',('m4h',64),f['previous']),source_sha256=digest(b),
                        screen=f['screen'],stage=stage,previous=f['previous'])
            output.append([base64.b64encode(b).decode(),result])
        print(enc(output).decode())
        return
    cases=[]
    for k in TAGS[2:]:
        for w in WIDTHS:
            for stage in x.STAGES:
                for case in range(7):
                    sample=fixture(k,w,stage,case)
                    res,ex=g.timing(sample,stage,k,w)
                    need(not ex,'fixture')
                    if stage=='matched':
                        need(res['passes']==(case in (1,2)),'threshold or deletion')
                        if case==6:need(res['common']==[3,5,7,8],'shared inputs')
                    if stage=='drawn' and case in (0,1):
                        need(res['passes']==bool(case),'random sign')
                    cases.append([k,w,stage,case,digest(enc(res)),res['passes']])
    faults=sum(integration(stage) for stage in x.STAGES)
    if sys.argv[1:]==['--pipe']:print(enc(cases).decode())
    else:print('In-memory tests',len(cases),'faults',faults,'protocol',digest(enc(x.protocol())))
if __name__=='__main__':main()
