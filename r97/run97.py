"""Verify actual FP32 buffers under both loop lengths. No throughput score."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import ctypes as c,os,sys,argparse,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan97 as plan,study97
from plan97 import ROOT,need,digest,enc,p
import clients,paired78

def prepare(folder,q):
    sys.path[:0]=[str(ROOT/x) for x in ('r61','r62','r63')]
    import observer,preflight,wide,device
    hw=preflight.compile_set(folder,preflight.prepared())
    images={k:hw[k] for k in ('q0','c8x64')}
    case=p.schema()['arms']['xv32O3']['case']
    [stats],[image]=wide.compile_set(folder,[case],False)[:2]
    need(not (stats['loads'] or stats['stores'] or stats['stack']),'stack and spills')
    images['xv32O3']=image
    images.update(plan.choose82.compile_picks(folder))
    images.update(p.choose95.compile_picks(folder))
    need(set(q['identity'])==set(images) and all(digest(blob)==q['identity'][k][3] for k,blob in images.items()),'compile replay')
    quiet,eng=observer.dependencies()
    need(device.PAD==16384 and device.STRIDE==16744448 and c.sizeof(observer.Client)==24,'driver ABI')
    return images,plan.acquire(q),quiet,eng
def execute(stack,watch,q,images,inputs,doc):
    import device
    arms={k:dict(grid=g,nt=n,reg=r,image=h) for k,(g,n,r,h,width) in q['identity'].items()}
    # Stock allocator transfers each physical input once and checks the uploads.
    # Each call below binds both its loop parameter and its matching reference.
    upload=[(xy,short,1) if not i else (xy,long,32768) for i,(xy,short,long) in enumerate(inputs)]
    w=device.Work(stack,watch,doc,arms,images,upload)
    slots=[]
    for tag,grid,nt in q['configurations']:
        n=device.I()
        w.cu('cuOccupancyMaxActiveBlocksPerMultiprocessor',c.byref(n),w.fs[tag],nt,device.U(0))
        slots.append(n.value)
    doc['capacity']=slots
    study97.capacity(q,doc)
    print('Eligibility',len(slots),flush=True)
    for mode,i,j,tag,grid,nt,n,h in plan.order(q):
        w.gold[i]=inputs[i][1 if n==1 else 2].view('<u4').reshape(-1)
        w.ins[i][0][3]=device.J(n)
        arms[tag].update(grid=grid,nt=nt)
        v=w.run(mode,i,j,tag,1)
        actual=digest(memoryview(w.host)[device.PAD:-device.PAD])
        need(actual==h,'download digest')
        v.update(grid=grid,nt=nt,rounds=w.ins[i][0][3].value,result=actual)
        doc['rows'].append(v)
        if len(doc['rows'])%216==0:print('Both loop lengths',len(doc['rows']),flush=True)
    for i,(ab,_,_) in enumerate(inputs):
        for a,ptr in zip(ab,w.ins[i][0][:2],strict=True):
            v=w.np.empty_like(a)
            w.cu('cuMemcpyDtoH_v2',device.P(v.ctypes.data),ptr,device.U(v.nbytes))
            need(w.np.array_equal(v,a),'panel or scale changed')
            doc['input_readback'].append(digest(v.tobytes()))
def collect(doc,q,images,inputs,quiet,eng):
    import observer
    with ExitStack() as monitor:
        pair=paired78.Readers(eng,doc)
        watch=clients.install(observer)(monitor,doc,quiet,pair)
        pair.origin=watch.t0
        try:
            watch.ready()
            try:
                with ExitStack() as stack:
                    try:execute(stack,watch,q,images,inputs,doc)
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'client not visible')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('compiler',type=Path)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    a=ap.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'isolated Windows x64')
    q=plan.schema();m=plan.manifest()
    images,inputs,quiet,eng=prepare(a.compiler.resolve(strict=True),q)
    print('HOST VERIFIED',m,flush=True)
    if a.host:return
    f=a.device.resolve()
    need(not f.exists() and f.name.endswith('.json.gz') and f.parent.is_dir(),'new output')
    clients.snapshot(quiet);sleep(1.5)
    doc=dict(code=plan.sources(),plan=m['plan'],rows=[],input_readback=[],complete=False)
    with f.open('xb') as dest:
        try:
            collect(doc,q,images,inputs,quiet,eng)
            doc['complete']=True
            study97.review_run(doc)
        except BaseException as exc:
            doc['complete']=False;doc['exception_type']=type(exc).__name__
            raise
        finally:
            dest.write(gzip.compress(enc(doc),mtime=0))
            print('CLOSED',len(doc['rows']),doc['complete'],flush=True)
if __name__=='__main__':main()
