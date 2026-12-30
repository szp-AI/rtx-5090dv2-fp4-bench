"""CPU-only simulated verification records and fault injection."""
from pathlib import Path
import sys,gzip,base64
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan105 as p,verify105 as g
from plan105 import need,enc,digest,WORDS
def capacities():return dict(q0=3,xv32O3=1,carry=4,scalar=3)
def full():
    q=p.schema()
    doc=dict(complete=True,seen=True,final_check=True,after_release=True,code=p.code(),
        plan=digest(enc(q)),rows=[],input_readback=[t for r in q['inputs'] for t in r],
        device_capacity=capacities(),samples=[],rechecks=[],client_checks=[],paired_queries=[],checkpoints=[])
    now=13_250_000_000
    for x in q['cases']:
        mode,i,j,k,t,n,state,h=x
        dur=max(85000,n*940)
        b=now+200000;e=b+dur+8500
        v=q['arms'][k]
        doc['rows'].append(dict(phase=mode,index=i,slot=j,tag=k,series=t,rounds=n,state=state,
            launches=len(p.sequence(q,x)),include_start=now,begin_ns=b,end_ns=e,checked_ns=e+8500000,
            event_ns=dur,wall_ns=e-b,grid=v['grid'],nt=v['nt'],words=WORDS,result=h,errors=0,boundaries=True))
        now=e+8700000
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
def negative(d):
    n=0
    q=p.schema()
    def change(r,k,t,fn):
        old=r[k];r[k]=t
        try:return rejected(fn)
        finally:r[k]=old
    def check():g.check_rows(q,d)
    for k in p.MODULES:n+=change(d['device_capacity'],k,0,check)
    for j in range(88):n+=change(d['input_readback'],j,None,check)
    for i,(row,x) in enumerate(zip(d['rows'],q['cases'],strict=True)):
        prev=d['rows'][i-1]['checked_ns'] if i else 0
        def one():g.check_row(q,row,x,prev)
        for k in row:
            altered='wrong' if type(row[k]) is str else not row[k] if type(row[k]) is bool else row[k]+1
            if k=='include_start':altered=prev
            if k=='checked_ns':altered=row['end_ns']
            if k=='event_ns':altered=0
            n+=change(row,k,altered,one)
    for r,k,x in [(d,'seen',False),(d,'plan','bad'),(d,'final_check',1),(d,'after_release',0),
        (d['samples'][15],'limit',399),(d['samples'][20],'C',63),(d['samples'][11],'W',198),
        (d['client_checks'][3],1,0),(d['paired_queries'][1],1,2),(d['checkpoints'][110],0,0),
        (d['code'],'proof105.py','a'*64)]:
        n+=change(r,k,x,lambda:g.review_run(d))
    n+=rejected(lambda:g.review_run(dict(d,fixture=True)))
    return n
if __name__=='__main__':
    d=full();v=g.review_run(d)
    need(v['output_words']==6446530560 and v['throughput'] is None,'size')
    if sys.argv[1:]==['--pipe']:
        data=gzip.compress(enc(dict(d,fixture=True)),mtime=0)
        print(enc([base64.b64encode(data).decode(),dict(v,source_sha256=digest(data))]).decode())
    else:
        need(not sys.argv[1:],'usage')
        print('R105 simulated rejections',negative(d))