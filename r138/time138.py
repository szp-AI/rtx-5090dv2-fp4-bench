"""Run a fixed CPU-only, matched time trial. No device access, throughput rating or wall-clock metadata."""
from pathlib import Path
from time import perf_counter_ns as tick
import gzip,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import study138 as study,fill138 as fast
from base138 import need,sha,enc,sources,parents
def new(dst):need(not dst.is_symlink() and not dst.exists() and dst.parent.is_dir(),'new output')
def run(ref):
    import numpy as np
    code=sources()
    model,original=parents()
    q=model.plan.axes()['trial']
    src=model.fixture(ref,q)
    plan=list(model.p.order([int(i.bit_count()%2) for i in range(1728)]))
    need([r[1] for r in plan]==study.sequence(),'R101 index order')
    funcs=[original.prefill,fast.invert,fast.prefill]
    gold=[v[1].reshape(-1).view('<u4') for v in src]
    host=np.empty(fast.STRIDE,'u1')
    pad=fast.PAD
    expected=[];hashes=[];trials=[]
    for i,y in enumerate(gold):
        ready=np.full_like(host,0x69)
        ready[pad:-pad]=np.bitwise_xor(y.view('u1'),np.uint8(255))
        ready.flags.writeable=False
        expected.append(ready)
        hashes.append([sha(memoryview(y)),sha(memoryview(ready))])
        for f in funcs:
            host.fill(0)
            f(np,host,y)
            need(np.array_equal(host,ready),'warm validation')
    need([row[0] for row in hashes]==q['outputs'],'output identity')
    compared=0
    for step in range(2):
        table=[]
        for j,(_,i,_,_) in enumerate(plan):
            order=study.order(j,step)
            result=[i,study.ORDER.index(order)]
            y=gold[i];target=expected[i]
            for k in order:
                host[:pad].fill(0x96)
                host[-pad:].fill(0x96)
                np.copyto(host[pad:-pad],y.view('u1'))
                f=funcs[k]
                t=tick()
                f(np,host,y)
                n=tick()-t
                need(np.array_equal(host.view('<u8'),target.view('<u8')),'return bytes')
                compared+=len(host)
                result.append(n)
            table.append(result)
        trials.append(table)
        print('Completed CPU pass',step+1,len(table),flush=True)
    need([sha(memoryview(y)) for y in gold]==q['outputs'] and sources()==code,'immutable data')
    return dict(kind='CPU prefill',version=138,code=code,hashes=hashes,programs=study.CONDITIONS,
                body=fast.BODY,length=fast.STRIDE,trials=trials,compare_bytes=compared)
def main():
    need(len(sys.argv)==4 and sys.flags.isolated and sys.dont_write_bytecode,'reference, timings, summary')
    ref,dst,report=map(Path,sys.argv[1:])
    new(dst);new(report)
    need(dst.resolve()!=report.resolve(),'two destinations')
    data=run(ref.resolve(strict=True))
    summary=study.analyze(data)
    raw=gzip.compress(enc(data),compresslevel=8,mtime=0)
    with dst.open('xb') as f:f.write(raw)
    doc=study.read(dst)
    need(enc(doc['summary'])==enc(summary),'disk')
    with report.open('xb') as f:f.write(enc(doc)+b'\n')
    need(report.read_bytes()==enc(doc)+b'\n','disk report')
    for j,r in enumerate(summary['rounds']):print('CPU only',j,r['all'])
if __name__=='__main__':main()
