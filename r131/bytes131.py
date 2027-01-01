"""CPU check. Feed every panel, descriptor, short and long output, shape and dtype into one ordered digest."""
from pathlib import Path
from hashlib import sha256
from time import perf_counter_ns as tick
import sys,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from parents131 import ROOT,need,sha,enc,b,a,large,split
import inputs131 as reuse
def trial(folder):
    meta=json.loads((ROOT/'r95/inputs95.json').read_bytes())
    z,x=b.schedule.old.numeric95.build(folder,meta['data']['seeds'],False)
    need(enc(z)==enc(meta['data']),'trial wires')
    x[0]=b.schedule.old.probe.acquire()
    return x
def collect(folder,direct):
    p=split.plan.axes()
    if direct:
        rows=split.plan.references(p)
        rows['trial']=trial(folder)
        return rows
    data=dict(proofs=a.proof_inputs(),profiles={106:a.s.p.schema(),113:a.t.p.schema()},inputs=trial(folder))
    rows=dict(basis=reuse.insert(data,p['basis']),partial=split.plan.special(p['partial']),trial=reuse.timed(data,p['trial']))
    need(reuse.validate(rows['basis'],p['basis'])==93 and reuse.validate(rows['partial'],p['partial'])==4,'outputs')
    return rows
def describe(rows):
    summary=[];seen={}
    def note(path,y):
        need(y.flags.c_contiguous,'C layout')
        if id(y) not in seen:seen[id(y)]=sha(memoryview(y))
        summary.append([path,list(y.shape),y.dtype.str,y.nbytes,seen[id(y)]])
    def put(k,upload):
        for j,((x,d),y,n) in enumerate(upload):
            for m,t in enumerate((x,d,y)):note([k,'load',j,n,m],t)
    for k in ('basis','partial'):
        upload,refs,marked=rows[k]
        put(k,upload)
        for j,row in enumerate(refs):
            if row is None:continue
            ab,short,long=row
            for m,t in enumerate((*ab,short,long)):note([k,'reference',j,m],t)
        for h in sorted(marked):note([k,'label',h],marked[h])
    put('trial',rows['trial'])
    return summary
def receipt(rows):
    z=describe(rows)
    return dict(entries=len(z),bytes_in_order=sum(v[3] for v in z),digest=sha(enc(z)),use='CPU comparison only')
if __name__=='__main__':
    need(len(sys.argv)==3 and sys.argv[2] in ('original','shared'),'provide reference path and mode')
    z=receipt(collect(Path(sys.argv[1]),sys.argv[2]=='original'))
    print(enc(z).decode())
    anchor=Path(__file__).with_name('inputs131.json')
    if anchor.exists():need(anchor.read_bytes()==enc(z)+b'\n','input digest')
