"""Synthetic checks, including changing values at both sides of every output."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check67 as a,trial67 as t,flow67
from design67 import WORDS,LABELS,config,need,STRIDE,encoded
def fixture():
    p,c,b=a.controls()
    copy=[x[:2] for x in c['packed']]
    doc=dict(program=a.program(),references=a.PINS,complete=True,
        device_capacity=dict(q0=3,unified=3,repeat=4),uploads=copy,final_inputs=[v[:] for v in copy],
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
        _,num,grid,trips=config(tag)
        wall=(122 if tag!='loop' else 119)*10**6 if index else 340000
        poll(pos+120);poll(pos+50000+wall)
        doc['rows'].append(dict(phase=phase,index=index,side=side,pos=j,tag=tag,count=4,
          launches=num,grid=grid,trips=trips,include_start=pos,begin_ns=pos+45000,end_ns=pos+45000+wall,
          checked_ns=pos+wall+6500000,wall_ns=wall,event_ns=wall-1100,with_checks_ns=wall+6500000,
          words=4*WORDS,errors=0,boundaries=True))
        pos+=wall+7*10**6
    poll(pos,True);poll(pos+10**7,True)
    doc['end_ns']=pos+2*10**7
    return doc,p,c,b
def stress():
    doc,p,c,b=fixture()
    out=a.review(doc)
    need(out['nominated']==['loop'] and out['duration_verdict'] is None and out['timing_eligible'],'positive control')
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
    for obj in json_source().values():
        q=obj['trace']
        for line in q['steps']:
            if len(line)!=7:continue
            for k in (1,4):reject(line,k,(line[k]+4)%(4*(q['registers']//4)),lambda:flow67.verify(q))
    need(faults==1536,'static producer fault coverage')
    for r in doc['rows']:
        for key,val in [('grid',0),('boundaries',False),('event_ns',r['wall_ns']+10**6),
             ('errors',1),('launches',5),('with_checks_ns',0),('count',True)]:
            reject(r,key,val,lambda:a.validate_rows(doc['rows'],p))
    need(faults==2936,'row faults')
    for k in ('q0','repeat','unified'):
        for n in (0,2,5,True):reject(doc['device_capacity'],k,n,lambda:a.caps(doc['device_capacity'],b))
    def test():a.review(doc)
    for key,value in [('complete',False),('final_inputs',doc['final_inputs'][:-1]),('program',{}),
                      ('rows',doc['rows'][:-1]),('client_checks',doc['client_checks'][1:]),
                      ('checkpoints',doc['checkpoints'][:-1]),('after_release',False)]:reject(doc,key,value,test)
    for key,value in [('C',63),('util',101),('W',0),('enforced',399),('flags',8),('delta_mJ',0)]:
        reject(doc['samples'][27],key,value,test)
    need(faults==2961,'all negative controls')
    print('Synthetic capture.',faults,'corruptions rejected.')
def json_source():
    from design67 import HOME
    return json.loads((HOME/'images67.json').read_bytes())['backedges']
def buffers():
    # Optional local check for the exact strided NumPy view. No CUDA initialization.
    import numpy as np
    from types import SimpleNamespace
    m=t.Experiment.__new__(t.Experiment);m.u=SimpleNamespace(PAD=16384);m.np=np
    m.actual=np.full((4,STRIDE),0x96,'u1')
    m.output=m.actual[:,16384:-16384].view('<u4').reshape(4,WORDS)
    need(np.shares_memory(m.output,m.actual) and m.output.strides==(STRIDE,4),'stride')
    m.expected=[np.arange(4*WORDS,dtype='<u4').reshape(4,WORDS)]
    m.output[:]=m.expected[0];m.compare(0)
    failed=0
    for i in range(4):
        for pos in (0,16383,16384,STRIDE-16385,STRIDE-16384,STRIDE-1):
            m.actual[i,pos]^=1
            try:m.compare(0)
            except ValueError:failed+=1
            m.actual[i,pos]^=1
    need(failed==24,'guard corruption count');m.compare(0)
    print('Host-only buffer checks',failed)
if __name__=='__main__':
    if sys.argv[1:]==['--buffers']:buffers()
    else:stress()
