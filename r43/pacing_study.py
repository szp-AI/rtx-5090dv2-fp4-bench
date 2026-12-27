"""Predeclare a paired timing experiment. Reuse the frozen R40 pipeline."""
from pathlib import Path
import sys,os,json,time
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from pacer import run,execute,L,PERIOD,sha,check
from preseal import build,publish,validate,source
from frames import plan_context
from audit_host import audit,emit
VAR=1250000
ARMS=[[0,VAR,VAR,0],[VAR,0,0,VAR]]
def identities():
    return {k:source(k) for k in ['pipeline.py','pacer.py','pacing_study.py','jitter.c',
        'jitter.dll','host.c','host.dll','engine.py','audit_host.py','frames.py','preseal.py']}
def plan(n):
    return dict(scope='synthetic host only',device_pass=None,pcie_pass=None,source=identities(),
           shape=[n,4,64],order=[ARMS[i%2] for i in range(n)],holdout_rule='strictly fewer due misses and no more service misses',
           pace_ns=PERIOD,release_ns=12000000,full=L)
def choose(entries):
    info={}
    for v in [0,VAR]:
        a=[z for z in entries if z['slack_ns']==v]
        rows=[r['data'] for r in a]
        info[str(v)]=dict(shots=sum(d['shots'] for d in rows),late=sum(d['after_due'] for d in rows),
           over=sum(d['service_over_period'] for d in rows),
           cpu_fraction=sum(r['process_ns'] for r in a)/sum(d['elapsed_ns'] for d in rows),
           elapsed_ns=sum(d['elapsed_ns'] for d in rows))
    x,y=info.values()
    take=y['late']<x['late'] and y['over']<=x['over']
    return dict(results=info,holdout=VAR if take else None)
def pilots(out,n=16):
    out.mkdir(exist_ok=False)
    u=plan(n)
    publish(out/'study.json',u)
    items=[]
    for i,arms in enumerate(u['order']):
        p=run.make_plan()
        e=run.Engine(p['nonce'],run.weights(p['seed']))
        raw=run.pilot_lock(e,p,64)
        lock=out/f'expected{i}.bin'
        with lock.open('xb') as f:f.write(raw)
        for j,v in enumerate(arms):
            item=execute(out,p,raw,lock,f's{i}r{j}',64,v)
            items.append(item)
        print('TIMER',i,choose(items),flush=True)
    check(len({x['data']['lock'] for x in items})==n,'fresh fixtures')
    publish(out/'pilot.json',dict(plan=sha((out/'study.json').read_bytes()).hex(),
        entries=items,decision=choose(items)))
def full(out):
    u=json.loads((out/'study.json').read_bytes())
    q=json.loads((out/'pilot.json').read_bytes())
    check(u==plan(16) and q['plan']==sha((out/'study.json').read_bytes()).hex(),'study lock')
    check(len(q['entries'])==64 and choose(q['entries'])==q['decision'] and
        q['decision']['holdout']==VAR,'pilot failed')
    dest=out/'holdout'
    build(dest)
    p=json.loads((dest/'plan.json').read_bytes());validate(p)
    lock=json.loads((dest/'lock.json').read_bytes())
    key=dest/'expected.bin';buf=key.read_bytes()
    check(sha(buf).hex()==lock['manifest'] and sha((dest/'plan.json').read_bytes()).hex()==lock['plan']
         and plan_context(p).hex()==lock['context'] and lock['unique_inputs']==lock['unique_outputs']==L,'lock')
    check(lock['manifest'] not in [x['data']['lock'] for x in q['entries']],'held-out inputs')
    orig=sha((out/'pilot.json').read_bytes()).hex()
    publish(dest/'condition.json',dict(pilot=orig,arm_ns=VAR,source=identities(),plan=lock['plan']))
    result=execute(dest,p,buf,key,'complete',L,VAR)
    publish(dest/'run.json',result)
    raw=audit(dest/'complete.npz',key)
    emit(dest/'full.json.gz',raw)
    print('FULL',raw['shots'],raw['after_due'],raw['service_over_period'],raw['elapsed_ns'])
if __name__=='__main__':
    check(len(sys.argv)==3 and sys.argv[1] in ['pilot','full'],'pilot NEW_PATH | full PILOT_PATH')
    run.background()
    run.fixtures()
    (pilots if sys.argv[1]=='pilot' else full)(Path(sys.argv[2]))
