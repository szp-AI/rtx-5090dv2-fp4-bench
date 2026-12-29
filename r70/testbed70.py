"""A single supervised transfer experiment. No process, card or miner control."""
from pathlib import Path
from time import perf_counter_ns as tick,sleep
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from collections import deque
import sys,ctypes as c,os,argparse,json,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scheme70 as s,transfer70
from scheme70 import need,locked,encode,hexof,FLIGHT,D,N

def host_engine(folder):
    plan,key,arm=s.imports()
    for name in ('engine.py','host.c','pipeline.py','preseal.py','frames.py'):
        locked(folder/name,hexof((s.OLD/name).read_bytes()))
    locked(folder/'host.dll',plan['native_binary'])
    sys.path.insert(0,str(folder))
    import engine
    from pipeline import Reader
    need(Path(engine.__file__).resolve().parent==folder and engine.B==s.B and engine.I==s.I,'host code')
    eng=engine.Engine(plan['nonce'],engine.weights(plan['seed']))
    need(engine.negative(eng,engine.Slot())==13,'negative tests')
    book=s.manifest((folder/'pre01/expected.bin').read_bytes(),key)
    return eng,Reader,arm,book

def checkplan():
    recipe=s.recipe()
    file=s.HOME/'method70.json'
    need(file.read_bytes()==encode(recipe)+b'\n','fixed design')
    return recipe
def fresh(path):
    path=path.resolve()
    need(path.name.endswith('.json.gz') and not path.exists() and path.parent.is_dir(),'fresh output')
    return path
def sign(book,first,work,receipts,rows,open_frame,stamp):
    import frames
    i,_,ticks,events,futures=work
    observations=[f.result() for f in futures]
    need(len(rows)==i and all(t<=v for t,v,_ in observations),'out of order')
    wire,ref,actual,chain,live=[z for a,b,z in observations]
    idx=first+i
    need(wire+ref==book['pairs'][idx] and actual==ref,'digest')
    open_frame.append((idx,wire,actual))
    receipt=wire+actual+ref
    if (i+1)%N:
        need(chain is live is None,'partial group')
    else:
        job=idx//N
        need(chain==live==book['roots'][job] and len(open_frame)==N,'raw group')
        label=frames.batch(book['context'],job,open_frame,N)
        need(hexof(b''.join(v+x for j,v,x in open_frame)+live+label)==book['pages'][job],'frame')
        receipt+=chain+live+label+label
        open_frame.clear()
    receipts.extend(receipt)
    need(len(ticks)==7 and ticks[3] and ticks[4],'incomplete timing')
    rows.append([*ticks,stamp(),*events])

def segment(desc,driver,eng,Reader,book,watch,zero):
    phase,side,index,tag,start,n=desc
    stamp=lambda:tick()-zero
    if watch:watch.guard(True)
    left=stamp()
    delayed=tag in ('late','both');blit=tag in ('copy','both')
    rows=[];receipts=bytearray();open_frame=[]
    delivery=deque();outstanding=deque()
    with ExitStack() as scope:
        inp,ref,out,full,raw=readers=[Reader(scope,cross,0) for cross in (False,False,False,True,True)]
        writer=scope.enter_context(ThreadPoolExecutor(1))
        writer.submit(lambda:True).result()
        booted=stamp()
        def download(item):
            i,slot,times,read1,read2=item
            driver.download(slot)
            times[4]=stamp()
        def receive():
            i,slot,times,read1,read2=delivery.popleft()
            series=driver.wait(slot)
            times.append(stamp())
            slot.compare()
            reads=[inp.submit(i,slot.hashes[0]),read1,out.submit(i,slot.hashes[2]),read2,raw.submit(i,slot.hashes[2])]
            eng.compare(slot)
            times.append(stamp())
            job=(i,slot,times,series,reads)
            outstanding.append((i,writer.submit(sign,book,start,job,receipts,rows,open_frame,stamp)))
        for i in range(n):
            if watch:
                need(stamp()<95*10**9,'time budget')
                watch.guard()
            if len(delivery)==FLIGHT:receive()
            while outstanding and (outstanding[0][1].done() or outstanding[0][0]+D<=i):
                outstanding.popleft()[1].result()
            slot=driver.slots[i%D]
            times=[stamp()]
            slot.prepare(i);eng.encode(start+i,slot)
            times.append(stamp())
            driver.launch(slot,blit)
            times.extend((stamp(),0,0))
            if delayed and i:download(delivery[-1])
            if not delayed:download((i,slot,times,None,None))
            eng.reference(start+i,slot)
            times[3]=stamp()
            delivery.append((i,slot,times,ref.submit(i,slot.hashes[1]),full.submit(i,slot.hashes[1])))
        if delayed:download(delivery[-1])
        while delivery:receive()
        driver.sync()
        while outstanding:outstanding.popleft()[1].result()
        need(all(r.next==n and r.stream is None for r in readers) and not open_frame and
            len(rows)==n and len(receipts)==104*n,'unfinished')
        drained=stamp()
    closed=stamp()
    summary=hexof(receipts)
    if watch:watch.guard(True)
    right=stamp()
    return dict(run=desc,start_ns=left,boot_ns=booted,drain_ns=drained,close_ns=closed,end_ns=right,
        units=n,words=n*s.W,errors=0,guards=True,record_hash=summary,rows=rows)

