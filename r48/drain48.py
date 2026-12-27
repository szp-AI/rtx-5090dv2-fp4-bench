"""Conditional host-only test, output gate after each nominal completion. No device work."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from collections import deque
import sys,threading,time,json
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from frames import check,fixtures,L,N,I,B,plan_context,sha,batch
from trial44 import Reader,unpack_lock,pilot_lock,FIELDS,RING
from engine import Engine,Slot,weights,negative,np
from pacer import Waiter
from prepare48 import make_plan,publish,validate,background,source,build
T=1800*10**9
DELAY=12_000_000
OPS=70093866270720
EXTRA_NS=OPS*L//3352000-T
clock=time.perf_counter_ns
def gate(i):return ((i+1)*T+L-1)//L
def scheme():
    names=['drain48.py','prepare48.py','trial44.py','preseal.py','pipeline.py','engine.py','host.c','host.dll',
           'frames.py','pacer.py','jitter.c','jitter.dll','audit_host.py']
    return dict(scope='CPU conditional arrivals only',device_pass=None,pcie_pass=None,external_witness=False,
        source={k:source(k) for k in names},count=L,batch=N,probe_shots=64,probes=16,ring=RING,modeled_ns=T,
        release_delay_ns=DELAY,wait_ns=1250000,postfinish_budget_ns=EXTRA_NS,workers=7,
        end='all seven worker exits checked before serialization',precompute='up to four slots during measurement',
        output_time='max(ceil((i+1)*1800000000000/86080),emulated_ns)+12000000',
        pilot_condition='all content checks pass and a strict majority of pilot tails fit the conditional end budget')
def digest(path):return sha(path.read_bytes()).hex()
def execute(p,raw,count,destination):
    check(count in (64,L) and not destination.exists(),'design')
    validate(p)
    e=Engine(p['nonce'],weights(p['seed']))
    ctx=plan_context(p)
    expected,roots=unpack_lock(raw,ctx,count)
    samples=np.zeros((count,len(FIELDS)),dtype='<i8')
    receipts=np.zeros((count,96),dtype='u1')
    finals=np.zeros((count//N,128),dtype='u1')
    slots=[Slot() for _ in range(RING)]
    controls=negative(e,slots[-1])
    # Untimed warmup does not stage any active input. Every active iteration
    # overwrites the full input, transform reference and decoded buffer.
    for s in slots:
        e.encode(1,s);e.reference(1,s);e.emulate(s);e.compare(s)
    pending=deque()
    observed=[];reference=[]
    waiter=Waiter(1250000)
    with ExitStack() as es:
        r0,rs,rb,ts,tb=[Reader(es,m,0) for m in (False,False,True,False,True)]
        group=[r0,rs,rb,ts,tb]
        commit=es.enter_context(ThreadPoolExecutor(1))
        delivery=es.enter_context(ThreadPoolExecutor(1))
        workers=[r.worker for r in group]+[pool.submit(threading.current_thread).result() for pool in (commit,delivery)]
        endpoints=[r.pool for r in group]+[commit,delivery]
        check(len(set(workers))==7 and len(set(endpoints))==7 and all(t.is_alive() for t in workers),'workers')
        def retire(idx,stamps,readers):
            ans=[f.result() for f in readers]
            for a,b,_ in ans:stamps.extend([a,b])
            ha,ref,br,test,bt=[w[2] for w in ans]
            check((idx,ha,ref)==expected[idx] and ref==test,'leaf '+str(idx))
            observed.append((idx,ha,test));reference.append((idx,ha,ref))
            receipts[idx]=np.frombuffer(ha+test+ref,'u1')
            if idx%N==N-1:
                j=idx//N
                a=batch(ctx,j,observed);b=batch(ctx,j,reference)
                check((br,b)==(bt,a)==roots[j],'batch '+str(j))
                finals[j]=np.frombuffer(bt+br+a+b,'u1')
                observed.clear();reference.clear()
            else:check(br is bt is None,'premature batch')
            stamps.append(clock())
            samples[idx]=[v-origin for v in stamps]
        def release(idx,slot,stamps,ref_readers):
            target=max(stamps[-1],origin+gate(idx))+DELAY
            waiter.wait(target)
            released=clock()
            check(released>=target,'premature access')
            t1=ts.submit(idx,slot.views[1]);t2=tb.submit(idx,slot.views[1])
            begin=clock()
            e.compare(slot)
            done=clock()
            stamps.extend([released,begin,done])
            return commit.submit(retire,idx,stamps,ref_readers+(t1,t2))
        def recycle():
            # Outer future signals release and dispatch, inner signals complete
            # comparison, all five readers and the ordered batch commitment.
            pending.popleft().result().result()
        cpu0=time.process_time_ns()
        origin=clock()
        for i in range(count):
            if len(pending)==RING:recycle()
            s=slots[i%RING]
            start=clock()
            e.encode(i,s);encoded=clock()
            in1=r0.submit(i,s.views[0])
            e.reference(i,s);ref_ready=clock()
            r1=rs.submit(i,s.views[2]);r2=rb.submit(i,s.views[2])
            e.emulate(s);emulated=clock()
            pending.append(delivery.submit(release,i,s,[start,encoded,ref_ready,emulated],(in1,r1,r2)))
            if count==L and (i+1)%2048==0:print('PREPARED',i+1,'/',count,round((emulated-origin)/1e9,2),flush=True)
            check(emulated-origin-gate(i)<5*10**9,'backlog')
        while pending:recycle()
        check(all(r.next==count and r.stream is None for r in group),'readers')
        check(not observed and not reference,'tails')
        drained=clock()-origin
        for pool in reversed(endpoints):pool.shutdown(wait=False)
        requested=clock()-origin
    closed=clock()-origin
    alive=sum(t.is_alive() for t in workers)
    check(alive==0,'worker exit')
    elapsed=clock()-origin
    process=time.process_time_ns()-cpu0
    meta=dict(scope='CPU conditional arrivals only',device_pass=None,commands_gpu=False,measured_pcie=False,
        plan=p,fields=list(FIELDS),samples=count,ring=RING,chunk=0,controls=controls,elapsed_ns=elapsed,
        endpoints=dict(workers=7,alive=alive,drained_ns=drained,requested_ns=requested,closed_ns=closed,
                       checked_ns=elapsed),process_ns=process,source=source('drain48.py'),lock=sha(raw).hex(),
        columns=sha(samples).hex(),receipts=sha(receipts).hex(),finals=sha(finals).hex())
    with destination.open('xb') as f:np.savez(f,metadata=json.dumps(meta),samples=samples,receipts=receipts,finals=finals)
    with np.load(destination,allow_pickle=False) as z:
        check(json.loads(str(z['metadata']))==meta and all(np.array_equal(z[k],v)
          for k,v in [('samples',samples),('receipts',receipts),('finals',finals)]),'readback')
    due=gate(count-1)
    return dict(manifest=meta['lock'],context=ctx.hex(),elapsed_ns=elapsed,exits=meta['endpoints'],
        due_ns=due,postfinish_ns=elapsed-due,margin_ns=due+EXTRA_NS-elapsed,verified=count,
        process_ns=process,evidence={k:meta[k] for k in ('columns','receipts','finals')})
def pilot(dest):
    dest.mkdir(exist_ok=False)
    publish(dest/'scheme.json',scheme())
    rows=[]
    for i in range(16):
        p=make_plan()
        raw=pilot_lock(Engine(p['nonce'],weights(p['seed'])),p,64)
        with (dest/('p%d.bin'%i)).open('xb') as f:f.write(raw)
        row=execute(p,raw,64,dest/('p%d.npz'%i))
        rows.append(row)
        print('PILOT',i+1,'/ 16 margin ns',row['margin_ns'],flush=True)
    check(len({r['manifest'] for r in rows})==len({r['context'] for r in rows})==16,'separate')
    fit=sum(r['margin_ns']>=0 for r in rows)
    publish(dest/'pilot.json',dict(scheme=digest(dest/'scheme.json'),entries=rows,fit=fit))
    print('PILOT PASS COUNT',fit,flush=True)
def full(dest):
    table=json.loads((dest/'pilot.json').read_bytes())
    check(json.loads((dest/'scheme.json').read_bytes())==scheme() and table['scheme']==digest(dest/'scheme.json'),'frozen')
    check(len(table['entries'])==16 and table['fit']==sum(r['margin_ns']>=0 for r in table['entries'])>8,'pilot')
    out=dest/'holdout'
    build(out)
    p=json.loads((out/'plan.json').read_bytes())
    validate(p)
    raw=(out/'expected.bin').read_bytes()
    key=json.loads((out/'lock.json').read_bytes())
    check(sha(raw).hex()==key['manifest'] and key['plan']==digest(out/'plan.json')
          and plan_context(p).hex()==key['context'] and key['unique_inputs']==key['unique_outputs']==L,'precommit')
    check(not any(r['context']==key['context'] or r['manifest']==key['manifest'] for r in table['entries']),'fresh')
    publish(out/'condition.json',dict(scheme=table['scheme'],pilot=digest(dest/'pilot.json'),
           lock=digest(out/'lock.json'),target_ns=T,tail_ns=EXTRA_NS))
    row=execute(p,raw,L,out/'complete.npz')
    publish(out/'run.json',row)
    print('FULL',row['verified'],row['elapsed_ns'],row['postfinish_ns'],row['margin_ns'],row['exits'],flush=True)
if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('pilot','full'):raise SystemExit('pilot NEW_DIR | full PILOT_DIR')
    background();fixtures()
    (pilot if sys.argv[1]=='pilot' else full)(Path(sys.argv[2]))
