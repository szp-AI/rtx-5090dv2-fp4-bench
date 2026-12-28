"""CPU-only transport and schedule regressions. No CUDA API is called."""
from pathlib import Path
from copy import deepcopy
from unittest.mock import patch
from types import SimpleNamespace
import argparse,ctypes as ct,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import trial as t
from trial import need,S


def reject(f):
    try:
        f()
    except (KeyError,ValueError,IndexError):
        return
    raise AssertionError('invalid receipt accepted')


def transport(fault=''):
    # Exercise the actual run method on one full batch, validating every ABI
    # argument and every readback slot. Simulate the drivers by name only.
    item=next(x for x in t.plan() if x[0]=='score' and x[4]=='d9')
    runner=object.__new__(t.Work)
    tick=0
    runner.w=SimpleNamespace(t0=0,guard=lambda:None)
    runner.fs={'d9':object()}
    runner.stream,runner.begin,runner.stop=object(),object(),object()
    runner.out=t.U(123456)
    runner.buf=np.empty(t.STRIDE,'u1')
    gold=np.arange(t.WORDS,dtype='<i4')
    runner.inputs=[(t.U(8521),{8192:gold})]
    sent=read=0
    events=[]
    calls=[]
    def cu(op,*v):
        nonlocal tick,sent,read
        calls.append(op)
        if op=='cuMemsetD8Async':
            tick+=50000
            need(v[:2]==(runner.out,0x96) and v[2].value==t.STRIDE*t.SHOTS and
                 v[3] is runner.stream,'clear')
        elif op=='cuLaunchKernel':
            need(v[:9]==(runner.fs['d9'],170,1,1,512,1,1,0,runner.stream) and
                 len(v[9])==3 and v[10] is None and events==[runner.begin],'launch')
            x,y,n=v[9]
            need(t.U.from_address(x).value==8521 and
                 t.U.from_address(y).value==runner.out.value+sent*t.STRIDE+t.PAD and
                 t.J.from_address(n).value==8192,'kernel parameters')
            sent+=1
            tick+=5000000
        elif op=='cuEventRecord':
            need(v[1]==runner.stream,'stream')
            events.append(v[0])
        elif op=='cuStreamSynchronize':
            need(v==(runner.stream,),'sync')
        elif op=='cuEventElapsedTime':
            need(events==list(v[1:])==[runner.begin,runner.stop] and sent==t.SHOTS,'events')
            ct.cast(v[0],ct.POINTER(t.F))[0]=40.
        elif op=='cuMemcpyDtoH_v2':
            a=runner.buf
            need(v[0].value==a.ctypes.data and v[1].value==runner.out.value+read*t.STRIDE
                 and v[2].value==t.STRIDE and sent==t.SHOTS,'readback')
            a.fill(0x96)
            a[t.PAD:-t.PAD].view('<i4')[:]=gold
            if read==t.SHOTS-1 and fault:
                a[{'prefix':t.PAD-1,'suffix':-t.PAD,'result':-t.PAD-1}[fault]]^=1
            read+=1
            tick+=1000000
        else:
            raise AssertionError(op)
    runner.cu=cu
    with patch.object(t,'clock',lambda:tick):
        v=runner.run(item)
    need(calls==['cuMemsetD8Async','cuStreamSynchronize','cuEventRecord']+
         ['cuLaunchKernel']*t.SHOTS+['cuEventRecord','cuStreamSynchronize','cuEventElapsedTime']+
         ['cuMemcpyDtoH_v2']*t.SHOTS,'operation sequence')
    need(read==sent==t.SHOTS and v['words']==t.WORDS*sent and
         v['wall_ns']==v['event_ns']==40000000 and
         v['include_start']<v['begin_ns']<v['end_ns']<v['checked_ns']==tick,'batch')


