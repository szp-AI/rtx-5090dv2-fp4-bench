"""In-memory simulations and bounded offline receipt checks. No device access."""
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
import argparse,ctypes as ct,sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import trial as t
import replay as run
from trial import need,S


def reject(f):
    try:f()
    except (ValueError,IndexError,KeyError):return
    raise AssertionError('mutation passed')


def exercise(item,fault=None):
    run=object.__new__(t.Run)
    mode,idx,swap,_,_,mask,count=item
    n=1 if mode=='layout' else 8192
    run.w=SimpleNamespace(t0=0,guard=lambda:None)
    run.a,run.b,run.stream,run.fn=object(),object(),object(),object()
    run.dst=t.U(2**34+123456)
    run.read=np.empty(t.SIZE,'u1')
    gold=np.arange(t.WORDS,dtype='<u4')
    run.buffers=[None]*3
    run.buffers[idx]=([t.U(321),t.U(654)],gold,n)
    tick=sent=read=0
    seq=[]
    def cu(name,*args):
        nonlocal sent,read,tick
        seq.append(name)
        if name=='cuMemsetD8Async':
            need(args[0] is run.dst and args[1]==0x96 and args[2].value==count*t.SIZE and
                 args[3] is run.stream,'bounded clear')
            tick+=2000000
        elif name=='cuLaunchKernel':
            need(args[:9]==(run.fn,2040,1,1,256,1,1,0,run.stream) and args[10] is None,'ABI')
            vec=args[9]
            need([kind.from_address(p).value for kind,p in zip([t.U]*3+[t.J]*3,vec,strict=True)]
                 ==[321,654,run.dst.value+sent*t.SIZE+t.PAD,n,mask,swap],'dispatch')
            tick+=30000000
            sent+=1
        elif name=='cuEventRecord':
            need(args==(run.b if sent else run.a,run.stream),'record')
        elif name=='cuStreamSynchronize':
            need(args==(run.stream,),'sync')
        elif name=='cuEventElapsedTime':
            need(args[1:]==(run.a,run.b),'events')
            ct.cast(args[0],ct.POINTER(t.F))[0]=float(30*count)
        elif name=='cuMemcpyDtoH_v2':
            h=run.read
            need(args[0].value==h.ctypes.data and args[1].value==run.dst.value+read*t.SIZE and
                 args[2].value==t.SIZE and sent==count,'transfer')
            h.fill(0x96)
            h[t.PAD:-t.PAD].view('<u4')[:]=gold
            if read==count-1 and fault is not None:h[fault]^=1
            tick+=1000000
            read+=1
        else:
            raise AssertionError(name)
    run.cu=cu
    with patch.object(t,'clock',lambda:tick):
        r=run.step(item)
    need(seq==['cuMemsetD8Async','cuStreamSynchronize','cuEventRecord']+['cuLaunchKernel']*count+
         ['cuEventRecord','cuStreamSynchronize','cuEventElapsedTime']+['cuMemcpyDtoH_v2']*count,'calls')
    need(r['words']==count*t.WORDS and sent==read==count and
         r['event_ns']==r['wall_ns']==r['inner_ns']==30000000*count,'slots')


def fixture(header,effect,carry=None,legacy=False):
    d=dict(header,simulation=True,fixture_only=True,capacity=2,complete=True,seen=True,
           final_check=True,after_release=True,rows=[],samples=[],checkpoints=[],rechecks=[])
    tick=0
    prev=-S
    def guard(force=False):
        nonlocal tick,prev
        tick+=1000
        due=force or tick-prev>=205000000
        j=len(d['samples'])
        d['checkpoints'].append([tick,j if due else -1])
        if not due:return
        power=60 if j<12 else 380
        energy=0 if not j else d['samples'][-1]['delta_mJ']+power*(tick-prev)//1000000
        d['samples'].append(dict(W=power,limit=400.,enforced=400.,C=51,util=2 if j<12 else 99,
            clock=2850,flags=4,external=1.,compute=0.,new_mixed=0,retry_bad=0,start_ns=tick,
            e0_ns=tick+100,e1_ns=tick+120,sample_ns=tick+2000,delta_mJ=energy))
        prev=tick
        tick+=2000
    for _ in range(12):
        tick+=S
        guard(True)
    guard(True)
    previous=None
    for item in t.schedule():
        phase,idx,swap,row,pos,mask,count=item
        if legacy and phase=='prime':continue
        tick+=100
        start=tick
        guard()
        a=tick+1000
        delay=120+pos+row+idx+swap+15*(mask&1)+14*bool(mask&16)+13*bool(mask&32)
        if carry is not None and previous in carry:delay+=4
        previous=mask
        if effect and mask in (17,33):
            w=4 if mask==17 else 5
            # A separately recoverable warp effect and tile effect per four shots.
            delay+=8*(w==4)+4*(t.c.owned(w,swap)==4)
        b=tick=a+delay*1000000
        guard()
        tick+=4000000
        d['rows'].append(dict(zip(t.KEYS,item),include_start=start,begin_ns=a,end_ns=b,submitted_ns=a+2000,
            checked_ns=tick,event_ns=b-a,wall_ns=b-a,inner_ns=b-a-2000,words=t.WORDS*count,errors=0,
            boundaries=True,ms=float(delay)))
    guard(True)
    guard(True)
    d['end_ns']=tick+1000
    return d


