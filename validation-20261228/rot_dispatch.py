"""Execute the finite host loop against a CPU memory model only.
Prepare frozen inputs and compile offline. No driver access or performance credit.
"""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns
import sys,argparse
sys.path.insert(0,str(Path(__file__).resolve().parent))
import rot_trial as t,rot_run as run,rot_sim as sim
from rot_trial import sha,encode,need,read,WORDS,order,transfer as tx
from rot_run import fp_route as stub
MASKS={'whole':(0,tx.STRIDE),'payload':(tx.PAD,4*WORDS),
     'lead':(0,1),'tail':(tx.STRIDE-1,1),'word':(tx.PAD+4*(WORDS//2),4),
     'first':(tx.PAD,1),'last':(tx.PAD+4*WORDS-1,1),'middle':(tx.PAD+2*WORDS,1)}
class Model(stub.Driver):
    auto=False
    omit=None
    def guard(self,force=False):
        if self.auto:
            if self.calls%2:
                if self.calls>1:self.verified()
                self.ordinal=self.calls//2
                phase,self.index,side,self.label,self.count=self.seq[self.ordinal]
                self.slot=self.reads=self.phase=0
            else:need(self.slot==self.count and self.phase==5,'post-event check')
            self.meter()
        super().guard(force)
    def driver(self,k,*a):
        if self.omit and k=='cuMemcpyDtoH_v2' and self.task is not None and self.reads==self.omit[1]:
            start,length=MASKS[self.omit[0]]
            dest=self.task.host[start:start+length]
            previous=dest.copy()
            # Restore only the omitted bytes, leaving them as they were just
            # before the modeled return. No actual CUDA functions are called.
            super().driver(k,*a)
            dest[:]=previous
            self.faults+=1
            return
        super().driver(k,*a)
    def meter(self):
        now=perf_counter_ns()-self.t0
        self.record['samples'].append(dict(W=1,C=1,limit=400,enforced=400,flags=0,compute=0,
                                              external=0,start_ns=now,sample_ns=now))
    def verified(self):
        need(self.phase==5 and self.slot==self.reads==self.count,'one output check per slot')
    def dispatch(self,dev,app,p,capacity):
        self.auto=True
        self.seq=list(order.samples(p['prior']['family'],p['prior']['pick']))
        self.record=dict(**t.identity(p,True),complete=False,rows=[],samples=[],device_capacity=capacity)
        self.meter()
        try:
            run.drive(app,dev,p,self.record,self,self.task)
            self.verified()
            need(self.calls==1+2*len(self.seq) and len(self.trace)==p['exposure']['work'],'dispatch')
            need(self.record['readback']==tx.receipt(tx.layout(self.seq)),'actual destination schedule')
        finally:self.auto=False
        return dict(readback=self.record['readback'],guards=self.calls,uploads=len(self.uploads),
                    trace=sha(encode(self.trace)),rows=len(self.seq),jobs=len(self.trace))
    def guarded(self,device,row,err=None,slot=None):
        self.index=row[1];self.label=row[3];self.count=row[4]
        self.ordinal=self.phase=self.slot=self.reads=0
        self.failure=err;self.issue=slot
        trace=[];original=self.task.cu
        try:r=tx.batch(t.sections.fp_batch,device,self.task,0,row,trace)
        finally:need(self.task.cu is original,'release local adapter')
        need(len(trace)==self.count and r['words']==WORDS*self.count,'successful marked return')
        return r
    def controls(self,dev,candidate):
        row=next(r for r in self.seq if r[0]=='probe'and r[3]==candidate)
        self.faults=0
        passed=rejected=0
        for mask in MASKS:
            expected='boundary' if mask in ('whole','lead','tail') else 'FP32 result'
            for slot in range(4):
                self.omit=None
                self.run(dev,0,row)
                self.omit=mask,slot
                self.run(dev,0,row)
                passed+=1
                rejected+=stub.denied(lambda:self.guarded(dev,row),expected)
        self.omit=None
        need(self.faults==2*passed==2*rejected,'each mask was injected')
        original=sum(stub.denied(lambda:self.guarded(dev,row,err,j),reason)
                    for err,reason in stub.FAIL.items()for j in range(4))
        at=len(self.trace)
        original+=stub.denied(lambda:self.guarded(dev,row,'guard'),'guard stopped')
        need(at==len(self.trace),'guard stopped before kernel')
        return dict(stale_baseline_accepted=passed,stale_marked_rejected=rejected,other_rejected=original)
def host_costs(current,device,app,p,caps,out):
    # Measure the actual host initialization in this CPU model, with
    # the per-call clock outside the function. Exclude injected failures.
    costs=[]
    original=tx.init
    def timed(np,host,gold):
        start=perf_counter_ns()
        original(np,host,gold)
        costs.append(perf_counter_ns()-start)
    try:
        tx.init=timed
        result=current.dispatch(device,app,p,caps)
    finally:
        tx.init=original
    need(len(costs)==result['jobs'] and all(0<x<10**9 for x in costs),'clock or call count')
    label=p['prior']['pick']
    need(label not in out,'repeated model')
    out[label]=costs
    return result
def family(paths,mode,all_tags,costs=None):
    root,tool,ref=paths
    frames,images,arms=t.deck.host(mode,root,tool,ref)
    import numpy as np,device
    need(Path(device.__file__).resolve()==root/'r61/device.py' and device.STRIDE==tx.STRIDE,'original work')
    inspected=tx.inspect(frames)
    app,base=t.screen.fixed(mode)
    need(arms==base['arms'],'same program set')
    tags=order.possible(mode) if all_tags else ['h64' if mode=='six' else 'm512']
    result={}
    for i,pick in enumerate(tags):
        link,_=sim.prior(mode,pick)
        p=t.plan(link)
        current=Model(frames,p['arms'],np,None)
        selected={k:images[k]for k in p['arms']}
        with ExitStack()as stack:
            caps=current.connect(stack,device,selected)
            out=(current.dispatch(device,app,p,caps) if costs is None else
                 host_costs(current,device,app,p,caps,costs))
            trials=current.controls(device,pick)if i==0 else None
            result[pick]=dict(**out,controls=trials)
        need(not current.owned,'unreleased operation')
        print('CPU dispatch',mode,pick,out['jobs'],trials,flush=True)
    return dict(checked_words=inspected,cases=result)
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=order.MODE)
    cli.add_argument('dirs',nargs=3,type=Path,metavar='HOST_PATH')
    cli.add_argument('--all',action='store_true')
    cli.add_argument('--write',action='store_true')
    cli.add_argument('--private-costs',type=Path,help='new private CPU duration file, full model only')
    a=cli.parse_args()
    if a.private_costs:
        need(a.all and not a.private_costs.exists() and not a.private_costs.is_symlink(),'new costs file')
    need(not a.write or a.all,'save only complete CPU set')
    need(sys.flags.isolated and sys.dont_write_bytecode,'isolated')
    sys.addaudithook(stub.stop_external)
    costs={} if a.private_costs else None
    data=family([p.resolve(strict=True)for p in a.dirs],a.mode,a.all,costs)
    info=dict(schema='holdout-memory-1',mode=a.mode,observations=None,gpu_runs=0,**data)
    if a.all:
        file=t.HERE/('rot_memory_'+a.mode+'.json')
        if a.write:
            with file.open('xb')as f:f.write(encode(info))
        need(file.read_bytes()==encode(info),'saved dispatch')
    if a.private_costs:
        record=dict(schema='rot-cpu-cost-1',timed='rot_copy.init',mode=a.mode,model=sha(encode(info)),
                    code=sha(Path(__file__).read_bytes()),trial=sha(t.LOCK.read_bytes()),durations_ns=costs)
        with a.private_costs.open('xb')as f:f.write(encode(record))
        need(a.private_costs.read_bytes()==encode(record),'saved duration series')
    print(a.mode,'memory model only',len(info['cases']),sha(encode(info)))
if __name__=='__main__':main()
