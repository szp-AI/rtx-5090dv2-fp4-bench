"""CPU-only design, fake clock and fault cases. No accelerator or performance output."""
from pathlib import Path
from copy import deepcopy
import argparse
import ctypes as ct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import trial as t
from trial import need


def fixture(k,header,gain,late=False):
    d=dict(**header,complete=True,device_capacity=dict.fromkeys(t.TAGS,3),
           session=k,rows=[],seen=True,final_check=True,after_release=True,
           samples=[],checkpoints=[],rechecks=[])
    tick=0
    sample=-t.S
    mj=0
    power=40
    def guard(force=False):
        nonlocal tick,sample,mj
        tick+=1000
        due=force or tick-sample>=205000000
        j=len(d['samples'])
        d['checkpoints'].append([tick,j if due else -1])
        if not due:
            return
        if j:
            mj+=power*(tick-sample)//1000000
        sample=tick
        d['samples'].append(dict(W=power,limit=400.,enforced=400.,C=49,
            util=2 if j<12 else 99,clock=2850,flags=4,external=1.,compute=0.,new_mixed=0,
            retry_bad=0,start_ns=tick,e0_ns=tick+100,e1_ns=tick+120,sample_ns=tick+2000,
            delta_mJ=mj))
        tick+=2000
    for _ in range(12):
        tick+=t.S
        guard(True)
    guard(True)
    for j,(phase,index,side,tag,count) in enumerate(t.plan(k)):
        if j==8 and late:
            tick+=44000000000
        pos=(j-8)//t.BATCHES%4
        power=392+pos-10*int(tag[3]=='2' and gain)
        tick+=100
        first=tick
        guard()
        begin=tick+50
        ms=124+pos*index-3*int(tag[1]=='c' and gain)
        end=tick=begin+ms*1000000
        guard()
        tick+=4000000
        d['rows'].append(dict(index=index,side=side,phase=phase,tag=tag,count=count,words=t.WORDS*count,
             errors=0,boundaries=True,include_start=first,begin_ns=begin,end_ns=end,checked_ns=tick,
             wall_ns=end-begin,event_ns=end-begin,ms=float(ms)))
    guard(True)
    guard(True)
    d['end_ns']=tick+50
    return d


def reject(f):
    try:
        f()
    except (ValueError,KeyError,IndexError):
        return
    raise AssertionError('invalid record accepted')


def main(root):
    arms,header=t.context(root)
    header=dict(header,synthetic=True)
    class Sim:
        def __init__(self):
            self.fs={k:object() for k in arms}
        def cu(self,op,*args):
            if op=='cuEventElapsedTime':
                ct.cast(args[0],ct.POINTER(ct.c_float))[0]=124.
        def run(self,phase,index,side,tag,count):
            for _ in range(count):
                self.cu('cuLaunchKernel',self.fs[tag],510,1,1,128,1,1,0,None,None,None)
            self.cu('cuEventElapsedTime',ct.byref(ct.c_float()),None,None)
            return dict(count=count)
    w=Sim()
    for item in t.plan(0):
        need(t.launch(w,item)==dict(count=item[-1],ms=124.),'fake dispatch')
    for gain in (False,True):
        docs=[fixture(k,header,gain) for k in range(4)]
        report=t.compare(docs,header)
        need(len(report['comparisons'])==8 and len(report['windows'])==32 and
             report['status']=='simulation' and report['qualification'] is None,'scope')
        for v in report['comparisons']:
            order=v['contrast'].startswith('order')
            need((v['speed_ratio']['event_ns']>1)==(gain and order),'order effect')
            need((v['power_ratio']['reading_W']<1)==(gain and not order),'power effect')
            if not gain:
                need(v['speed_ratio']['wall_ns']==v['power_ratio']['reading_W']==1,'position bias')
    reject(lambda:t.compare([docs[0]]*4,header))
    reject(lambda:t.compare(docs,dict(header,synthetic=False)))
    for key,val in (('tag','bad'),('words',0),('index',5),('count',True),('errors',1),
                    ('event_ns',1),('ms',float('nan')),('boundaries',False)):
        x=deepcopy(docs[0])
        x['rows'][65][key]=val
        reject(lambda:t.audit(x,header))
    for fault in ('capacity','power','energy','sample','order','partial','incomplete','small_clock','meter_bias'):
        x=deepcopy(docs[0])
        if fault=='capacity':
            x['device_capacity']['qc34']=4
        elif fault in ('power','energy'):
            for s in x['samples']:
                s['W' if fault=='power' else 'delta_mJ']=0
        elif fault=='sample':
            x['samples'].pop(30)
        elif fault=='order':
            x['rows'][45],x['rows'][120]=x['rows'][120],x['rows'][45]
        elif fault=='partial':
            x['rows'].pop()
        elif fault=='small_clock':
            x['rows'][65].update(ms=2.,event_ns=2000000)
        elif fault=='meter_bias':
            for s in x['samples']:
                s['delta_mJ']=s['delta_mJ']*8//10
        else:
            x['complete']=False
        reject(lambda:t.audit(x,header))
    x=deepcopy(docs)
    for d in x:
        for r in d['rows']:
            if r['phase']=='score' and r['tag']=='qr34':
                r.update(ms=110.,event_ns=110000000)
    reject(lambda:t.compare(x,header))
    late=fixture(0,header,False,True)
    need(late['end_ns']<120*t.S and late['rows'][-1]['include_start']>=100*t.S,'late fixture')
    reject(lambda:t.audit(late,header))
    print('Synthetic: 4 sessions, 32 windows, 8 input contrasts, 21 faults rejected')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release',type=Path)
    cli.add_argument('--validation-dir',type=Path,default=t.f.DEFAULT)
    a=cli.parse_args()
    t.f.setup(a.validation_dir.resolve())
    main(a.release.resolve())
