"""Synthetic telemetry tests only. No device, manifests or production logs."""
from itertools import combinations
from pathlib import Path
import json
import subprocess
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import stream_review as review
import stream_meter as meter
import test_serial as fixture
from stream_protocol import NS,need


def node(code,data):
    program="""const {covered,progress}=require('./stream_exact.cjs');
    const data=JSON.parse(require('node:fs').readFileSync(0,'utf8'));"""+code
    return json.loads(subprocess.check_output(['node','-e',program],cwd=HERE,
                      input=json.dumps(data,separators=(',',':')).encode(),timeout=60))


def sweep():
    # All endpoints are integers. Test every endpoint and every open cell.
    cases=[]
    for size in range(1,10):
        for width in range(1,size+1):
            for k in range(size+2):
                for ticks in combinations(range(size+1),k):
                    for spans in (list(zip(ticks,ticks)),list(zip(ticks,ticks[1:]))):
                        cases.append((spans,size,width))
    expected=[all(any(2*a>=x and 2*b<=x+2*w for a,b in spans)
                  for x in range(2*(size-w)+1)) for spans,size,w in cases]
    need(expected==[review.covered(*c) for c in cases]==
         node("console.log(JSON.stringify(data.map(x=>covered(...x))))",cases),'sweep mismatch')
    print('exhaustive coverage cases',len(cases))


def compare(d,n,reason=None):
    try:
        py=review.progress(d,n)
    except ValueError as e:
        py=str(e)
    js=node("""let r;
    try{r=progress(...data)}catch(e){if(e.code!=='ERR_ASSERTION')throw e;r=e.message}
    console.log(JSON.stringify(r))""",[d,n])
    need(py==js and (isinstance(py,dict) if reason is None else py==reason),'progress mismatch')
    return py


def pilot():
    # One complete pair, with a worst-case gap of exactly one second.
    def sample(t,z):
        return dict(start_ns=t,sample_ns=t+1,W=390,delta_mJ=z)
    d=dict(samples=[sample(0,0),sample(NS-1,1),sample(NS+10,2),sample(NS+20,3)],
           origin_ns=2,elapsed_ns=NS+22,before_join_ns=NS+12,
           checkpoints=[[0,-1]]*18+[[0,0]]+[[0,-1]]*16+[[NS+20,3]])
    need(compare(d,16)['max_gap_ns']==NS,'inclusive monitor gap')
    d['samples'][1]['sample_ns']+=1
    compare(d,16,'unresolved monitor interval')
    d['samples'][1]['sample_ns']-=1
    d['samples'][2]['delta_mJ']=1
    compare(d,16,'missing interior energy progress')
    d['samples'][2]['delta_mJ']=2
    d['elapsed_ns']=2*NS+19
    compare(d,16,'unresolved monitor interval')


def duration():
    d,rows=fixture.make(True)
    n=len(rows)
    review.serial(rows)
    review.retirement(rows,d)
    review.control_timing(d,n)
    need(fixture.node_ok([rows])==[True] and d['score']['rate_threshold'],'fixture timing')
    baseline=meter.stream(d,rows)
    info=compare(d,n)
    a,b=(d['checkpoints'][k][1] for k in (18,n+19))
    samples=d['samples']
    inside=samples[a+1:b]
    need(len(inside)==8609 and info['energy_steps']==8608,'baseline readings')
    print('synthetic timing only',n,len(inside),info)
    original=[s.copy() for s in inside]
    for mode in ('close','open','plateau','zero'):
        for s,v in zip(inside,original):
            s.update(v)
            t=s['start_ns']-d['origin_ns']
            if mode in ('open','close'):
                s['delta_mJ']=samples[a if mode=='close' else b]['delta_mJ']
            elif 26*NS<=t<94*NS:
                if mode=='plateau':s['delta_mJ']=prev
                else:s['W']=0
            prev=s['delta_mJ']
        # Entry cadence, forced endpoints and total energy do not change.
        region=meter.stream(d,rows)
        review.power(d,n)
        need(region['energy_mJ']==baseline['energy_mJ'] and region['max_gap_ns']<=NS,'legacy')
        if mode!='zero':need(region==baseline,'legacy summaries')
        if mode in ('plateau','zero'):
            for i in range(30):
                group=[s for s in inside if i*60*NS<=s['start_ns']-d['origin_ns']
                       and s['sample_ns']-d['origin_ns']<=(i+1)*60*NS]
                need(group[-1]['delta_mJ']>group[0]['delta_mJ'] and
                     any(s['W']>0 for s in group),'aligned minute check')
        reason='missing interior '+('power coverage' if mode=='zero' else 'energy progress')
        compare(d,n,reason)
        print(mode,'legacy monitor summary',region['average_W'],'W',reason)


if __name__=='__main__':
    sweep()
    pilot()
    duration()