def check(root):
    _,real=t.setup(root)
    header=dict(real,simulation=True,fixture_only=True)
    for effect in (False,True):
        doc=fixture(header,effect)
        out=t.audit(doc,header)
        need(len(out['contrasts'])==8 and out['simulation'] and out['qualification'] is None,'scope')
        for z in out['contrasts']:
            w=z['second_warp']
            same=(w==4) != bool(z['swap'])
            target=(2*(w==4)+int(same))*effect
            need(not z['issues'] and list(z['interaction_ms'].values())==[target]*3,'interaction')
    for carry,old in [({1},1/6),({17,33},-1/6)]:
        before=fixture(header,False,carry,True)
        after=fixture(header,False,carry)
        reject(lambda:t.audit(before,header))
        for record,expected in ((t.summarize(before['rows']),old),(t.audit(after,header)['contrasts'],0)):
            need(all(set(r['interaction_ms'].values())=={expected} for r in record),'carryover')
    reject(lambda:t.audit(doc,real))
    for k,bad in [('position',8),('index',3),('count',1),('tag',5),('errors',1),('words',1),
                  ('mask',2),('swap',True),('boundaries',False),('ms',float('nan')),('inner_ns',1)]:
        x=deepcopy(doc)
        x['rows'][55][k]=bad
        reject(lambda:t.audit(x,header))
    for k in ['capacity','counter','heat','load','order','clock','partial','image','config','sensor']:
        x=deepcopy(doc)
        if k=='capacity':x['capacity']=3
        elif k=='counter':
            for s in x['samples']:s['delta_mJ']=0
        elif k=='heat':x['samples'][24]['C']=63
        elif k=='load':x['samples'][24]['compute']=1.
        elif k=='order':x['rows'][52],x['rows'][53]=x['rows'][53],x['rows'][52]
        elif k=='clock':x['rows'][52].update(ms=2.,event_ns=2000000)
        elif k=='partial':x['rows'].pop()
        elif k=='image':x['cubin']=''
        elif k=='config':x['samples'][20]['enforced']=410
        else:x['samples'].pop(20)
        reject(lambda:t.audit(x,header))
    # Simulate outer-only latency. Keep the original inner time just below wall
    # except in one arm. A reversal on that inner interval must hide the result.
    x=deepcopy(doc)
    for r in x['rows'][24:]:
        if r['mask']==17:
            r['submitted_ns']+=30000000
            r['inner_ns']-=30000000
    report=t.audit(x,header)
    need(all((r['interaction_ms'] is None)==(r['second_warp']==4) for r in report['contrasts']),'conflict')
    x=fixture(header,False)
    # Only change the event duration. Keep the two other interaction terms at zero.
    for r in x['rows'][24:]:
        if r['mask'] in (17,33):
            r['ms']-=4
            r['event_ns']-=4000000
    need(all(r['interaction_ms'] is None and 'interaction direction' in r['issues']
             for r in t.audit(x,header)['contrasts']),'zero contrast')
    item=next(x for x in t.schedule() if x[0]=='score' and x[2]==1 and x[5]==33)
    exercise(item)
    # Exercise every dispatch with small simulated buffers, including guard faults.
    with patch.object(t,'WORDS',1024),patch.object(t,'SIZE',4096+2*t.PAD):
        for x in t.schedule():exercise(x)
        for p in (t.PAD-1,-t.PAD-1,-t.PAD):reject(lambda:exercise(item,p))
    print('Simulated 192 batches, 8 contrasts, 25 faults and 2 unprimed histories rejected. Clock conflict withheld.')


def receipts(root):
    values=run.read(root)
    rep=run.report(values)
    for k in ('wall','event'):
        cases=[v[k]['q5'] for v in rep['summary'].values()]
        need(sum(v['blocks'] for v in cases)==sum(v['raw_gt_415'] for v in cases)==307
             and not sum(v['norm_gt_415'] for v in cases),'units')
        need(all(x[k]<.415 for v in rep['counted'] for x in v['samples']),'hardware counters')
        need(all(row[k]['curvature_ms']['conservative_min']>0 for row in rep['mixed'].values()),'bounds')
    for key in ['binding','reading','clock','warm','work','capture']:
        x=deepcopy(values)
        if key=='binding':x['q']['rows'][0]['binding_sha256']=''
        elif key=='reading':x['long_1_q5']['readback']['errors'][0]=1
        elif key=='clock':x['long_0_q5']['blocks'][-1][1]+=1
        elif key=='warm':x['long_0_q16']['warm_batches']-=1
        elif key=='work':x['q']['rows'][0]['work']['ops']+=1
        else:x['waves']['ranges']['tensor']['raw'][1]['counters'][-1]+=1
        reject(lambda:run.report(x))
    print('R38 replay verified, six mutated inputs rejected.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    root=parser.parse_args().root.resolve()
    receipts(root)
    check(root)
