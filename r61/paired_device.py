"""Windows host preflight or one finite supervised two-part R61 measurement.
No external process or settings are changed. --host only rebuilds software inputs.
"""
from pathlib import Path
from contextlib import ExitStack
import json,sys,gzip,argparse,ctypes as c,time
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import protocol as p,observer,device as d,balance as b,review,preflight
from protocol import need,sha
from time import perf_counter_ns as clock
def second_protocol(plan,w,doc):
    for phase,index,side,label,n in plan['schedule']:
        physical=b.actual(label,doc['pick'])
        r=w.run(phase,index,side,physical,n)
        doc['rows'].append(dict(r,label=label))
    doc['summary']=b.analyze(doc['rows'])
def second_run(primary,proof,images,inputs,doc,quiet,eng):
    arms={k:primary['arms'][k] for k in ['q0',doc['pick']]}
    with ExitStack() as observers:
        watch=observer.Monitor(observers,doc,quiet,eng)
        try:
            watch.ready()
            try:
                with ExitStack() as es:
                    w=d.Work(es,watch,doc,arms,images,inputs)
                    try:second_protocol(proof,w,doc)
                    finally:
                        watch.guard(True)
                        doc['final_check']=True
                    need(doc['seen'],'own context not seen')
            finally:
                watch.guard(True)
                doc['after_release']=True
        finally:
            doc['end_ns']=clock()-watch.t0
def save(target,doc):
    packed=gzip.compress(json.dumps(doc,separators=(',',':'),allow_nan=False,sort_keys=True).encode('ascii'),mtime=0)
    with target.open('xb') as f:f.write(packed)
    return sha(packed)
def setup(reference,tools):
    frozen=review.frozen();proof=b.frozen(frozen)
    primary,data=preflight.replay(reference,root/'host.json')
    confirmation,more=preflight.offline(reference,proof['inputs']['seeds'])
    need(frozen==primary and confirmation['inputs']==proof['inputs'],'offline receipts')
    images=preflight.compile_set(tools,frozen['arms'])
    quiet,eng=observer.dependencies()
    need(d.STRIDE==16744448 and d.PAD==16384 and c.sizeof(observer.Client)==24,'ABI')
    print('HOST 10 IMAGES 18 INPUTS 100 + 82 BATCHES',flush=True)
    return primary,proof,images,data,more,quiet,eng
def first(primary,images,inputs,quiet,eng,path,seconds):
    doc=dict(input_contract=p.RECEIPT,complete=False,rows=[],code={k:sha((root/k).read_bytes()) for k in b.CODE[:4]})
    try:
        print('READY FOR IDLE DEVICE',flush=True)
        timeout=clock()+seconds*10**9
        while quiet.competing():
            need(clock()<timeout,'busy timeout')
            time.sleep(.5)
        time.sleep(1.5)
        d.run_measured(primary,images,inputs,doc,quiet,eng)
        doc['complete']=True
        review.validate(primary,doc)
    except BaseException as e:
        doc.update(complete=False,exception_type=type(e).__name__)
        raise
    finally:
        h=save(path,doc)
        print('FIRST CLOSED',len(doc['rows']),flush=True)
    return doc,h
def confirm(primary,proof,images,inputs,quiet,eng,path,screen,h):
    doc=dict(input_contract=b.TOKEN,complete=False,rows=[],pick=screen['winner'],screen_sha256=h,
             code={k:sha((root/k).read_bytes()) for k in b.CODE})
    try:
        time.sleep(1.5)
        need(not quiet.competing(),'other process')
        second_run(primary,proof,images,inputs,doc,quiet,eng)
        doc['complete']=True
        b.validate(primary,screen,h,proof,doc)
    except BaseException as e:
        doc.update(complete=False,exception_type=type(e).__name__)
        raise
    finally:
        save(path,doc)
        print('SECOND CLOSED',len(doc['rows']),flush=True)
    return doc
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compiler',type=Path);parser.add_argument('reference',type=Path)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--host',action='store_true')
    mode.add_argument('--device',type=Path)
    parser.add_argument('--wait',type=int,default=125)
    a=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and 15<=a.wait<=240,'python -I -B and finite wait')
    primary,proof,images,data,more,quiet,eng=setup(a.reference.resolve(),a.compiler.resolve())
    if a.host:return
    out=a.device.resolve();out.mkdir()
    screen,h=first(primary,images,data,quiet,eng,out/'measured.json.gz',a.wait)
    result=confirm(primary,proof,images,more,quiet,eng,out/'paired.json.gz',screen,h)
    print('FINISHED',screen['winner'],'primary signal',screen['summary']['heldout_signal'],
        'balanced signal',result['summary']['signal'],flush=True)
if __name__=='__main__':main()
