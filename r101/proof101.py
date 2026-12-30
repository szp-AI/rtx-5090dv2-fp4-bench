"""Supervised validation for multi-wave grids. No rate is computed."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import ctypes as c,os,sys,argparse,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan101 as plan,verify101
from plan101 import ROOT,need,digest,enc,route101
import clients,paired78

def prepare(folder,q):
    sys.path[:0]=[str(ROOT/x) for x in ('r61','r62','r63')]
    import observer,preflight,wide,device
    images={'q0':preflight.compile_set(folder,preflight.prepared())['q0']}
    case=q['arms']['xv32O3']['case']
    [stats],[image]=wide.compile_set(folder,[case],False)[:2]
    need(not (stats['loads'] or stats['stores'] or stats['stack']),'spills')
    images['xv32O3']=image
    images.update(plan.select99.compile_picks(folder))
    need(set(images)==set(q['arms']) and all(digest(v)==q['arms'][k]['image'] for k,v in images.items()),'binaries')
    quiet,eng=observer.dependencies()
    need(device.PAD==16384 and device.STRIDE==16744448 and c.sizeof(observer.Client)==24,'ABI')
    return images,quiet,eng

def inputs_for(q):
    ref=plan.witness.acquire(dict(digests=[r['hashes'] for r in plan.witness.payload()['cases']]))
    upload=[(ab,a,1) if not i else (ab,b,32768) for i,(ab,a,b) in enumerate(ref)]
    upload.append(plan.labels99.witness(4,32768))
    ref.append(None)
    for segment,index in route101.COORDS:
        xy,short,long=route101.make(segment,index)
        ref.append((xy,short,long))
        upload.append((xy,long,32768))
    need(len(ref)==len(upload)==45,'inputs')
    need([[digest(memoryview(v)) for v in ab] for ab,_,_ in upload]==q['inputs'],'inputs')
    marked={}
    for _,i,j,k,_,_,n,h in q['order']:
        if i==16 and h not in marked:
            xy,y,_=plan.labels99.witness(q['arms'][k]['parts'],n)
            need([digest(memoryview(v)) for v in xy]==q['inputs'][16] and digest(memoryview(y))==h,'markers')
            marked[h]=y
    need(len(marked)==5,'marker references')
    verified={}
    for _,i,_,_,_,_,n,h in q['order']:
        if i==16:continue
        k=i,n
        if k not in verified:verified[k]=digest(memoryview(ref[i][1 if n==1 else 2]))
        need(verified[k]==h,'expected output')
    return upload,ref,marked

def bind(q,w,inputs,record,J):
    _,ref,marked=inputs
    mode,i,j,k,grid,nt,n,h=record
    want=marked[h] if i==16 else ref[i][1 if n==1 else 2]
    w.gold[i]=want.view('<u4').reshape(-1)
    w.ins[i][0][3]=J(n)
    need(w.arms[k]['grid']==grid and w.arms[k]['nt']==nt and w.ins[i][0][3].value==n,'configuration')
    return mode,i,j,k

def execute(stack,watch,q,images,inputs,doc):
    import device
    w=device.Work(stack,watch,doc,q['arms'],images,inputs[0])
    print('Capacity in warps',plan.capacity(q,doc['device_capacity']),flush=True)
    for record in q['order']:
        mode,i,j,k=bind(q,w,inputs,record,device.J)
        v=w.run(mode,i,j,k,1)
        actual=digest(memoryview(w.host)[device.PAD:-device.PAD])
        need(actual==record[-1],'device result digest')
        v.update(grid=w.arms[k]['grid'],nt=w.arms[k]['nt'],rounds=w.ins[i][0][3].value,result=actual)
        doc['rows'].append(v)
        if len(doc['rows'])%64==0:print('Verified',len(doc['rows']),flush=True)
    for i,(ab,_,_) in enumerate(inputs[0]):
        for x,ptr in zip(ab,w.ins[i][0][:2],strict=True):
            v=w.np.empty_like(x)
            w.cu('cuMemcpyDtoH_v2',device.P(v.ctypes.data),ptr,device.U(v.nbytes))
            need(w.np.array_equal(v,x),'source readback')
            doc['input_readback'].append(digest(memoryview(v)))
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
    q=plan.proof();m=plan.manifest()
    inputs=inputs_for(q)
    images,quiet,eng=prepare(a.compiler.resolve(strict=True),q)
    print('HOST VERIFIED',m,flush=True)
    if a.host:return
    f=a.device.resolve()
    need(not f.exists() and f.name.endswith('.json.gz') and f.parent.is_dir(),'new output')
    clients.snapshot(quiet);sleep(1.5)
    doc=dict(code=plan.source(),plan=m['proof'],rows=[],input_readback=[],complete=False)
    with f.open('xb') as dest:
        try:
            collect(doc,q,images,inputs,quiet,eng)
            doc['complete']=True
            verify101.review_run(doc)
        except BaseException as exc:
            doc['complete']=False;doc['exception_type']=type(exc).__name__
            raise
        finally:
            dest.write(gzip.compress(enc(doc),mtime=0))
            print('CLOSED',len(doc['rows']),doc['complete'],flush=True)
if __name__=='__main__':main()
