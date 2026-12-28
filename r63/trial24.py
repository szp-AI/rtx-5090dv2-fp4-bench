"""One finite, controlled comparison of the 16+8 tile split with q0.
No process management or hardware settings. Use --host for offline checks.
Reuses the unmodified R62 device runner and schedule with new data.
"""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
import json,sys,gzip,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import plan24 as plan
from plan24 import wide,need,digest,canonical
import observer,device,protocol
from trial12 import gpu,runwork
CONTRACT='31d897df10d51d44575144ae09bc6f0e20344371381ab2e694f257fc07dfad88'
def sources():
    return {k:digest((root/k).read_bytes()) for k in ('wide.py','chains.py','plan24.py','trial24.py','audit24.py')}
def frozen():
    q=json.loads(wide.ensure(root/'targets24.json',CONTRACT))
    need(q==plan.specification(q['inputs']),'contract')
    return q
def compile_verified(folder,arms):
    records,bins,_=wide.compile_set(folder,[v['case'] or ['q0'] for v in arms.values()],False)
    images={}
    for name,x,b in zip(arms,records,bins,strict=True):
        arm=arms[name]
        need(x['registers']==arm['reg'] and not (x['loads'] or x['stores'] or x['stack']),'resources')
        need(arm['image']==x['cubin_sha256']==digest(b) and x['ptx_sha256']==arm['ptx']
             and x['unit_sha256']==arm['source'],'image')
        images[name]=b
    return images
def prepare(folder,reference):
    q=frozen()
    _,buffers=plan.make(reference,q)
    images=compile_verified(folder,q['arms'])
    return q,buffers,images
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('compiler',type=Path);p.add_argument('reference',type=Path)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--host',action='store_true')
    group.add_argument('--device',type=Path)
    p.add_argument('--wait',type=int,default=180)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and 15<=a.wait<=240,'isolated and finite')
    import audit24
    q,inputs,images=prepare(a.compiler.resolve(),a.reference.resolve())
    quiet,eng=observer.dependencies()
    need(device.STRIDE==16744448 and device.PAD==16384,'geometry')
    print('Host checked',len(images),'images,',len(inputs),'data sets,',len(q['schedule']),'batches.',flush=True)
    if a.host:return
    dest=a.device.resolve();dest.mkdir()
    doc=dict(input_contract=CONTRACT,code=sources(),complete=False,rows=[])
    try:
        print('READY FOR IDLE DEVICE',flush=True)
        end=tick()+a.wait*10**9
        while quiet.competing():
            need(tick()<end,'busy timeout')
            sleep(.5)
        sleep(1.5)
        gpu(q,inputs,images,doc,quiet,eng)
        doc['complete']=True
        r=audit24.replay(q,doc)
    except BaseException as ex:
        doc.update(complete=False,failure=type(ex).__name__)
        raise
    finally:
        with (dest/'panel24.json.gz').open('xb') as f:
            f.write(gzip.compress(canonical(doc),mtime=0))
        print('Closed.',len(doc['rows']),'batches',flush=True)
    print(json.dumps({k:r[k] for k in ['pick','eligible','signal','aggregate','words']},allow_nan=False))
if __name__=='__main__':main()
