"""Generated timing controls only. No device use, no writes, no performance data."""
from pathlib import Path
import sys,hashlib,base64,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan74 as p,review74 as a
from plan74 import NS,SECONDS,hexof,enc,need,N,W
def make(n):
    need(n in (2048,59200,86080,86096),'synthetic case')
    mode='pilot' if n==2048 else 'duration'
    period=31000000 if n==2048 else (NS*SECONDS-3000000+n-2)//(n-1)
    # Exercise the parser with invented values. The placeholder records do not match any input table.
    fake=[hashlib.shake_256(b'SIMULATED TIMING TEST '+str(i).encode()).digest(1664) for i in range(n//N)]
    guards=[];points=[];clients=[];paired=[]
    def checkpoint(t,force=False):
        if not force and t-guards[-1]['start_ns']<205000000:
            points.append([t,-1]);return
        k=len(guards)
        clients.extend([[k,0],[k,1]]);points.append([t,k])
        paired.append([k,3,t+1,t+2,t+3,t+4,3,3,3,0])
        guards.append(dict(start_ns=t,e0_ns=t+5,e1_ns=t+25,sample_ns=t+500,
            C=50,util=100 if k>=12 else 1,clock=2600,flags=4 if k>=12 else 0,
            delta_mJ=(t-NS)*365//10**6,limit=400,enforced=400,W=365 if k>=12 else 32,
            external=1,compute=0,new_mixed=0,retry_bad=0))
    for j in range(13):checkpoint((1+j)*NS,True)
    left=13*NS+1000
    rows=[];decisions=[];event=period-100000
    for i in range(n):
        x=left+200000+i*period
        t=x-10000 if not i else x-period+5000000
        if i%N==0:decisions.append(t-1000)
        checkpoint(t)
        z=x+3300000 if i==n-1 else x+period+2100000
        h=x+period*2+14000000
        rows.append([x,x+1500000,x+2000000,x+3000000,z,h,h+2100000,h+7100000,
           300000,400000,event,200000,550000,event+1450000])
    decisions.append(x+3100000)
    drain=h+7300000;right=drain+100000
    checkpoint(drain+5000,True);checkpoint(right+2000,True);checkpoint(right+1000000,True)
    seg=dict(rows=rows,start_ns=left,end_ns=right,boot_ns=left+5000,decisions=decisions,
      close_ns=drain+1000,drain_ns=drain,errors=0,guards=True,units=n,words=n*W,
      record_hash=hexof(b''.join(fake)),page_hashes=[hexof(b) for b in fake])
    y=p.rule(p.choose())
    doc=dict(kind='device',mode=mode,tag=y['choice']['candidate'],complete=True,
        negative=26,series=hexof(enc(y)),pilot='1'*64 if n!=2048 else None,
        seen=True,final_check=True,after_release=True,segment=seg,client_checks=clients,paired_queries=paired,
        rechecks=[],checkpoints=points,samples=guards,end_ns=right+1040000)
    return doc,fake
def one(n,pipe):
    d,b=make(n)
    v=a.check(d,b)
    need(v['ready'] and v['duration_pass'] is (None if n==2048 else n==86096),'threshold')
    if pipe:
        raw=gzip.compress(enc(d),compresslevel=2,mtime=0)
        v['source']=hexof(raw)
        print(enc(dict(synthetic_only=True,fake_payload=base64.b64encode(raw).decode(),expected=v)).decode())
        return
    if n==2048:
        def reject(q,k,x):
            prev=q[k];q[k]=x
            try:a.check(d,b)
            except (ValueError,TypeError,IndexError,KeyError):pass
            else:raise RuntimeError('undetected error '+str(k))
            finally:q[k]=prev
        for k,value in [('guards',False),('errors',1),('record_hash','0'*64),('units',16),('words',0),
            ('close_ns',0),('decisions',[]),('page_hashes',[])]:
            reject(d['segment'],k,value)
        for k,value in [('series',''),('negative',25),('tag','base'),('kind','host'),('complete',False),
           ('pilot','0'*64),('final_check',False),('checkpoints',d['checkpoints'][:-1]),('seen',False)]:
            reject(d,k,value)
        for k,value in enumerate([0,0,0,0,0,0,0,0,0,1]):reject(d['paired_queries'][16],k,value)
        reject(d,'paired_queries',d['paired_queries'][1:])
        for k,value in [('C',63),('flags',8),('external',37),('compute',1),('W',0),('util',101),('limit',401)]:
            reject(d['samples'][20],k,value)
    print('Synthetic timing controls passed',n)
if __name__=='__main__':
    if sys.argv[1:]==['--all']:
        for n in (2048,59200,86080,86096):one(n,False)
    elif len(sys.argv)==3 and sys.argv[1]=='--pipe':one(int(sys.argv[2]),True)
    else:one(2048,False)
