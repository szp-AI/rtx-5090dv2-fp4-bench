"""Plan a full 86,080-shot CPU-only replay and commit the expected bytes before testing.
The lock is local. There is no external reviewer, device result or GPU timing here.
"""
from pathlib import Path
import sys,os,hashlib,json,time,secrets,ctypes
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from engine import Slot,Engine,weights,negative,WORDS
from frames import *
def background():
    if os.name=='nt':
        api=ctypes.WinDLL('kernel32')
        api.GetCurrentProcess.restype=ctypes.c_void_p
        check(api.SetPriorityClass(ctypes.c_void_p(api.GetCurrentProcess()),0x4000)==1,'priority')
def publish(path,obj):
    s=json.dumps(obj,ensure_ascii=True,sort_keys=True,indent=2,allow_nan=False).encode()
    with path.open('xb') as f:f.write(s)
    check(json.loads(path.read_bytes())==obj,'round trip')
def source(name):return sha((root/name).read_bytes()).hex()
def make_plan():
    return dict(scope='synthetic-host-arrival/1',device_pass=None,external_reviewer=False,
        id=secrets.token_hex(32),wire='R36 sparse FP4 three-plane panels then LE descriptors',
        mode='complete outputs with 12ms after scheduled finish',seed=secrets.randbits(31),nonce=secrets.randbits(26),
        model_delay_ns=12000000,period_ns=[1800000000000,L],input_bytes=I,words=WORDS,shots=L,group=N,
        native_source=source('host.c'),host_source=source('engine.py'),framing_source=source('frames.py'),
        preseal_source=source('prepare48.py'),native_binary=source('host.dll'))
def validate(p,local=True):
    check(p['scope']=='synthetic-host-arrival/1' and p['external_reviewer'] is False and
          p['device_pass'] is None and p['mode']=='complete outputs with 12ms after scheduled finish','scope')
    check([p[k] for k in ('shots','group','input_bytes','words','period_ns','model_delay_ns')]==
         [L,N,I,WORDS,[1800000000000,L],12000000],'shape')
    for k,f in [('native_source','host.c'),('host_source','engine.py'),('framing_source','frames.py'),
                ('preseal_source','prepare48.py')]:check(p[k]==source(f),'version '+k)
    if local:check(source('host.dll')==p['native_binary'],'local build')
def build(out,plan=None):
    background()
    fixtures()
    p=make_plan() if not plan else json.loads(plan.read_bytes())
    validate(p,not plan)
    ctx=plan_context(p)
    out.mkdir(exist_ok=False)
    publish(out/'plan.json',p)
    e=Engine(p['nonce'],weights(p['seed']))
    s=Slot();negative(e,s)
    start=time.perf_counter_ns()
    print('CPU ONLY: expected inputs, independent transform outputs, raw and indexed batches',flush=True)
    with (out/'expected.bin').open('xb') as f,ThreadPoolExecutor(3) as pool:
        for j in range(L//N):
            h=hashlib.sha256();leaves=[]
            for k in range(N):
                i=j*N+k
                e.encode(i,s)
                ha=pool.submit(sha,s.views[0])
                e.reference(i,s)
                hb=pool.submit(sha,s.views[2])
                stream=pool.submit(h.update,s.views[2])
                a,b=ha.result(),hb.result()
                stream.result()
                leaves.append((i,a,b))
                f.write(a+b)
            f.write(h.digest()+batch(ctx,j,leaves))
            if (j+1)%128==0 or j+1==L//N:
                f.flush()
                print('PRESEALED',N*(j+1),'/',L,'elapsed_s',round((time.perf_counter_ns()-start)/1e9,2),flush=True)
    raw=(out/'expected.bin').read_bytes()
    check(len(raw)==(L+L//N)*64,'expected bytes')
    for off in (0,32):
        check(len({raw[i*64+off:i*64+off+32] for i in range(L+L//N) if i%(N+1)!=N})==L,'unique')
    publish(out/'lock.json',dict(context=ctx.hex(),manifest=sha(raw).hex(),size=len(raw),
        precommitted_local_only=True,plan=sha((out/'plan.json').read_bytes()).hex(),
        unique_inputs=L,unique_outputs=L,elapsed_ns=time.perf_counter_ns()-start))
    print('LOCK OK',sha(raw).hex(),flush=True)
if __name__=='__main__':
    if len(sys.argv) not in (2,3):raise SystemExit('NEW_DIR [PLAN_JSON]')
    build(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
