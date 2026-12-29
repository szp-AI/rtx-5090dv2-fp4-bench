"""Fixtures do not acquire a device. Optional tests of marker arrays use NumPy."""
from pathlib import Path
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shapes69 as s,marks69 as m,review69 as a,flow67
from shapes69 import WORDS,need,encoded
def fixture():
    p,snap=a.controls()
    _,c,_=s.prior.controls()
    b=snap['images']
    copy=[x[:2] for x in c['packed']]
    doc=dict(program=a.program(),references=a.PINS,complete=True,
        device_capacity=dict(q0=3,unified=3,repeat=4,dynamic=3),dynamic_capacity={"1":12,"2":6,"4":3,"8":1},uploads=copy,final_inputs=[v[:] for v in copy],
        rows=[],samples=[],checkpoints=[],rechecks=[],client_checks=[],
        seen=True,final_check=True,after_release=True,end_ns=None)
    def poll(clock,force=False):
        m=doc['samples'];i=len(m)
        if not force and clock-m[-1]['start_ns']<205_000_000:
            doc['checkpoints'].append([clock,-1]);return
        doc['checkpoints'].append([clock,i])
        doc['client_checks'].extend([[i,0],[i,1]])
        m.append(dict(start_ns=clock,e0_ns=clock+10,e1_ns=clock+40,sample_ns=clock+100,
            delta_mJ=(clock-10**9)*365//10**6,W=365 if i>=12 else 30,limit=400,enforced=400,
            C=50,util=99 if i>=12 else 5,clock=2460,flags=0,compute=0,external=1,new_mixed=0,retry_bad=0))
    for j in range(1,14):poll(j*10**9,True)
    pos=13_100_000_000
    for phase,index,side,j,tag in p['schedule']:
        _,num,grid,trips,w,marked=s.spec(tag)
        wall=(119 if tag in ('p2','d8') else 122)*10**6 if index else 340000
        k=48//w
        cap=wall-5000
        mark=None
        if marked:
            load=cap*2
            mark=dict(span_ns=cap,changed=0,entry=[[k,170]],exit=[[k,170]],
                groups=[[k,170,[0,0,0],[cap//2,(cap//2)*2,cap//2],[cap,2*cap,cap],
                          [load,2*load,load],load*170]])
        poll(pos+120);poll(pos+50000+wall)
        doc['rows'].append(dict(phase=phase,index=index,side=side,pos=j,tag=tag,count=4,
          launches=num,markers=mark,warps=w,grid=grid,trips=trips,include_start=pos,begin_ns=pos+45000,end_ns=pos+45000+wall,
          checked_ns=pos+wall+6500000,wall_ns=wall,event_ns=wall-1100,with_checks_ns=wall+6500000,
          words=4*WORDS,errors=0,boundaries=True))
        pos+=wall+7*10**6
    poll(pos,True);poll(pos+10**7,True)
    doc['end_ns']=pos+2*10**7
    return doc,p,c,b
def stress():
    doc,p,c,b=fixture()
    out=a.review(doc)
    need(out['nominated']==['p2'] and out['duration_verdict'] is None and out['timing_eligible'],'positive control')
    if sys.argv[1:]==['--pipe']:
        print(encoded(dict(synthetic=True,trial=doc,analysis=out)).decode())
        return
    faults=0
    def reject(obj,key,val,test):
        nonlocal faults
        prev=obj[key]
        try:
            obj[key]=val
            try:test()
            except (ValueError,AssertionError,TypeError,KeyError,IndexError):faults+=1
            else:raise RuntimeError('unexpected pass '+str(key))
        finally:obj[key]=prev
    for obj in [a.controls()[1]['machine']]:
        q=obj['record']
        for line in q['steps']:
            if len(line)!=7:continue
            for k in (1,4):reject(line,k,(line[k]+4)%(4*(q['registers']//4)),lambda:flow67.verify(q))
    need(faults==512,'static producer fault coverage')
    for r in doc['rows']:
        for key,val in [('grid',0),('boundaries',False),('event_ns',r['wall_ns']+10**6),
             ('errors',1),('launches',5),('with_checks_ns',0),('count',True),('warps',3)]:
            reject(r,key,val,lambda:a.validate_rows(doc['rows'],p))
    need(faults==4160,'row faults')
    for k in ('q0','repeat','unified','dynamic'):
        for n in (0,2,13,True):reject(doc['device_capacity'],k,n,lambda:a.capacity(doc,b))
    for k in ('1','2','4','8'):
        for n in (0,55,True):reject(doc['dynamic_capacity'],k,n,lambda:a.capacity(doc,b))
    for r in doc['rows']:
        d=r['markers']
        def check():m.validate(d,r['grid'],True,r['event_ns'],r['wall_ns'])
        if d:
            for k,v in [('span_ns',0),('changed',1),('entry',[]),('exit',[[1,170]]),('groups',[])]:
                reject(d,k,v,check)
            for k,v in [(0,0),(1,171),(2,[1,2,1]),(3,[0,0,-1]),(4,[0,1,2]),(5,[2,3,4]),(6,5)]:
                reject(d['groups'][0],k,v,check)
    def test():a.review(doc)
    for key,value in [('complete',False),('final_inputs',doc['final_inputs'][:-1]),('program',{}),
                      ('rows',doc['rows'][:-1]),('client_checks',doc['client_checks'][1:]),
                      ('checkpoints',doc['checkpoints'][:-1]),('after_release',False)]:reject(doc,key,value,test)
    for key,value in [('C',63),('util',101),('W',0),('enforced',399),('flags',8),('delta_mJ',0)]:
        reject(doc['samples'][27],key,value,test)
    need(faults==6025,'all negative controls')
    print('Synthetic capture.',faults,'corruptions rejected.')

def buffers():
    import numpy as np
    def reject(fn):
        try:fn()
        except ValueError:return 1
        raise RuntimeError('missed corruption')
    rng=np.random.default_rng(172069)
    passed=faults=0
    for w in s.SIZE:
        k=48//w
        grid=8160//w
        buf=np.full(m.LENGTH,0x96,'u1')
        def take():
            d=m.condense(np,buf,grid,True)
            m.validate(d,grid,True,155000000,155000000)
            return d
        need(m.condense(np,buf,grid,False) is None,'clean')
        faults+=reject(take)
        for more in (0,1):
            sizes=[k+more]+[k]*168+[k-more]
            x=buf[m.GUARD:m.GUARD+grid*32].view('<u4').reshape(grid,2,4)
            idx=rng.permutation(170)*3
            x[:,:,2]=np.repeat(idx,sizes)[:,None]
            x[:,:,3]=(np.arange(2*grid)^m.COOKIE).reshape(grid,2)
            ref=np.concatenate([np.arange(h,dtype='<u8') for h in sizes])*int(120000000//k)
            unit=int(120000000//k)
            for shift in [2**32-unit//2,2**63+2**32-5]:
                dt=ref[:,None]+np.array([0,unit],dtype='<u8')+np.uint64(shift)
                x[:,:,0]=dt&0xffffffff;x[:,:,1]=dt>>32
                d=take()
                need(d['span_ns']==unit*(k+more) and d['changed']==0,'rollover')
                o=m.outcome(d,w)
                need(o['extra']==o['above']==more and o['last_maximum'] and
                     o['last_excess']==bool(more) and o['spread_ns']==unit*more,'diagnosis')
                passed+=1
                x[0,1,2]=idx[10]
                d=take()
                need(d['changed']==1 and m.outcome(d,w) is None and not d['groups'],'migration')
                x[0,1,2]=idx[0]
                x[:,:,:]=x[rng.permutation(grid)]
                x[:,:,3]=(np.arange(2*grid)^m.COOKIE).reshape(grid,2)
                need(m.outcome(take(),w)==o,'order')
                x[:,:,2]=np.repeat(idx,sizes)[:,None]
            for j in (0,m.GUARD-1,m.GUARD+12,m.GUARD+grid*32-1,m.GUARD+grid*32,m.LENGTH-1):
                buf[j]^=1
                faults+=reject(take)
                buf[j]^=1
            x[0,0,2]=0xffffffff
            faults+=reject(take)
            x[0,0,2]=idx[0]
            x[0,1,:2]=x[0,0,:2]
            faults+=reject(take)
            faults+=reject(lambda:m.condense(np,buf,grid,False))
    need(passed==16 and faults==76,'buffer test count')
    print('CPU trace checks',passed,faults)
if __name__=='__main__':
    if sys.argv[1:]==['--buffers']:buffers()
    else:stress()
