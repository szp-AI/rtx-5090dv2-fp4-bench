"""In-memory negative tests only. Does not create a device receipt."""
from pathlib import Path
from types import SimpleNamespace
from contextlib import redirect_stdout
from tempfile import TemporaryDirectory
from unittest.mock import patch
from io import StringIO
import sys,base64,gzip,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan101 as p,study101 as g,run101,effects101,testproof101
from plan101 import need,d,enc,digest,TIMES,TAGS
def fixture(case):
    recipe=p.schema()
    bits=[int((slot//12+x+i)%2) for i in range(6) for slot,x in p.probes(i)]
    if case==8:bits=[0]*1728
    if case>=11:bits=[int(slot//12 < 1+(5*i+x)%23) for i in range(6) for slot,x in p.probes(i)]
    rows=[];draws=[];now=13_250_000_000
    for j,(phase,i,slot,tag) in enumerate(p.order(bits)):
        if phase=='draw':
            bit=bits[len(draws)]
            draws.append([now-900,bit,now-800])
        delta=0
        if tag=='s08':
            if case in (1,8,11,12):delta=1_400_000
            if case==2 and phase=='draw':delta=2_200_000
            if case==3 and phase=='plain':delta=2_200_000
            if case==4 and phase=='profiled':delta=3_200_000
            if case==5 and i<7:delta=3_200_000
            if case==6 and i<8:delta=2_200_000
            if case==7:delta=649999
            if case==9:delta=2_000_000
        if case==9 and tag=='xv32O3':delta=2_000_000
        if case==10 and tag=='s16':delta=1_800_000
        if case==12 and phase=='draw' and i>=7 and tag=='s08':delta=0
        cost=30_500_000-delta+i*37
        b=now+200000;e=b+cost+8200
        arm=recipe['arms'][tag]
        rows.append(dict(phase=phase,index=i,slot=slot,tag=tag,include_start=now,
            begin_ns=b,submit_ns=b+500,end_ns=e,checked_ns=e+900000,inside_ns=e-b-500,
            event_ns=cost,wall_ns=e-b,words=4177920,grid=arm['grid'],nt=arm['nt'],errors=0,boundaries=True))
        now=e+1000000
    groups=[]
    for j,v in enumerate(recipe['order']):
        chunk=rows[2136+16*j:2152+16*j]
        names=['x%02d_%s_%d_%d'%(i,r['tag'],r['index'],i) for i,r in enumerate(chunk)]
        values=[]
        for name,r in zip(names,chunk):
            active=13250000000
            values.append(dict(name=name,counters=[13900000000,active,d.INST,active*3,active*(12 if r['tag']=='q0' else 8)]))
        groups.append(dict(manual=True,metrics=p.columns('EATRW'),dropped=0,passes=1,planned=names,
            event_ns=[r['event_ns'] for r in chunk],raw=values[::-1]))
    return dict(rows=rows,groups=groups,draws=draws)
def full():
    doc=fixture(1)
    cap=testproof101.capacities()
    proof=gzip.compress(enc(testproof101.full()),mtime=0)
    doc.update(validation=base64.b64encode(proof).decode(),proof_capacity=cap.copy(),verified_inputs=18,seen=True,complete=True,after_release=True,final_check=True,
        device_capacity=cap,samples=[],rechecks=[],client_checks=[],paired_queries=[],checkpoints=[],
        code=p.source(),plan=digest(enc(p.schema())),host_sizes={'EATRW':1784},device_sizes={'EATRW':1792},availability_bytes=20)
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
    for r in [doc['rows'][j] for j in [0,23,24,87,88,330,2135,2136,2231]]:
        for k,v in [('words',0),('boundaries',1),('errors',1),('grid',-1),('tag','other'),('phase','x'),('index',True),
                    ('submit_ns',0),('wall_ns',0),('inside_ns',False),('slot',999),('checked_ns',0),('event_ns',0)]:
            old=r[k];r[k]=v
            try:total+=rejected(timing)
            finally:r[k]=old
    for j in [0,1,287,288,1204,1727]:
        t=doc['draws'][j]
        i=88+352*(j//288)+(j%288)
        for index,value in [(0,doc['rows'][i-1]['checked_ns']),(1,t[1]^1),(1,True),(2,doc['rows'][i]['include_start'])]:
            old=t[index];t[index]=value
            try:total+=rejected(timing)
            finally:t[index]=old
    for q in doc['groups']:
        for r,k,v in [(q,'passes',2),(q,'manual',1),(q,'dropped',1),(q['raw'][0],'name',q['raw'][1]['name']),
                      (q['raw'][1]['counters'],2,d.INST-1),(q['event_ns'],4,120)]:
            old=r[k];r[k]=v
            try:total+=rejected(timing)
            finally:r[k]=old
    total+=rejected(lambda:g.review_run(dict(doc,fixture=True)))
    for r,k,v in [(doc,'validation','e30='),(doc['proof_capacity'],'s04',5),(doc,'verified_inputs',17),(doc,'complete',1),(doc,'plan','old'),(doc['device_capacity'],'s04',2),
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
    def launch(work,out,*label):out['rows'].append(label)
    def toss(size):
        j=len(doc['draws'])
        need(size==1 and len(doc['rows'])==88+352*(j//288)+(j%288),'prefix')
        return (j^(j>>3))&1
    with TemporaryDirectory() as folder,patch.object(p,'HERE',Path(folder)),patch.object(run101,'launch',launch),patch.object(run101.secrets,'randbits',toss),redirect_stdout(StringIO()):
        run101.timing(w,doc)
        need(doc['rows']==list(p.order([t[1] for t in doc['draws']]))[:2136],'prefix and all assignments')
        try:run101.timing(w,blank())
        except FileExistsError:return
        raise AssertionError('restart')
def main():
    dispatch();doc=full()
    v=g.review_run(doc)
    need(v['timing_usable'] and v['words']==9325117440 and v['results']['candidates']==['s08'],'full')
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
    out=[]
    for k in range(13):
        case=fixture(k);table=case['rows'][24:2136]
        tests=effects101.analyze(table,True)
        expected=['s08'] if k in (1,6,11) else ['s16'] if k==10 else []
        need(tests['candidates']==expected,'decision '+str(k))
        if k==1:need(not effects101.analyze(table,False)['candidates'],'unusable timing')
        out.append(tests)
    if sys.argv[1:]==['--pipe']:print(enc(out).decode())
    else:print('Scenarios',len(out),'negative tests',mutations(doc),'plan',p.manifest()['schema_sha256'])
if __name__=='__main__':main()
