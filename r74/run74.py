"""One continuous queue. The last job is drained, checked and signed before stopping."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from collections import deque
from time import perf_counter_ns as tick,sleep
import sys,argparse,json,os,ctypes as c,gzip
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan74 as p, testbed70 as t, transfer70
from plan74 import need,HERE,ROOT,NS,SECONDS,W,OPS,N,D,FLIGHT,hexof,enc
def execute(mode,tag,driver,inputs,engines,Reader,books,watch,zero):
    def stamp():return tick()-zero
    need(tag in ('late','both'),'deferred only')
    count=len(inputs);time_based=mode=='duration'
    if watch:watch.guard(True)
    left=stamp()
    rows=[];receipts=bytearray();open_frame=[]
    delivery=deque();outstanding=deque();decisions=[];next_status=30
    with ExitStack() as scope:
        inp,ref,out,full,raw=readers=[Reader(scope,cross,0) for cross in (False,False,False,True,True)]
        writer=scope.enter_context(ThreadPoolExecutor(1))
        writer.submit(lambda:True).result()
        booted=stamp()
        def submit(item):
            _,slot,times,_,_=item
            driver.download(slot)
            times[4]=stamp()
        def receive():
            i,slot,times,read1,read2=delivery.popleft()
            stage=driver.wait(slot)
            times.append(stamp())
            slot.compare()
            reads=[inp.submit(i,slot.hashes[0]),read1,out.submit(i,slot.hashes[2]),read2,raw.submit(i,slot.hashes[2])]
            deck,idx=inputs[i]
            engines[deck].compare(slot)
            times.append(stamp())
            job=(i,slot,times,stage,reads)
            pending=writer.submit(t.sign,books[deck],idx-i,job,receipts,rows,open_frame,stamp)
            outstanding.append((i,pending))
        i=0
        while True:
            if i%N==0:
                now=stamp();decisions.append(now)
                if time_based:
                    if now-left>=SECONDS*NS:break
                    need(i<count,'insufficient unique inputs')
                    if now-left>=next_status*NS:
                        print('PROGRESS',mode,i,len(rows),(now-left)//10**6,flush=True)
                        next_status+=30
                elif i==count:break
            need(stamp()-left<(SECONDS+3 if time_based else 90)*NS,'elapsed limit')
            if watch:watch.guard()
            if len(delivery)==FLIGHT:receive()
            while outstanding and (outstanding[0][1].done() or outstanding[0][0]+D<=i):
                outstanding.popleft()[1].result()
            deck,idx=inputs[i]
            slot=driver.slots[i%D]
            times=[stamp()]
            slot.prepare(i);engines[deck].encode(idx,slot)
            times.append(stamp())
            driver.launch(slot,tag=='both')
            times.extend((stamp(),0,0))
            if i:submit(delivery[-1])
            engines[deck].reference(idx,slot)
            times[3]=stamp()
            delivery.append((i,slot,times,ref.submit(i,slot.hashes[1]),full.submit(i,slot.hashes[1])))
            i+=1
        submit(delivery[-1])
        while delivery:receive()
        driver.sync()
        while outstanding:outstanding.popleft()[1].result()
        need(i>0 and i%N==0 and all(r.next==i and r.stream is None for r in readers) and not open_frame and
            len(rows)==i and len(receipts)==104*i,'unfinished')
        drained=stamp()
    closed=stamp()
    summary=hexof(receipts)
    page_hashes=[hexof(receipts[t:t+N*104]) for t in range(0,len(receipts),N*104)]
    if watch:watch.guard(True)
    right=stamp()
    need(0<right-left<(SECONDS+3 if time_based else 90)*NS,'drain time')
    return dict(start_ns=left,boot_ns=booted,drain_ns=drained,close_ns=closed,end_ns=right,
        units=i,words=i*W,errors=0,guards=True,record_hash=summary,rows=rows,
        decisions=decisions,page_hashes=page_hashes)
def supervise(doc,code,args):
    import observer,clients,paired74
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet);sleep(1.5)
    with ExitStack() as scope:
        pair=paired74.Readers(eng,doc)
        watch=clients.install(observer)(scope,doc,quiet,pair)
        pair.origin=watch.t0
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        driver=transfer70.Driver(gpu,watch,p.arm,code)
                        doc['segment']=execute(doc['mode'],doc['tag'],driver,*args,watch,watch.t0)
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'active device client')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('engine',type=Path);ap.add_argument('second',type=Path)
    ap.add_argument('--compiler',type=Path);ap.add_argument('--pilot',type=Path)
    ap.add_argument('--mode',choices=list(p.PERIODS),required=True)
    ap.add_argument('destination',type=Path)
    a=ap.parse_args()
    need(os.name=='nt' and sys.flags.isolated and sys.dont_write_bytecode and c.sizeof(c.c_void_p)==8,'isolated Windows')
    mode=a.mode;dest=t.fresh(a.destination);host=mode=='rehearsal'
    need((a.compiler is None)==host and (mode=='duration')==(a.pilot is not None),'mode')
    policy=p.rule(p.choose())
    need((HERE/'policy74.json').read_bytes()==enc(policy)+b'\n','policy')
    h=a.engine.resolve(strict=True)
    roots=[h/'pre01/expected.bin',a.second.resolve(strict=True)]
    ms=p.manifests(roots)
    import review74 as audit
    pilot=None
    if a.pilot:
        raw=a.pilot.read_bytes()
        prior=audit.evaluate(raw,ms)
        need(prior['mode']=='pilot' and prior['ready'] is True,'pilot')
        pilot=hexof(raw)
    t.checkplan()
    _,Reader,arm,_=t.host_engine(h)
    import engine
    engines=[engine.Engine(q['nonce'],engine.weights(q['seed'])) for q in p.PLANS]
    need(all(engine.negative(z,engine.Slot())==13 for z in engines),'CPU faults')
    positions=p.positions(mode);books,expected=p.receipts(ms,mode)
    args=(positions,engines,Reader,books)
    doc=dict(mode=mode,tag=policy['choice']['candidate'],series=hexof(enc(policy)),negative=26,
        kind='host' if host else 'device',complete=False,pilot=pilot)
    if not host:
        import preflight
        arms=json.loads((ROOT/'r61/host.json').read_bytes())['arms']
        code=preflight.compile_set(a.compiler.resolve(strict=True),arms)['q0']
        need(hexof(code)==arm['image']==policy['kernel'],'image')
    print('PREPARED',mode,doc['tag'],len(positions),doc['series'],flush=True)
    with dest.open('xb') as f:
        try:
            if host:
                driver=transfer70.Host(engines[0])
                doc['segment']=execute(mode,doc['tag'],driver,*args,None,tick())
            else:supervise(doc,code,args)
            doc['complete']=True
            report=audit.check(doc,expected)
            print('VERIFIED',report['shots'],report['ns'],report.get('wall_TOPS'),report.get('ready'),flush=True)
        except BaseException as exc:
            doc['reason']=type(exc).__name__;doc['complete']=False
            raise
        finally:
            f.write(gzip.compress(enc(doc),compresslevel=3,mtime=0))
            print('SAVED',doc['complete'],len(doc.get('samples',[])),flush=True)
if __name__=='__main__':main()
