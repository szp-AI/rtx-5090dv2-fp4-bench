"""Synthetic exercises for incorrect input, release, queue and meter data."""
from pathlib import Path
from copy import deepcopy
from hashlib import sha256
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme70 as s,inspect70 as a
from scheme70 import need,encode,N,W
def make():
    p=s.recipe()
    spec=a.fixtures();_,key,_=s.imports()
    logs=a.expected(spec,bytes.fromhex(key['context']))
    doc=dict(kind='device',complete=True,negative=13,sources=s.identity(),method=s.hexof(encode(p)),
        fixtures=s.hexof(encode(spec)),segments=[],samples=[],checkpoints=[],rechecks=[],client_checks=[],
        after_release=True,final_check=True,seen=True)
    m=doc['samples'];cp=doc['checkpoints']
    def checkpoint(t,force=False):
        if not force and t-m[-1]['start_ns']<205000000:
            cp.append([t,-1]);return
        k=len(m)
        doc['client_checks'].extend([[k,0],[k,1]])
        cp.append([t,k])
        m.append(dict(start_ns=t,e0_ns=t+5,e1_ns=t+25,sample_ns=t+500,
            C=52,util=100 if k>=12 else 1,clock=2600,flags=4 if k>=12 else 0,
            delta_mJ=(t-10**9)*365//10**6,limit=400,enforced=400,W=365 if k>=12 else 32,
            external=1,compute=0,new_mixed=0,retry_bad=0))
    for j in range(12):checkpoint((1+j)*10**9,True)
    t=13*10**9
    for item in p['orders']:
        phase,side,pos,tag,first,n=item
        late=tag in ('late','both')
        dt={'base':32000000,'late':32100000,'copy':32050000,'both':31100000}[tag]
        checkpoint(t,True)
        log=s.hexof(b''.join(logs[first//N:(first+n)//N]))
        q=dict(run=item,start_ns=t+1000,boot_ns=t+5000,rows=[],guards=True,errors=0,
            units=n,words=n*W,record_hash=log)
        for i in range(n):
            x=t+30000+i*dt
            checkpoint(x-(18000000 if i>=s.FLIGHT else 20000))
            arrival=x+2*dt+18000000
            post=x+3020000 if late and i==n-1 else x+2100000+(dt if late else 0)
            q['rows'].append([x,x+1500000,x+2000000,x+3000000,post,arrival,arrival+2100000,arrival+7100000,
                300000,4500000,30000000,1000000,550000,36350000])
        t=arrival+8000000
        q.update(drain_ns=t,close_ns=t+500,end_ns=t+2000)
        checkpoint(t+1000,True)
        doc['segments'].append(q)
        t+=10**6
    checkpoint(t,True);checkpoint(t+10000000,True);doc['end_ns']=t+11000000
    return doc,p
def tests():
    doc,p=make()
    out=a.assess(doc)
    need(out['follow_up']==['both'] and out['shots']==1600 and out['duration_result'] is None,'positive')
    if sys.argv[1:]==['--pipe']:
        print(encode(dict(synthetic=True,data=doc,score=out)).decode())
        return
    count=0
    def reject(q,key,new,check):
        nonlocal count
        old=q[key]
        try:
            q[key]=new
            try:check()
            except (KeyError,ValueError,IndexError,TypeError,AssertionError):count+=1
            else:raise RuntimeError('missed fault '+str(key))
        finally:q[key]=old
    def full():a.assess(doc)
    for group in doc['segments']:
        rows=group['rows']
        def check():
            ts=[group[k+'_ns'] for k in ('start','boot','drain','close','end')]
            a.validate(rows,ts,group['run'][3] in p['deferred'],False)
        for row in rows:
            for j in range(14):
                reject(row,j,0 if j not in (9,11) else row[j]+10**6,check)
        reject(group,'end_ns',1,check)
        reject(group,'drain_ns',1,check)
        reject(group,'boot_ns',1,check)
        reject(group,'close_ns',1,check)
    small=doc['segments'][0]
    for name,value in [('errors',1),('guards',False),('record_hash','0'*64),('words',0),('units',15)]:
        reject(small,name,value,full)
    for name,value in [('complete',False),('negative',12),('kind','host'),('sources',{}),('method',''),('fixtures',''),
            ('segments',doc['segments'][1:]),('client_checks',doc['client_checks'][:-1]),('after_release',False),
            ('seen',False),('checkpoints',doc['checkpoints'][:-1])]:
        reject(doc,name,value,full)
    for name,value in [('delta_mJ',0),('flags',8),('compute',1),('external',40),('limit',399),
                       ('enforced',399),('W',0),('C',63),('clock',-1)]:
        reject(doc['samples'][24],name,value,full)
    need(count==1600*14+36*4+25,'coverage')
    print('Synthetic. Rejected',count,'changes.')
if __name__=='__main__':tests()
