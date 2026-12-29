"""One longer observation containing three consecutive complete copies of the original schedule."""
from pathlib import Path
from contextlib import ExitStack
from time import perf_counter_ns as tick,sleep
import ctypes as c,sys,gzip,argparse,os,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
import shape72 as s,marks72 as mr,build72
from shape72 import HERE,BASE,need,sha,enc,K,parse,WORDS,labels


import review72 as review,launch72 as first
from launch72 import Device
COUNT=3
def code():
    return dict(review.sources(),**{'repeat72.py':sha(Path(__file__).read_bytes())})
def meta():
    return dict(copies=COUNT,initial='e36838ac4985b4d6256f86c709b4f7b62946cf55cc08944c8175ad8bceaaa805',
        screening='unmarked only, every clock, every round in all three copies and their pooled comparison',
        separate=True,continuous=False)
def jobs(plan):
    for i in range(COUNT):yield from first.jobs(plan)
def combine(rows):
    data={t:[r for r in rows if r['phase']=='score' and r['tag']==t] for t in labels}
    need(all(len(v)==42*COUNT for v in data.values()),'scores')
    scores={};timers={};keep=[]
    for tag,v in data.items():
        control=data['q0']
        def sub(z,k):
            return z if k==0 else [a for a in z if a['rep']==k-1]
        scores[tag]={key:[review.measures(sub(v,i),sub(control,i),key) for i in range(4)]
            for key in ('event','wall','checked')}
        if tag!='q0' and not tag.startswith('m') and all(x['above_screen'] for k in ['event','wall'] for x in scores[tag][k]):
            keep.append(tag)
        if not tag.startswith('m'):continue
        def table(rr):
            if not rr:return None
            n=len(rr);m=[r['markers'] for r in rr]
            return dict(n=n,span_ns=mr.stats([z['span'] for z in m]),
                weighted_kHz=mr.stats([z['cycles'][4]*10**6//z['elapsed_ns'][4] for z in m]),
                event_minus_span=mr.stats([r['event_ns']-r['markers']['span'] for r in rr]),
                launches_over_32ms=sum(r['wall_ns']>32000000 for r in rr),
                work_TOPS=s.OPS*n/(1000*sum(r['wall_ns'] for r in rr)))
        valid=[r for r in v if r['markers']['usable']]
        equal=[[12//int(tag[1:]),170]]
        timers[tag]=dict(usable=len(valid),unusable=len(v)-len(valid),
            balanced=table([r for r in valid if r['markers']['distribution']==equal]),
            other=table([r for r in valid if r['markers']['distribution']!=equal]))
    return dict(scores=scores,timers=timers,nominees=keep)
def inspect(d):
    plan,images=review.contract()
    need(set(d)==set('complete rows sources plan images samples seen checkpoints rechecks client_checks verified_inputs final_check after_release end_ns device_capacity active_blocks repeat'.split()),'record')
    need(d['complete'] is True and d['sources']==code() and d['plan']==sha(enc(plan)) and
        d['images']==sha(enc(images)) and d['repeat']==meta() and d['verified_inputs']==18,'sources')
    need(sha((HERE/'capture72.json.gz').read_bytes())==meta()['initial'],'first result')
    review.caps(d,images)
    import clients,review as r,power_interval as power
    rows=d['rows']
    need(len(rows)==COUNT*630,'work')
    blocks=[];extra=0
    for i in range(COUNT):
        v=rows[i*630:(i+1)*630];extra+=review.validate(v,plan)
        if i:need(v[0]['include_start']>rows[630*i-1]['checked_ns'],'periods')
        blocks.append(review.score(v[42:]))
    first_frame=rows[0]['include_start'];last=rows[-1]['checked_ns']
    monitor=r.meter(d,rows,first=42,required=('score',))
    checks=clients.sequence(d)
    need(all(v['W']>0 for z in d['rechecks'] for v in z[3:]),'retry power')
    energy=power.compare(d['samples'],first_frame,last)
    active=d['samples'][12:-1]
    gap=max(z['e1_ns']-x['e0_ns'] for x,z in zip(active,active[1:]))
    eligible=extra==0 and gap<=10**9 and energy['consistent'] is True
    out=combine(rows)
    promote=[t for t in out['nominees'] if eligible and all(t in v['nominees'] for v in blocks)]
    return dict(launches=len(rows),words=len(rows)*WORDS,censuses=checks,monitor=monitor,energy=energy,
        timing_eligible=eligible,event_excess=extra,internal_gap_ns=gap,capacity=d['active_blocks'],
        promoted=promote,**out,copies=blocks,duration=None)
def evaluate(raw):
    b=gzip.decompress(raw);d=json.loads(b);need(enc(d)==b,'canonical')
    v=inspect(d);v['sha256']=sha(raw)
    return v
def run(doc,plan,detail,bin,inputs):
    import observer,clients
    quiet,eng=observer.dependencies()
    clients.snapshot(quiet);sleep(1.5)
    with ExitStack() as state:
        watch=clients.install(observer)(state,doc,quiet,eng)
        try:
            watch.ready()
            try:
                with ExitStack() as gpu:
                    try:
                        trial=Device(gpu,watch,doc,detail,bin,inputs)
                        for i,k in enumerate(jobs(plan)):
                            doc['rows'].append(trial.execute(*k))
                            if i in (41,237,433,629,1259,1889):print('CHECKED',i+1,flush=True)
                        doc['verified_inputs']=trial.inputs()
                    finally:
                        watch.guard(True);doc['final_check']=True
                need(doc['seen'],'client')
            finally:
                watch.guard(True);doc['after_release']=True
        finally:doc['end_ns']=tick()-watch.t0
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('compiler',type=Path)
    parser.add_argument('sources',type=Path)
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--device',type=Path)
    choice.add_argument('--prepare',action='store_true')
    z=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode and os.name=='nt' and c.sizeof(c.c_void_p)==8,'Windows x64')
    import review72 as review
    plan,images=review.contract()
    actual,binaries=build72.build(z.compiler.resolve(strict=True),plan)
    need(enc(actual)==enc(images),'binaries')
    import preflight
    d,mat=preflight.replay(z.sources.resolve(strict=True),BASE/'r61/host.json')
    need(d['inputs']==plan['data'] and len(mat)==9 and all(len(v[0])==2 for v in mat),'logical input')
    print('PREPARED',sha(enc(plan)),len(mat),flush=True)
    if z.prepare:return
    f=z.device.resolve()
    need(f.parent.is_dir() and not f.exists() and f.name.endswith('.json.gz'),'fresh result')
    doc=dict(complete=False,rows=[],sources=code(),repeat=meta(),plan=sha(enc(plan)),images=sha(enc(images)))
    with f.open('xb') as out:
        try:
            run(doc,plan,images['images'],binaries,mat)
            doc['complete']=True
            inspect(doc)
        except BaseException as exc:
            doc.update(complete=False,reason=type(exc).__name__)
            raise
        finally:
            out.write(gzip.compress(enc(doc),mtime=0))
            print('FINISHED',doc['complete'],len(doc['rows']),flush=True)
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--audit':
        print(enc(evaluate(Path(sys.argv[2]).read_bytes())).decode())
    else:main()
