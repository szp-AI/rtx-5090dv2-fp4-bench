"""Offline schedule, clock, simulated device replay and negative controls."""
from pathlib import Path
from copy import deepcopy
import sys,ctypes as ct
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import trial as t
from six import need
import oracle


def synthetic(root,arms,gain=0):
    entries=list(t.plan())
    sk=dict(**t.header(root,arms),device_capacity=dict(t.CAP),rows=[],samples=[],rechecks=[],
            checkpoints=[],seen=True,final_check=True,after_release=True,complete=True)
    tick=0
    sample=-10**9
    def guard(force=False):
        nonlocal tick,sample
        tick+=1000
        due=force or tick-sample>=205000000
        k=len(sk['samples'])
        sk['checkpoints'].append([tick,k if due else -1])
        if not due:
            return
        sample=tick
        sk['samples'].append(dict(W=40.0 if k<12 else 395.0,limit=400.,enforced=400.,C=51,
                util=1 if k<12 else 99,clock=2805,flags=4,external=0.,compute=0.,new_mixed=0,
                retry_bad=0, start_ns=tick,e0_ns=tick+100,e1_ns=tick+120,sample_ns=tick+2000,
                delta_mJ=k*75000))
        tick+=2000
    for _ in range(12):
        tick+=10**9
        guard(True)
    guard(True)
    for i,(phase,n,side,pair,rot,pos,tag) in enumerate(entries):
        history=sum((u[-1]=='linear')*(1<<j) for j,u in enumerate(entries[i-2:i]))
        ns=31_000_000+125_000*((n+side+pos+3*history)%7)-gain*(tag=='linear')
        tick+=500
        start=tick
        guard()
        begin=tick+5
        tick=end=begin+ns
        guard()
        tick+=2_000_000
        sk['rows'].append(dict(phase=phase,index=n,side=side,pair=pair,rotation=rot,position=pos,tag=tag,
            count=1,words=t.WORDS,errors=0,boundaries=True,include_start=start,begin_ns=begin,
            end_ns=end,checked_ns=tick,event_ns=ns,raw_event_ms=ns/1e6,inner_ns=ns-200,wall_ns=ns))
    guard(True)
    guard(True)
    sk['end_ns']=tick+50
    return sk


def test_dispatch(arms):
    class Dummy:
        def __init__(self):
            self.arms=arms
            self.fs={tag:object() for tag in arms}
        def cu(self,k,*args):
            if k=='cuEventElapsedTime':
                ct.cast(args[0],ct.POINTER(ct.c_float))[0]=31.
        def run(self,phase,n,side,tag,count):
            g=arms[tag]
            self.cu('cuLaunchKernel',self.fs[tag],g['grid'],1,1,g['nt'],1,1,0,None,None,None)
            self.cu('cuStreamSynchronize',None)
            time=ct.c_float()
            self.cu('cuEventElapsedTime',ct.byref(time),None,None)
            return dict(tag=tag,phase=phase)
    w=Dummy()
    with patch.object(t,'clock',side_effect=range(0,10_000_000_000,30_000_000)):
        for spec in list(t.plan())[:8]:
            row=t.row(w,spec)
            need(row['raw_event_ms']==31. and row['inner_ns']==30_000_000,'dispatch')
    need(w.cu==Dummy.cu.__get__(w),'restore')


def test(root):
    arms=t.pick(root)
    test_dispatch(arms)
    oracle.mapping()
    doc=synthetic(root,arms)
    def check(d):
        return t.review_doc(root,arms,d)
    for gain in (0,1250000,-1250000):
        report=check(synthetic(root,arms,gain))
        need(report['status']=='SCREEN_ONLY' and not report['qualification'],'scope')
        need(len(report['records'])==24,'groups')
        for v in report['records']:
            result=v['linear_over_control']
            need((result>1)-(result<1)==(gain>0)-(gain<0),'wrong direction or positional bias')
    for key,val in [('errors',1),('count',True),('words',t.WORDS-1),('raw_event_ms',1e-6),
                    ('inner_ns',0),('boundaries',False),('index',17),('tag','bad'),('rotation',10)]:
        d=deepcopy(doc)
        d['rows'][35][key]=val
        try:
            check(d)
        except ValueError:
            continue
        raise AssertionError(key)
    for key in ('checkpoints','rows','samples'):
        d=deepcopy(doc)
        d[key].pop(19)
        try:
            check(d)
        except (ValueError,IndexError):
            continue
        raise AssertionError(key)
    for fault in ('capacity','energy','unit'):
        d=deepcopy(doc)
        if fault=='energy':
            for p in d['samples']:
                p['delta_mJ']=0
        elif fault=='capacity':
            d['device_capacity']['linear']=3
        else:
            r=d['rows'][23]
            # Preserve both monitor brackets but make the event disagree with host time.
            r.update(event_ns=125000,raw_event_ms=.125)
        res=check(d)
        need(res['status']=='INCONCLUSIVE' and all('TOPS' not in r for r in res['records']),'fail closed')
    print('CPU: 968 synthetic launches, 768 scored, 24 groups, 3 speed cases, 12 rejected, 3 inconclusive')


if __name__=='__main__':
    test(Path(sys.argv[1]).resolve())
