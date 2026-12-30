"""Simulated inference and negative checks. No trial is written."""
from pathlib import Path
from types import SimpleNamespace
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from unittest.mock import patch
from io import StringIO
import sys,base64,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan113 as p,study113 as g,run113,assess113,test105
from plan113 import need,d,enc,digest,TIMES,TAGS
def saving(case,phase,t,i):
    if t=='tap1':
        if case in (1,8,11,12,13):return 0 if case==12 and phase=='draw' and i>=7 else 1400000
        if case==2 and phase=='draw' or case==3 and phase=='plain' or case==4 and phase=='profiled':return 2200000
        if case==5 and i<7 or case==6 and i<8:return 2200000
        if case==7:return 649999
        if case==9:return 2000000
    if case==9 and t=='xv32O3':return 2000000
    if case in (10,14) and t=='tap3':return 2100000
    if case==13 and t=='c1':return 1350000
    if case==14 and t=='c31':return 2200000
    if case==15 and t in ('tap0','tap6'):return 1800000
    if case==16 and t=='tap6':return 1600000
    return 0
def fixture(case,spec=None):
    recipe=spec if spec is not None else p.schema()
    bits=[int((j//4+x+i)%2) for i in range(6) for j,x in p.probes(i)]
    if case==8:bits=[0]*576
    if case in (11,12):bits=[int(j//4<1+(5*i+x)%23) for i in range(6) for j,x in p.probes(i)]
    rows=[];draws=[];now=13_250_000_000
    def record(phase,i,slot,tag):
        nonlocal now
        if phase=='draw':
            bit=bits[len(draws)]
            draws.append([now-900,bit,now-800])
        cost=30500000-saving(case,phase,tag,i)+i*37
        b=now+200000;e=b+cost+8200
        arm=recipe['arms'][p.KEYS[tag]]
        count=len(p.sequence(i,tag))
        reads,size,anchor=p.expected(i,tag)
        rows.append(dict(reads=reads,copied=size,reference=anchor,phase=phase,index=i,slot=slot,tag=tag,include_start=now,
            begin_ns=b,submit_ns=b+500,submitted_ns=b+500+count*8000,
            end_ns=e,checked_ns=e+900000,inside_ns=e-b-500,launches=count,
            event_ns=cost,wall_ns=e-b,words=4177920,grid=arm['grid'],nt=arm['nt'],errors=0,boundaries=True))
        now=e+1000000
    for m in p.layout():record(*m)
    for m in p.calibrated():record(*m)
    selected=p.select(rows[p.FIRST:])
    nominated=[now-6000,selected,now-5000]
    for m in list(p.order(selected,bits))[p.DRAW:]:record(*m)
    groups=[]
    for j,v in enumerate(recipe['order']):
        begin=p.PROFILE+16*j
        chunk=rows[begin:begin+16]
        names=['x%02d_%s_%d_%d'%(i,r['tag'],r['index'],i) for i,r in enumerate(chunk)]
        values=[]
        for name,r in zip(names,chunk):
            active=13250000000
            values.append(dict(name=name,counters=[13900000000,active,d.INST,active*3,active*(12 if r['tag']=='q0' else 8)]))
        groups.append(dict(manual=True,metrics=p.columns('EATRW'),dropped=0,passes=1,planned=names,
            event_ns=[r['event_ns'] for r in chunk],raw=values[::-1]))
    return dict(rows=rows,groups=groups,draws=draws,nominated=nominated)
def full():
    doc=fixture(1)
    cap=test105.capacities()
    proof=gzip.compress(enc(test105.full()),mtime=0)
    doc.update(validation=base64.b64encode(proof).decode(),proof_capacity=cap.copy(),verified_inputs=18,seen=True,complete=True,after_release=True,final_check=True,
        device_capacity=cap,samples=[],rechecks=[],client_checks=[],paired_queries=[],checkpoints=[],
        code=p.code(),plan=digest(enc(p.schema())),host_sizes={'EATRW':1784},device_sizes={'EATRW':1792},availability_bytes=20)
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
    except (OSError,ValueError,AssertionError,KeyError,TypeError,IndexError,RuntimeError):return 1
    raise AssertionError('negative case accepted')
def mutations(doc):
    recipe=p.schema()
    def timing():return g.verify_timing(doc,recipe)
    total=0
    for r in [doc['rows'][j] for j in [0,23,24,87,88,407,408,983,984,1079]]:
        for k,v in [('words',0),('boundaries',1),('errors',1),('grid',-1),('tag','other'),('phase','x'),('index',True),
                    ('submit_ns',0),('submitted_ns',0),('launches',0),('wall_ns',0),('inside_ns',False),('slot',999),('checked_ns',0),('event_ns',0),('reads',-1),('copied',-1),('reference','invalid')]:
            old=r[k];r[k]=v
            try:total+=rejected(timing)
            finally:r[k]=old
    for j in [0,1,95,96,477,575]:
        t=doc['draws'][j]
        i=p.DRAW+j
        for index,value in [(0,doc['rows'][i-1]['checked_ns']),(1,t[1]^1),(1,True),(2,doc['rows'][i]['include_start'])]:
            old=t[index];t[index]=value
            try:total+=rejected(timing)
            finally:t[index]=old
    for i,v in [(0,0),(1,'c31'),(2,doc['draws'][0][0])]:
        old=doc['nominated'][i];doc['nominated'][i]=v
        try:total+=rejected(timing)
        finally:doc['nominated'][i]=old
    for q in doc['groups']:
        for r,k,v in [(q,'passes',2),(q,'manual',1),(q,'dropped',1),(q['raw'][0],'name',q['raw'][1]['name']),
                      (q['raw'][1]['counters'],2,d.INST-1),(q['event_ns'],4,120)]:
            old=r[k];r[k]=v
            try:total+=rejected(timing)
            finally:r[k]=old
    total+=rejected(lambda:g.review_run(dict(doc,fixture=True)))
    for r,k,v in [(doc,'validation','e30='),(doc['proof_capacity'],'carry',5),(doc,'verified_inputs',17),(doc,'complete',1),(doc,'plan','old'),(doc['device_capacity'],'carry',2),
            (doc['samples'][25],'C',63),(doc['samples'][23],'limit',405),(doc['samples'][12],'compute',1),
            (doc['client_checks'][7],1,0),(doc['paired_queries'][0],1,2),(doc['checkpoints'][100],0,0)]:
        old=r[k];r[k]=v
        try:total+=rejected(lambda:g.review_run(doc))
        finally:r[k]=old
    return total
def dispatch():
    w=SimpleNamespace(watch=SimpleNamespace(t0=0))
    def blank():return dict(rows=[],draws=[],plan='synthetic')
    doc=blank()
    def launch(work,out,*args):
        r=dict(zip(('phase','index','slot','tag'),args))
        out['rows'].append(dict(r,event_ns=30100000,wall_ns=30150000,inside_ns=30140000))
    def toss(size):
        j=len(doc['draws'])
        need(size==1 and len(doc['rows'])==p.DRAW+j,'no early assignment')
        return (j^(j>>3))&1
    with TemporaryDirectory() as folder,patch.object(p,'HERE',Path(folder)),patch.object(run113,'launch',launch),patch.object(run113.secrets,'randbits',toss),redirect_stdout(StringIO()):
        run113.timing(w,doc)
        expected=list(p.order(doc['nominated'][1],[t[1] for t in doc['draws']]))[:p.PROFILE]
        need([tuple(x[k] for k in ['phase','index','slot','tag']) for x in doc['rows']]==expected,'assignments')
        try:run113.timing(w,blank())
        except FileExistsError:return
        raise AssertionError('restart')
def main():
    dispatch();doc=full()
    v=g.review_run(doc)
    need(v['timing_usable'] and v['words']==4512153600 and v['results']['candidates']==['tap1'],'full')
    if sys.argv[1:]==['--meter-test']:
        # Label both exported payloads so neither can be used for a device trial.
        old=json.loads(gzip.decompress(base64.b64decode(doc['validation'])))
        demo=gzip.compress(enc(dict(old,fixture=True)),mtime=0)
        doc['validation']=base64.b64encode(demo).decode()
        v['validation']['source_sha256']=digest(demo)
        rejected(lambda:g.review_run(doc))
        buf=gzip.compress(enc(dict(doc,fixture=True)),mtime=0)
        print(enc([base64.b64encode(buf).decode(),dict(source_sha256=digest(buf),**v)]).decode())
        return
    out=[];q=p.schema()
    for k in range(17):
        case=fixture(k,q);rows=case['rows']
        plain=rows[p.FIRST:p.DRAW];draws=rows[p.DRAW:p.PROFILE]
        tests=assess113.analyze(plain,draws,True)
        expected={1:['tap1'],6:['tap1'],10:['tap3'],11:['tap1'],15:['tap0'],16:['tap6']}.get(k,[])
        need(tests['candidates']==expected,'decision '+str(k))
        if k==1:need(not assess113.analyze(plain,draws,False)['candidates'],'unusable timing')
        if k in (13,14):need(not tests['primary']['fixed'],'same program explains the result')
        out.append(tests)
    if sys.argv[1:]==['--pipe']:print(enc(out).decode())
    else:print('Scenarios',len(out),'negative tests',mutations(doc),'plan',p.manifest()['plan'])
if __name__=='__main__':main()