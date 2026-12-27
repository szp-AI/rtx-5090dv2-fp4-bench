"""Five independent SHA-256 readers (one input and four raw output streams).
This is a CPU load test only. The optional 12 ms release delay is synthetic.
Neither the absolute device time nor PCIe capability can be inferred from it.
"""
from pathlib import Path
import sys,os,time,json,hashlib,struct,threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from collections import deque
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from engine import Slot,Engine,weights,negative,WORDS,np
from frames import *
from preseal import validate,source,background,make_plan,publish
CLOCK=time.perf_counter_ns
RING=4
FIELDS=('start','encoded','ref_ready','emulated','released','cmp_begin','cmp_done',
        'in_start','in_end','rs_start','rs_end','rb_start','rb_end',
        'ts_start','ts_end','tb_start','tb_end','verified')
class Reader:
    def __init__(self,stack,chained,size):
        self.pool=stack.enter_context(ThreadPoolExecutor(1))
        self.worker=self.pool.submit(threading.current_thread).result()
        self.chained=chained
        self.size=size
        self.stream=None
        self.next=0
    def submit(self,i,view):
        return self.pool.submit(self.work,i,view)
    def work(self,i,v):
        t=CLOCK()
        check(i==self.next and v.readonly,'reader schedule')
        self.next+=1
        first=not self.chained or i%N==0
        last=not self.chained or i%N==N-1
        if first:self.stream=hashlib.sha256()
        if self.size:
            for j in range(0,len(v),self.size):self.stream.update(v[j:j+self.size])
        else:self.stream.update(v)
        result=self.stream.digest() if last else None
        if last:self.stream=None
        return t,CLOCK(),result
def wait_till(t):
    while (delta:=t-CLOCK())>0:time.sleep(delta/1e9)
