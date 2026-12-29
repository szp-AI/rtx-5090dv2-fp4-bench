"""Single contiguous timed trial. Explicit mode and fresh result directory required.
The host rehearsal cannot call CUDA. A supervised pilot or duration run requires
an already idle card, unchanged 400 W limits, the locked release and local build.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from collections import deque
from pathlib import Path
from time import perf_counter_ns as clock
import sys,os,hashlib,json,argparse,gzip,shutil
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from stream_protocol import *
import stream_device as sd, client_watch,pdh_pair,precheck,policy_meter,pdh_spacing
import fp4_registry as registry
class Lane:
    def __init__(self,es,batched):
        self.pool=es.enter_context(ThreadPoolExecutor(1))
        self.pool.submit(lambda:None).result()
        self.batched=batched;self.next=0;self.state=None
    def accept(self,i,view):
        return self.pool.submit(self.digest,i,view)
    def digest(self,i,v):
        need(v.readonly and self.next==i,'reader ownership')
        self.next+=1
        if not self.batched:return h(v)
        if i%N==0:
            need(self.state is None,'unreleased batch')
            self.state=hashlib.sha256()
        self.state.update(v)
        if i%N==N-1:
            value=self.state.digest();self.state=None
            return value
        return None
class Ledger:
    """Append receipts and timestamps in FIFO order on a single commit worker."""
    def __init__(self,epochs,leaves,roots):
        self.epochs=epochs;self.leaves=leaves;self.roots=roots
        self.observed=[];self.expected=[];self.rows=[];self.raw=bytearray()
    def sign(self,i,ticks,readers,events,origin):
        wire,ref,ref_batch,out,out_batch=[f.result() for f in readers]
        need(len(self.rows)==i and (wire,ref)==self.leaves[i] and out==ref,'leaf mismatch')
        j=i%EPOCH
        self.observed.append((j,wire,out));self.expected.append((j,wire,ref))
        receipt=wire+out+ref
        if i%N==N-1:
            ctx0=bytes.fromhex(self.epochs[i//EPOCH]['context'])
            lhs=index_digest(ctx0,j//N,self.observed)
            rhs=index_digest(ctx0,j//N,self.expected)
            need((out_batch,lhs)==(ref_batch,rhs)==self.roots[i//N],'wrong raw batch or frame')
            receipt+=out_batch+ref_batch+lhs+rhs
            self.observed.clear();self.expected.clear()
        else:need(ref_batch is out_batch is None,'incomplete batch')
        self.raw.extend(receipt)
        self.rows.append([*ticks,clock()-origin,*events])
def measure(driver,watch,engines,meta,log,count):
    """At most three transfers outstanding, six slots until every reader returns."""
    timed=meta['mode']=='duration'
    need(count%N==0 and 0<count<=len(log.leaves),'bound')
    queue=deque();pending=deque()
    with ExitStack() as es:
        inp,one_ref,all_ref,one_device,all_device=lanes=[Lane(es,k) for k in (False,False,True,False,True)]
        commit=es.enter_context(ThreadPoolExecutor(1))
        commit.submit(lambda:None).result()
        if watch:watch.guard(True)
        policy=getattr(watch,'policy_capture',None)
        if policy:policy.sample()
        origin=clock()
        if policy:policy.sample()
        meta['origin_ns']=origin-watch.t0 if watch else 0
        def tm():return clock()-origin
        def collect():
            j,slot,e,ticks,fr,fb=queue.popleft()
            events=driver.received(slot);got=tm()
            slot.check()
            reads=(inp.accept(j,slot.views[0]),fr,fb,one_device.accept(j,slot.views[1]),all_device.accept(j,slot.views[1]))
            e.compare(slot)
            ticks.extend((got,tm()))
            pending.append((j,commit.submit(log.sign,j,ticks,reads,events,origin)))
            return got
        latest=0;i=0
        while i<count:
            if timed and i%N==0 and latest>=DURATION:break
            if watch:watch.guard()
            need(tm()<DURATION+40*NS,'run time exceeded')
            if len(queue)==FLIGHT:latest=collect()
            while pending and (pending[0][1].done() or i-pending[0][0]>=RING):
                pending.popleft()[1].result()
            slot=driver.slots[i%RING];epoch,j=divmod(i,EPOCH)
            engine=engines[epoch]
            ticks=[tm()]
            slot.poison();engine.encode(j,slot);ticks.append(tm())
            driver.transfer(slot,epoch);ticks.append(tm())
            engine.reference(j,slot);ticks.append(tm())
            fr=one_ref.accept(i,slot.views[2]);fb=all_ref.accept(i,slot.views[2])
            queue.append((i,slot,engine,ticks,fr,fb))
            i+=1
            if i%2048==0:print('VERIFIED',len(log.rows),'submitted',i,'elapsed_s',round(tm()/NS,3),flush=True)
        while queue:collect()
        driver.sync()
        while pending:pending.popleft()[1].result()
        need(all(x.next==i and x.state is None for x in lanes),'unfinished reader')
        need(not log.observed and not log.expected and len(log.rows)==i,'ledger close')
        meta['before_join_ns']=tm()
    meta['after_join_ns']=tm()
    if watch:watch.guard(True)
    if policy:policy.sample()
    meta['elapsed_ns']=tm()
    if policy:
        policy.sample()
        meta['clock_events']=policy.finish()
    need(0<meta['before_join_ns']<=meta['after_join_ns']<=meta['elapsed_ns'],'join')
    meta['score']=summary(log.rows,meta['mode'],meta['elapsed_ns'])
    receipts_ok(log.raw,log.epochs,log.leaves,log.roots,i)
def new_controls(preflight,ref):
    doc,mat=preflight.offline(ref)
    return doc['inputs'],mat
def hardware(meta,log,engines,mods,args,contract,count):
    _,_,dev,observer,pre,p=mods
    name=contract['tag'];primary=p.prepared();arm=registry.all_arms(primary)[name]
    other,mat=new_controls(pre,args.reference.resolve())
    meta.update(controls=other)
    bins=(pre.compile_set(args.compiler.resolve(),primary) if name in primary
          else registry.load_bins(args.release.resolve(),args.compiler.resolve(),[name]))
    need(sha(bins[name])==contract['image'],'compiled image')
    quiet,eng=observer.dependencies()
    if args.preflight:
        print('HOST preflight only, modules',len(bins),'control words',len(mat)*WORDS,flush=True)
        return
    precheck.wait_idle(quiet,args.wait)
    with ExitStack() as monitoring:
        watch=pdh_spacing.monitor(observer,monitoring,meta,quiet,policy_meter.Trace(eng,meta))
        watch.policy_capture=policy_meter.Capture(watch)
        try:
            watch.ready()
            try:
                with ExitStack() as resources:
                    driver=sd.GPU(resources,watch,dev,name,arm,bins[name],meta)
                    watch.guard(True)
                    meta['before']=driver.controls(mat,[0,1,2,3,4],watch)
                    print('BEFORE controls OK',name,'capacity',meta['capacity'],flush=True)
                    measure(driver,watch,engines,meta,log,count)
                    meta['after']=driver.controls(mat,[5,6,7,8,0],watch)
                    watch.guard(True)
                    meta['final_check']=True
                    need(meta['seen'],'own device context missing')
            finally:
                watch.guard(True);meta['after_release']=True
        finally:meta['end_ns']=clock()-watch.t0
def run(args):
    core=args.release.resolve()/'r61';legacy=args.build.resolve()
    mods=sd.imports(core,legacy)
    engine,frames,device,observer,preflight,protocol=mods
    arms=registry.all_arms(protocol.prepared())
    rule=read(root/'stream_plan.json')
    need(arms==rule['arms'] and rule['stream_rule']==RULE,'frozen kernel plan')
    need(args.kernel in arms,'unknown kernel')
    name=args.kernel;contract=image_contract(name,arms[name]['image'])
    folders=[x.resolve() for x in args.locks]
    timed=args.mode=='duration'
    need(len(folders) in ([2] if timed else [1,2]),'long trial requires overflow manifest')
    epochs,leaves,roots=locks(folders,contract,args.mode)
    if timed:need([e['lock']['manifest'] for e in epochs]==rule['main_manifests'],'unexpected duration plan')
    engines=sd.engines(epochs,engine,frames)
    log=Ledger(epochs,leaves,roots)
    n=len(leaves) if timed else args.count
    need(timed or (n%N==0 and N<=n<=(EPOCH if args.mode=='host' else 4096)),'trial count')
    if args.mode=='host':
        import ctypes as c
        win=c.WinDLL('kernel32')
        win.GetCurrentProcess.restype=c.c_void_p
        need(win.SetPriorityClass(c.c_void_p(win.GetCurrentProcess()),0x4000)==1,'background CPU priority')
    meta=dict(format='dv2-contiguous-1',mode=args.mode,complete=False,contract=contract,epochs=epochs,
              sources={f:sha((root/f).read_bytes()) for f in ['stream_protocol.py','stream_device.py','stream_run.py','fp4_registry.py','fp4_choices.py']},
              columns=COLUMNS,lanes=LANES,rule=RULE,fixture=MODE,ring=RING,flight=FLIGHT,limit=n,
              attempted_gpu=(args.mode!='host' and not args.preflight),negative_controls=13*len(epochs))
    if args.mode!='host':
        for key in ('client_watch.py','pdh_pair.py','precheck.py','pdh_spacing.py',*policy_meter.FILES):
            meta['sources'][key]=sha((root/key).read_bytes())
    if args.preflight:
        need(args.mode!='host' and args.target is None,'preflight scope')
        hardware(meta,log,engines,mods,args,contract,n)
        return
    need(args.target is not None,'new result directory required')
    dest=args.target.resolve()
    need(shutil.disk_usage(dest.parent).free>320*2**20,'storage buffer')
    dest.mkdir()
    print('New run',args.mode,name,'CPU fixture epochs',len(epochs),flush=True)
    try:
        if args.mode=='host':measure(sd.CPU(engines),None,engines,meta,log,n)
        else:hardware(meta,log,engines,mods,args,contract,n)
        if args.mode!='host':
            client_watch.audit(meta)
            pdh_spacing.audit(meta)
            need('unreadable' not in meta,'unreadable PDH counter')
            policy_meter.audit(dict(meta,shots_saved=len(log.rows)))
        meta['complete']=True
    except BaseException as e:
        meta['exception_type']=type(e).__name__
        raise
    finally:
        meta['shots_saved']=len(log.rows)
        meta['times_sha256']=save(dest/'times.json.gz',log.rows)
        raw=bytes(log.raw)
        with (dest/'receipts.bin').open('xb') as out:out.write(raw)
        need((dest/'receipts.bin').read_bytes()==raw,'readback')
        meta['receipts_sha256']=sha(raw)
        save(dest/'run.json.gz',meta)
        print('CLOSED',len(log.rows),'complete',meta['complete'],flush=True)
    print('Elapsed',round(meta['elapsed_ns']/NS,6),'s',flush=True)
    if args.mode!='host':print('Observed, pending audit',meta['score']['full_rate'],flush=True)
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('release',type=Path)
    a.add_argument('build',type=Path)
    a.add_argument('locks',nargs='+',type=Path)
    a.add_argument('--kernel',default='q0')
    a.add_argument('--mode',choices=['host','pilot','duration'],required=True)
    a.add_argument('--compiler',type=Path);a.add_argument('--reference',type=Path)
    a.add_argument('--wait',type=int,default=120)
    a.add_argument('--count',type=int,default=64)
    a.add_argument('--preflight',action='store_true')
    a.add_argument('--target',type=Path)
    args=a.parse_args()
    need(0<=args.wait<=240 and (args.mode=='host' or (args.reference and args.compiler)),'device arguments')
    run(args)
if __name__=='__main__':main()
