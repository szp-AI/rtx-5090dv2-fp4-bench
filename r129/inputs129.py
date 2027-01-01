"""Share only bytes with independently matching anchors. Each GPU epoch still reloads and checks them."""
from pathlib import Path
from time import perf_counter_ns as tick
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents129 import need,sha,enc,a,b,large,split,ROOT
def bytes_of(x):
    need(x.flags.c_contiguous,'nonlinear data')
    return sha(memoryview(x))
def wires(row):return [bytes_of(x) for x in row]
def mapping(u,q):
    need(len(u['inputs'])==44 and len(q['inputs'])==45 and
         u['inputs']==q['inputs'][:16]+q['inputs'][17:],'input map')
    reach={}
    for _,i,_,_,_,n,state,h in u['cases']:
        if n in (1,32768) and state in ('clear','full'):
            need(reach.setdefault((i,n),h)==h,'ambiguous reference')
    seen=set()
    for _,j,_,_,_,_,n,h in q['order']:
        if j==16:continue
        key=(j-int(j>16),n)
        need(reach.get(key)==h,'output map')
        seen.add(key)
    need(len(seen)==88 and seen==set(reach),'sparse reference')
    return [None if j==16 else j-int(j>16) for j in range(45)]
def insert(data,q):
    u,original,_,_=data['proofs']
    index=mapping(u,q)
    up,ref,_=original
    marked={}
    upload=[up[i] if i is not None else b.schedule.labels99.witness(4,32768) for i in index]
    ref2=[ref[i] if i is not None else None for i in index]
    for _,i,_,tag,_,_,n,h in q['order']:
        if i==16 and h not in marked:
            pair,y,_=b.schedule.labels99.witness(q['arms'][tag]['parts'],n)
            need(wires(pair)==q['inputs'][16] and bytes_of(y)==h,'marker bytes')
            marked[h]=y
    need(len(marked)==5 and bytes_of(upload[16][1]) in marked,'marker outputs')
    return upload,ref2,marked
def validate(d,q):
    checked={}
    for row in q['order']:
        y=split.plan.expected(d,row)
        need(y.flags.c_contiguous and y.dtype.str=='<f4' and y.nbytes==4*b.schedule.WORDS,'FP32 output')
        if id(y) not in checked:checked[id(y)]=bytes_of(y)
        need(checked[id(y)]==row[-1],'result digest')
    need([wires(ab) for ab,_,_ in d[0]]==q['inputs'],'wire inputs')
    for i,(ab,y,n) in enumerate(d[0]):
        need(n==(1 if i==0 and len(d[0])==45 else 32768) and len(ab)==2,'upload mode')
        if len(d[0])==45 and i==16:need(bytes_of(y) in d[2],'label')
        else:need(y is d[1][i][1 if n==1 else 2],'initial answer')
    return len(checked)
def timed(data,q):
    trial=data['inputs']
    info=json.loads((ROOT/'r95/inputs95.json').read_bytes())
    probe=b.schedule.old.probe.inspect()['case']
    expected=[[r['input_sha256'],r['output_sha256'],r['rounds']] for r in info['data']['samples']]
    expected[0]=[[probe['panel'],probe['descriptor']],probe['output'],probe['rounds']]
    actual=[[wires(ab),bytes_of(y),n] for ab,y,n in trial]
    need(len(actual)==9 and enc(actual)==enc(expected) and
         [x[1] for x in actual]==q['outputs']==data['profiles'][106]['outputs']==data['profiles'][113]['outputs'],
         'trial input or output')
    return trial
def preflight(args,stack):
    start=tick()
    data=large.preflight(args,stack,list(large.r.ORDER))
    p=split.plan.axes()
    rows={'basis':insert(data,p['basis']),'partial':split.plan.special(p['partial']),'trial':timed(data,p['trial'])}
    need(validate(rows['basis'],p['basis'])==93 and validate(rows['partial'],p['partial'])==4,'reference coverage')
    images,quiet,eng=b.base.prepare(args.compiler,p['trial'])
    need(set(images)==set(b.schedule.TAGS) and
         all(sha(z)==p['basis']['arms'][k]['image'] for k,z in images.items()),'split images')
    need(all(images[k]==data['images'][k] for k in p['trial']['controls']),'control binaries')
    m,api,sizes=data['profiler']
    need(sizes==b.runner.plans(m,api,None) and set(sizes)==set(b.schedule.MODES[1:]) and
         all(n>0 for n in sizes.values()),'profiler configuration')
    print('HOST BOTH',len(images),[len(rows[k][0]) for k in ('basis','partial')],len(rows['trial']),sizes,
          round((tick()-start)/1e9,3),flush=True)
    return data,dict(plan=p,rows=rows,images=images,quiet=quiet,eng=eng,profiler=data['profiler'])
