"""Marked, synthetic PM and time samples only. No device API calls."""
from pathlib import Path
import sys,json,gzip,base64,zlib,struct
from copy import deepcopy
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan103 as p,align103 as a,audit103 as review
from plan103 import enc,digest,need
def trace(clocks):
    roles=bytes((i%170 for i in range(4080)))
    cells=bytearray()
    for i in range(8160):
        s=clocks*(i//2040)
        cells.extend(struct.pack('<8I',s,s+32,s+clocks-32,s+clocks,0,64,2*clocks-64,2*clocks))
    blob=roles+b''.join(cells[k::32] for k in range(32))
    return dict(size=len(blob),sha=digest(blob),unresolved=0,split=0,span_ns=4*clocks,
        data=base64.b64encode(zlib.compress(blob)).decode())
def series(tag,n):
    v=[0]+[(i+1)*p.TOTAL//n-i*p.TOTAL//n for i in range(n)]+[0]
    data=[[160000,65000000,(62500000 if t else 0),t,t*2] for t in v]
    return dict(tag=tag,period=160000,cap=1536,filled=len(data)+1,bytes=62000000,
        grid=data,initial=[0]*4,reason=2,overflow=0,reversed=True)
def simulate():
    q=p.plan()
    _,inputs,_=p.s.a.prior.controls()
    sig=[v[:2] for v in inputs['packed']]
    c={k:dict(scope=0,description_digest='a'*64,unit_digest='b'*64,dimension_digest='c'*64) for k in p.NAMES}
    data=dict(count=32,digest='d'*64,issued=[p.NAMES[-1]],properties=c)
    ct=dict(pm=data,ranges=deepcopy(data))
    doc=dict(plan=digest(enc(q)),code=p.sources(),complete=True,hardware_inputs=p.audit75.pins(),
        device_capacity=dict(q0=3,dynamic=3,paired=3),
        probe_capacity={k:{'2':6,'4':3} for k in ['dynamic','paired']},
        host=ct,catalog=deepcopy(ct),host_size=1024,configuration=2048,uploads=sig,final_inputs=deepcopy(sig),
        samples=[],paired_queries=[],client_checks=[],rechecks=[],checkpoints=[],end_ns=0,seen=True,
        after_release=True,final_check=True,rows=[],profiles=[])
    seeds={cycles:trace(cycles*40000) for cycles in (768,804)}
    t=13_300_000_000
    for phase,i,j,k,label in q['schedule']:
        [_,_,grid,w,mode]=q['arms'][label]
        samples=804 if i==3 and label=='t2' else 768
        event=samples*160000+(120000 if phase=='pm' else 80000)
        x=t+120000;y=x+event+8000;z=y+5400000
        r=dict(phase=phase,index=i,side=j,pos=k,tag=label,count=4,launches=1,grid=grid,mode=mode,
             warps=w,markers=seeds[samples] if mode>=2 else None,include_start=t,begin_ns=x,end_ns=y,checked_ns=z,
             wall_ns=y-x,event_ns=event,with_checks_ns=z-t,words=q['words'],errors=0,boundaries=True)
        t=z+1000000
        doc['rows'].append(r)
        if phase=='pm':doc['profiles'].append(dict(series(label,samples),ordinal=len(doc['rows'])-1,event_ns=event))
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
def check_negative(d):
    n=0
    def reject(f,*args):
        nonlocal n
        try:f(*args)
        except (ValueError,KeyError,TypeError,AssertionError,IndexError):n+=1;return
        raise AssertionError('accepted tamper')
    def change(f,obj,key,bad,*args):
        old=obj[key];obj[key]=bad
        try:reject(f,*args)
        finally:obj[key]=old
    for t in d['profiles']:
        for k,bad in [('cap',1),('period',120000),('reason',1),('overflow',1),('filled',50),('tag','wrong'),('reversed',1),('bytes',0)]:
            change(a.grid,t,k,bad,t,t['tag'])
        change(a.grid,t['initial'],2,10,t,t['tag'])
        for k,bad in [(0,159871),(1,True),(2,-1),(3,0),(4,2.75)]:
            change(a.grid,t['grid'][100],k,bad,t,t['tag'])
    # Verify that equal-work intervals include empty bins.
    block=deepcopy(d['profiles'][0])
    grid=block['grid'];grid[81][3]+=grid[80][3];grid[80][3]=0
    first=a.one(block,d['rows'][9])
    need(first['internal_empty']==1,'empty bin')
    grid[1][3]+=grid[400][3];grid[400][3]=0
    grid[2][3]+=grid[401][3];grid[401][3]=0
    test=a.one(block,d['rows'][9])
    need(test['alignment']['allocation'] is None and test['alignment']['until'] is None,'unmatched')
    reject(review.check,dict(d,fixture=True))
    change(review.analyze,d['profiles'][0],'ordinal',12,d)
    change(review.analyze,d['profiles'][0],'event_ns',1,d)
    q=p.plan()
    for obj,k,bad in [(d,'complete',1),(d,'plan','bad'),(d['device_capacity'],'paired',0),
            (d['probe_capacity']['paired'],'2',10),(d['host']['pm'],'count',1),
            (d['final_inputs'][0],1,'changed')]:
        change(review.check,obj,k,bad,d)
    for k,x in [('grid',32),('mode',3),('index',True),('errors',1),('words',10),('tag','b2'),('boundaries',1),
                 ('markers',None),('phase','plain'),('begin_ns',1),('event_ns',0)]:
        change(review.validate_rows,d['rows'][9],k,x,d['rows'],q)
    return n
def main():
    d=simulate();res=review.check(d)
    need(res['timing_usable'] and res['matched_clocks']==48 and res['verified_pm']==96,'coverage')
    need(res['information']['t2']['above_127ms']==[4,4,4],'contrast')
    need(all(q['intervals'][0]['instructions']==q['intervals'][-1]['instructions']==770074215 for q in res['series']),'equal tails')
    if sys.argv[1:]==['--pipe']:
        b=gzip.compress(enc(dict(d,fixture=True)),mtime=0,compresslevel=2)
        print(enc([base64.b64encode(b).decode(),dict(res,sha256=digest(b))]).decode())
    else:
        need(not sys.argv[1:],'mode')
        print('Simulated tests',res['summary_hash'],check_negative(d))
if __name__=='__main__':main()