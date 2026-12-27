"""CPU-only experiment. Freeze the timing policy before pilot and held-out work."""
from pathlib import Path
import sys,time,json,statistics
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import trial44 as tr
from pacer import Waiter
from preseal import source,build,validate,publish
from frames import check,sha,PERIOD,L,plan_context
from audit_host import content,verify,emit
WAIT=1250000
ORDER=[['lifo','fanout','fanout','lifo'],['fanout','lifo','lifo','fanout']]*8
def spec():
    files=['trial44.py','closing_study.py','pipeline.py','pacer.py','jitter.c','jitter.dll',
           'engine.py','frames.py','host.c','host.dll','audit_host.py','preseal.py']
    return dict(scope='CPU only, measured until all six worker exits verified',device_pass=None,
        pcie_pass=None,source={f:source(f) for f in files},order=ORDER,short=64,long=L,
        final_wait_ns=WAIT,step_ns=PERIOD,delay_ns=12000000,
        choice='fanout only if strictly faster in more than eight groups and in total over all trials',
        score='checked_ns minus drained_ns',end='checked_ns',write_files_included=False)
def decide(rows):
    check(len(rows)==64,'trial count')
    pairs=[]
    for i in range(16):
        a=rows[4*i:4*i+4]
        check([x['endpoints']['policy'] for x in a]==ORDER[i],'order')
        def cost(key):
            return sum(x['endpoints']['checked_ns']-x['endpoints']['drained_ns']
                       for x in a if x['endpoints']['policy']==key)
        pairs.append(cost('lifo')-cost('fanout'))
    wins=sum(int(x>0) for x in pairs)
    return dict(gain_ns=pairs,wins=wins,policy='fanout' if wins>8 and sum(pairs)>0 else 'lifo')
def digest(p):return sha(p.read_bytes()).hex()
def execute(path,p,raw,n,style):
    check(style in ('fanout','lifo'),'shutdown policy')
    clock=Waiter(WAIT)
    tr.wait_till=clock.wait
    start=time.process_time_ns()
    tr.trial(p,raw,path,n,0,PERIOD,12000000,'heldout' if n==L else 'paced-pilot',style=='fanout')
    process=time.process_time_ns()-start
    m,parts=content(path)
    d=verify(m,parts,raw)
    z=m['endpoints']
    check(z['alive']==0 and z['workers']==6 and d['last_commit_ns']<=z['drained_ns']<=
         z['requested_ns']<=z['closed_ns']<=z['checked_ns']==m['elapsed_ns'],'stopwatch')
    note=dict(file=path.stem,process_ns=process,endpoints=z,lock=d['lock'],context=d['context'],
        last_ns=d['last_commit_ns'],elapsed_ns=d['elapsed_ns'],over=d['service_over_period'],
        late=d['after_due'],source=m['source'],evidence={k:m[k] for k in ('columns','receipts','finals')})
    return d,note
def pilot(out):
    out.mkdir(exist_ok=False)
    publish(out/'scheme.json',spec())
    items=[]
    for i,order in enumerate(ORDER):
        p=tr.make_plan()
        raw=tr.pilot_lock(tr.Engine(p['nonce'],tr.weights(p['seed'])),p,64)
        with (out/f'expected{i}.bin').open('xb') as f:f.write(raw)
        for j,kind in enumerate(order):
            _,note=execute(out/f'p{i}r{j}.npz',p,raw,64,kind)
            items.append(note)
        print('PAIR',i+1,'/ 16',flush=True)
    check(len({x['lock'] for x in items})==16,'locks')
    publish(out/'pilot.json',dict(scheme=digest(out/'scheme.json'),entries=items,decision=decide(items)))
    print('CHOICE',decide(items),flush=True)
def full(out):
    table=json.loads((out/'pilot.json').read_bytes())
    check(json.loads((out/'scheme.json').read_bytes())==spec() and
          digest(out/'scheme.json')==table['scheme'] and table['decision']==decide(table['entries']),'frozen')
    dest=out/'holdout'
    build(dest)
    p=json.loads((dest/'plan.json').read_bytes())
    validate(p)
    raw=(dest/'expected.bin').read_bytes()
    key=json.loads((dest/'lock.json').read_bytes())
    check(sha(raw).hex()==key['manifest'] and key['plan']==digest(dest/'plan.json')
          and plan_context(p).hex()==key['context'] and key['unique_inputs']==key['unique_outputs']==L,'lock')
    check(key['manifest'] not in {x['lock'] for x in table['entries']},'new inputs')
    kind=table['decision']['policy']
    publish(dest/'condition.json',dict(scheme=table['scheme'],pilot=digest(out/'pilot.json'),
           lock=digest(dest/'lock.json'),policy=kind))
    d,note=execute(dest/'complete.npz',p,raw,L,kind)
    publish(dest/'run.json',note)
    emit(dest/'full.json.gz',d)
    print('FULL',d['shots'],d['after_due'],d['service_over_period'],d['elapsed_ns'],note['endpoints'])
if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('pilot','full'):raise SystemExit('pilot NEW_DIR | full PILOT_DIR')
    tr.background()
    tr.fixtures()
    (pilot if sys.argv[1]=='pilot' else full)(Path(sys.argv[2]))