def fixture(header,effect=False):
    d=dict(header,synthetic=True,simulation_only=True,complete=True,device_capacity=dict.fromkeys(t.TAGS,1),
           rows=[],seen=True,final_check=True,after_release=True,
           samples=[],checkpoints=[],rechecks=[])
    tick=0
    sample=-S
    def guard(force=False):
        nonlocal tick,sample
        tick+=1000
        due=force or tick-sample>=205000000
        j=len(d['samples'])
        d['checkpoints'].append([tick,j if due else -1])
        if not due:
            return
        sample=tick
        d['samples'].append(dict(W=40 if j<12 else 355,limit=400.,enforced=400.,C=49,
            util=2 if j<12 else 99,clock=2850,flags=4,external=1.,compute=0.,new_mixed=0,
            retry_bad=0,start_ns=tick,e0_ns=tick+100,e1_ns=tick+120,sample_ns=tick+2000,
            delta_mJ=(tick-d['samples'][0]['start_ns'])*355//1000000 if j else 0))
        tick+=2000
    for _ in range(12):
        tick+=S
        guard(True)
    guard(True)
    for mode,i,row,pos,tag,n,num in t.plan():
        tick+=100
        start=tick
        guard()
        a=tick+1000
        # A nuisance delay depending on position, row and input. A known
        # injected effect belongs only to d9 and only in the second scenario.
        delay=40+i+pos+row-3*int(tag=='d9' and effect)
        b=tick=a+delay*1000000
        guard()
        tick+=4000000
        d['rows'].append(dict(phase=mode,index=i,row=row,position=pos,tag=tag,repeat=n,count=num,
            include_start=start,begin_ns=a,end_ns=b,checked_ns=tick,event_ns=b-a,wall_ns=b-a,
            ms=float(delay),words=t.WORDS*num,errors=0,boundaries=True))
    guard(True)
    guard(True)
    d['end_ns']=tick+50
    return d


def run(root):
    _,_,real=t.setup(root)
    header=dict(real,synthetic=True,simulation_only=True)
    for effect in (False,True):
        doc=fixture(header,effect)
        out=t.audit(doc,header)
        need(out['qualified'] is None and out['kind']=='simulation' and len(out['comparisons'])==18,'scope')
        for r in out['comparisons']:
            for k,x in r['speed_ratio'].items():
                if effect and r['target']=='d9':
                    need(x>1,'injected effect')
                    if k!='with_checks':
                        need(x==(490+10*r['index'])/(460+10*r['index']),'exact ratio')
                elif k!='with_checks':
                    need(x==1,'position bias')
    reject(lambda:t.audit(doc,real))
    mislabeled=fixture(real)
    reject(lambda:t.audit(mislabeled,real))
    mislabeled['synthetic']=False
    reject(lambda:t.audit(mislabeled,real))
    wrong=deepcopy(doc)
    wrong['rows'][80]['checked_ns']=wrong['rows'][80]['end_ns']
    reject(lambda:t.audit(wrong,header))
    wrong=deepcopy(doc)
    wrong['rows'][80]['passed']=True
    reject(lambda:t.audit(wrong,header))
    wrong=deepcopy(doc)
    wrong['throughput']=1000000
    reject(lambda:t.audit(wrong,header))
    # Inject opposing sub-percent changes without violating the per-row envelope.
    conflict=fixture(header,False)
    for r in conflict['rows'][20:]:
        if r['tag']=='u9':
            r['ms']-=.125
            r['event_ns']-=125000
            r['begin_ns']-=500
            r['wall_ns']+=500
    hidden=[v for v in t.audit(conflict,header)['comparisons'] if v['baseline']=='u9']
    need(len(hidden)==2 and all(v['speed_ratio'] is None and v['wall_wins_of_10'] is None
                                 and v['status']=='inconclusive' for v in hidden),'opposed clocks')
    for field,value in [('position',42),('tag','eq'),('words',8),('errors',1),('boundaries',False),
                        ('count',True),('repeat',1),('ms',float('nan')),('index',5)]:
        bad=deepcopy(doc)
        bad['rows'][91][field]=value
        reject(lambda:t.audit(bad,header))
    for fault in ('capacity','clock','flags','heat','load','limit','incomplete','partial','missing',
                  'image','clocks','counter'):
        bad=deepcopy(doc)
        if fault=='capacity':
            bad['device_capacity']['d10']=2
        elif fault=='clock':
            bad['rows'][91].update(ms=1.,event_ns=1000000)
        elif fault in ('heat','flags','load','limit'):
            key,z={'heat':('C',63),'flags':('flags',8),'load':('compute',1),'limit':('limit',401)}[fault]
            bad['samples'][-4][key]=z
        elif fault=='incomplete':
            bad['complete']=False
        elif fault=='partial':
            bad['rows'].pop()
        elif fault=='missing':
            bad['samples'].pop(-4)
        elif fault=='image':
            bad['images']['d8']=bad['images']['u8']
        elif fault=='clocks':
            for r in bad['rows']:
                if r['phase']=='score' and r['tag']=='u9':
                    r.update(ms=r['ms']-8,event_ns=r['event_ns']-8000000)
        elif fault=='counter':
            for s in bad['samples']:
                s['delta_mJ']=0
        reject(lambda:t.audit(bad,header))
    transport()
    for fault in ('prefix','result','suffix'):
        reject(lambda:transport(fault))
    print('CPU simulation passed, 220 batches, 18 contrasts, 30 faulty cases rejected, small conflicts withheld.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release',type=Path)
    run(parser.parse_args().release.resolve())
