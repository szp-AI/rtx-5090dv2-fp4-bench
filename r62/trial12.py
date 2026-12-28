"""Finite independent 12-fragment comparison. Default is CPU-only preflight.
Needs an idle Windows x64 card for --device, does not stop other programs.
"""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from contextlib import ExitStack
import json,sys,gzip,argparse
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import plan12 as plan
from plan12 import triple,need,digest,canonical
import device,protocol,observer
CONTRACT='36ea5dcbfd24406162c7a721f0c6d2248d7357beec8a7c4c3f9078d59db5a567'
def frozen():
    d=json.loads(triple.ensure(root/'targets.json',CONTRACT))
    arms=plan.images()
    need(d['arms']==arms and d['shape']==plan.ownership() and not d['device_run'],'coverage')
    need(d['compiled_sha']==digest((root/'compilations.json').read_bytes()),'metadata')
    need(d['schedule']==plan.schedule(arms,d['inputs']['seeds']),'frozen orders')
    need(len(d['inputs']['samples'])==11 and all(r['errors']==0 and r['rounds']==(32768 if i else 1)
         and r['words']==4177920 for i,r in enumerate(d['inputs']['samples'])),'reference')
    return d
def sources():
    return {k:digest((root/k).read_bytes()) for k in ('triple.py','plan12.py','trial12.py','audit12.py')}
def prepare(folder,reference):
    d=frozen()
    _,buffers=plan.make(reference,d)
    targets=d['arms']
    rows,compiled=triple.compile_set(folder,[x['case'] or ['q0'] for x in targets.values()],False)
    images={}
    for tag,r,b in zip(targets,rows,compiled,strict=True):
        z=targets[tag]
        need(z['reg']==r['registers'] and not (r['stack'] or r['loads'] or r['stores']),'resource drift')
        need(z['image']==digest(b)==r['cubin_sha256'] and z['ptx']==r['ptx_sha256'] and
             z['source']==r['unit_sha256'],'binary drift')
        images[tag]=b
    return d,buffers,images
def runwork(q,w,doc):
    pick=None
    for phase,index,side,tag,count in q['schedule']:
        if phase=='prime' and pick is None:
            need(len(doc['rows'])==78,'screen complete')
            pick=protocol.choose(doc['rows'],q['arms'])
            doc['pick']=pick
        if tag=='pick':tag=pick
        doc['rows'].append(w.run(phase,index,side,tag,count))
    need(len(doc['rows'])==238,'all batches')
def gpu(q,buffers,images,doc,quiet,eng):
    with ExitStack() as obs:
        mon=observer.Monitor(obs,doc,quiet,eng)
        try:
            mon.ready()
            try:
                with ExitStack() as es:
                    work=device.Work(es,mon,doc,q['arms'],images,buffers)
                    try:runwork(q,work,doc)
                    finally:
                        mon.guard(True);doc['final_check']=True
                need(doc['seen'],'own client')
            finally:
                mon.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-mon.t0
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('compiler',type=Path);p.add_argument('reference',type=Path)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--host',action='store_true')
    group.add_argument('--device',type=Path)
    p.add_argument('--wait',type=int,default=180)
    a=p.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and 15<=a.wait<=240,'isolated and finite')
    import audit12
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
        r=audit12.replay(q,doc)
    except BaseException as ex:
        doc.update(complete=False,failure=type(ex).__name__)
        raise
    finally:
        with (dest/'panel12.json.gz').open('xb') as f:
            f.write(gzip.compress(canonical(doc),mtime=0))
        print('Closed.',len(doc['rows']),'batches',flush=True)
    print(json.dumps({k:r[k] for k in ['pick','eligible','signal','aggregate','words']},allow_nan=False))
if __name__=='__main__':main()