def pilot_lock(e,p,count):
    s=Slot()
    ctx=plan_context(p)
    raw=bytearray()
    for j in range(count//N):
        buf=[];agg=hashlib.sha256()
        for k in range(N):
            i=j*N+k
            e.encode(i,s);e.reference(i,s)
            a=sha(s.data);b=sha(s.ref)
            agg.update(s.ref);raw+=a+b
            buf.append((i,a,b))
        raw+=agg.digest()+batch(ctx,j,buf)
    return bytes(raw)
def unpack_lock(raw,ctx,count):
    check(count<=L and count%N==0 and len(raw)==64*(count+count//N),'lock size')
    entries=[]
    batches=[]
    for j in range(count//N):
        base=64*j*(N+1)
        for k in range(N):
            off=base+64*k
            entries.append((j*N+k,raw[off:off+32],raw[off+32:off+64]))
        off=base+64*N
        dst=raw[off:off+32],raw[off+32:off+64]
        check(batch(ctx,j,entries[-N:])==dst[1],'lock root')
        batches.append(dst)
    check(all(len({v[k] for v in entries})==count for k in (1,2)),'unique lock')
    return entries,batches
def trial(plan,raw,dest,count,seg,pace,delay,flag,fanout):
    check(type(fanout) is bool and seg==0 and pace==PERIOD and delay==12000000,'condition')
    check(count>0 and count%N==0 and count<=L,'episodes')
    check(not dest.exists() and dest.parent.is_dir(),'fresh path')
    e=Engine(plan['nonce'],weights(plan['seed']))
    ctx=plan_context(plan)
    expected,roots=unpack_lock(raw,ctx,count)
    samples=np.zeros((count,len(FIELDS)),dtype='<i8')
    receipts=np.zeros((count,96),dtype='u1')
    finals=np.zeros((count//N,128),dtype='u1')
    slots=[Slot() for _ in range(RING)]
    controls=negative(e,slots[-1])
    for s in slots:
        e.encode(0,s);e.reference(0,s);e.emulate(s);e.compare(s)
    pending=deque()
    observed=[];reference=[]
    with ExitStack() as es:
        inp=Reader(es,False,0)
        rs,rb,ts,tb=[Reader(es,m,seg) for m in (False,True,False,True)]
        group=[inp,rs,rb,ts,tb]
        # Commit in strict FIFO order on a separate CPU thread. The main
        # producer may be waiting for a release time and cannot own the tail.
        commit=es.enter_context(ThreadPoolExecutor(1))
        cw=commit.submit(threading.current_thread).result()
        workers=[r.worker for r in group]+[cw]
        endpoints=[r.pool for r in group]+[commit]
        check(len(set(workers))==6 and len(set(endpoints))==6 and all(t.is_alive() for t in workers),'six workers')
        def retire(idx,stamps,readers):
            answer=[f.result() for f in readers]
            for a,b,_ in answer:stamps.extend([a,b])
            ha,ref,br,test,bt=[w[2] for w in answer]
            check((idx,ha,ref)==expected[idx] and ref==test,'leaf '+str(idx))
            observed.append((idx,ha,test));reference.append((idx,ha,ref))
            receipts[idx]=np.frombuffer(ha+test+ref,'u1')
            if idx%N==N-1:
                j=idx//N
                u=batch(ctx,j,observed);v=batch(ctx,j,reference)
                check((br,u)==(bt,v)==roots[j],'batch '+str(j))
                finals[j]=np.frombuffer(bt+br+u+v,'u1')
                observed.clear();reference.clear()
            else:check(br is bt is None,'premature batch')
            stamps.append(CLOCK())
            samples[idx]=[v-origin for v in stamps]
        origin=CLOCK()
        for i in range(count):
            if len(pending)==RING:pending.popleft().result()
            if pace:wait_till(origin+i*pace)
            while pending and pending[0].done():pending.popleft().result()
            s=slots[i%RING]
            start=CLOCK()
            e.encode(i,s)
            encoded=CLOCK()
            in1=inp.submit(i,s.views[0])
            e.reference(i,s)
            ref_ready=CLOCK()
            r1=rs.submit(i,s.views[2]);r2=rb.submit(i,s.views[2])
            e.emulate(s)
            emulated=CLOCK()
            if delay:
                wait_till(start+delay)
            released=CLOCK()
            t1=ts.submit(i,s.views[1]);t2=tb.submit(i,s.views[1])
            begin=CLOCK()
            e.compare(s)
            done=CLOCK()
            pending.append(commit.submit(retire,i,[start,encoded,ref_ready,emulated,released,begin,done],
                            (in1,r1,r2,t1,t2)))
            if (i+1)%2048==0:
                print('HOST REPLAY',i+1,'/',count,round((done-origin)/1e9,2),flush=True)
            if pace:check(done-origin-(i+1)*pace<5*10**9,'excess backlog')
        while pending:pending.popleft().result()
        check(all(r.next==count and r.stream is None for r in group),'readers')
        check(not observed and not reference,'final batch')
        # Legacy R40/R43 endpoint. All tasks have completed. No executor has been closed.
        drained=CLOCK()-origin
        if fanout:
            # Allow the six workers to start returning concurrently. The enclosing
            # ExitStack still calls shutdown(wait=True) on every executor.
            for pool in reversed(endpoints):pool.shutdown(wait=False)
        requested=CLOCK()-origin
    # ExitStack has returned, including all six blocking shutdown calls.
    closed=CLOCK()-origin
    alive=sum(t.is_alive() for t in workers)
    check(alive==0,'worker still live')
    elapsed=CLOCK()-origin
    ending=dict(policy='fanout' if fanout else 'lifo',workers=len(workers),alive=alive,
                drained_ns=drained,requested_ns=requested,closed_ns=closed,checked_ns=elapsed,
                elapsed_definition='all six worker exits checked before serialization')
    doc=dict(scope='CPU synthetic only',device_pass=None,flag=flag,commands_gpu=False,
         measured_pcie=False,plan=plan,fields=list(FIELDS),samples=count,ring=RING,chunk=seg,
         pace_ns=pace,model_delay_ns=delay,controls=controls,elapsed_ns=elapsed,
         source=source('trial44.py'),endpoints=ending,lock=sha(raw).hex(),columns=sha(samples).hex(),
         receipts=sha(receipts).hex(),finals=sha(finals).hex())
    with dest.open('xb') as f:np.savez(f,metadata=json.dumps(doc),samples=samples,receipts=receipts,finals=finals)
    with np.load(dest,allow_pickle=False) as archive:
        check(doc==json.loads(str(archive['metadata'])) and np.array_equal(archive['samples'],samples)
              and np.array_equal(archive['receipts'],receipts) and np.array_equal(archive['finals'],finals),'saved')
    print('DONE',flag,count,'chunk',seg,'pace',pace,'wall_ms',round(elapsed/1e6,3),
          'ms/shot',round((elapsed/count)/1e6,4),'active last ms',round((elapsed-samples[-1,0])/1e6,3),flush=True)