def supervise(doc,order,arm,code,engine,Reader,book):
    import observer,clients
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet);sleep(1.5)
    with ExitStack() as scope:
        watch=clients.install(observer)(scope,doc,quiet,eng)
        try:
            watch.ready()
            try:
                with ExitStack() as device_scope:
                    try:
                        driver=transfer70.Driver(device_scope,watch,arm,code)
                        for j,part in enumerate(order):
                            record=segment(part,driver,engine,Reader,book,watch,watch.t0)
                            doc['segments'].append(record)
                            if (j+1)%4==0:print('CLOSED',j+1,flush=True)
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'compute context')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:
            doc['end_ns']=tick()-watch.t0
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('engine',type=Path)
    p.add_argument('--compiler',type=Path)
    choice=p.add_mutually_exclusive_group(required=True)
    choice.add_argument('--rehearse',type=Path)
    choice.add_argument('--device',type=Path)
    args=p.parse_args()
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode and c.sizeof(c.c_void_p)==8,'isolated Windows')
    recipe=checkplan()
    use=args.device is not None
    need(bool(args.compiler)==use,'compiler only for device mode')
    dest=fresh(args.device or args.rehearse)
    eng,Reader,arm,book=host_engine(args.engine.resolve(strict=True))
    import inspect70
    spec=inspect70.fixtures()
    need(spec['pages']==book['pages'],'input contract')
    doc=dict(kind='device' if use else 'host',method=hexof(encode(recipe)),sources=s.identity(),
        fixtures=hexof(encode(spec)),complete=False,negative=13,segments=[])
    if use:
        import preflight
        arms=json.loads((s.ROOT/'r61/host.json').read_bytes())['arms']
        code=preflight.compile_set(args.compiler.resolve(strict=True),arms)['q0']
        need(hexof(code)==arm['image'],'compiler')
    print('PREPARED',doc['kind'],doc['method'],flush=True)
    with dest.open('xb') as file:
        try:
            if use:
                supervise(doc,recipe['orders'],arm,code,eng,Reader,book)
            else:
                driver=transfer70.Host(eng)
                start=tick()
                for descr in recipe['orders'][:4]:
                    doc['segments'].append(segment(descr,driver,eng,Reader,book,None,start))
            doc['complete']=True
            result=inspect70.assess(doc)
            print('CHECK',result['validated_words'],flush=True)
        except BaseException as exc:
            doc.update(complete=False,reason=type(exc).__name__)
            raise
        finally:
            file.write(gzip.compress(encode(doc),mtime=0))
            print('SAVED',doc['complete'],len(doc['segments']),flush=True)
if __name__=='__main__':main()
